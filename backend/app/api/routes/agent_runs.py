import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from github import GithubException

from agents import github_pr
from agents.workflow import workflow
from .alerts import explain_alert, restart_count
from .predictions import ForecastSource, load_history
from ...language import narrate

router = APIRouter(prefix="/api/v1/agents", tags=["remediation"])


class Trigger(BaseModel):
    alert_id: UUID
    target: Literal["kubernetes", "terraform"] = "kubernetes"


def unpack(row):
    if not row:
        raise HTTPException(404, "Run not found")
    return {
        **dict(row),
        "proposal": json.loads(row["proposal"]),
        "verification": (
            json.loads(row["verification"]) if row["verification"] else None
        ),
    }


async def propose(state, key, target):
    existing = await state.db.fetchrow(
        "SELECT * FROM agent_runs WHERE alert_id=$1 AND target=$2", key, target
    )
    if existing:
        return unpack(existing)
    alert = await state.db.fetchrow(
        "SELECT service,instance_id,status,metric,severity,snapshot FROM alerts WHERE id=$1",
        key,
    )
    if not alert:
        raise HTTPException(404, "Alert not found")
    if alert["status"] not in ("ACTIVE", "ACKNOWLEDGED"):
        raise HTTPException(409, "Alert has resolved")
    evidence = await explain_alert(state, key)
    refinement, provider = "65", "template"
    if (
        alert["metric"] in ("cpu_utilization", "memory_usage")
        and alert["severity"] == "HIGH"
    ):
        refinement, provider = await narrate(
            "Return only one integer from 55 to 75 for target utilization percent in a scaling proposal. Default to 65.",
            json.dumps(evidence),
            "65",
        )
    utilization = (
        int(refinement)
        if refinement.isascii()
        and refinement.isdigit()
        and len(refinement) == 2
        and 55 <= int(refinement) <= 75
        else 65
    )
    proposal = await workflow.ainvoke(
        dict(
            service=alert["service"],
            alert_id=str(key),
            target=target,
            metric=alert["metric"],
            severity=alert["severity"],
            evidence=evidence,
            utilization=utilization,
            before=json.loads(alert["snapshot"])["current_value"],
        )
    )
    proposal.update(instance_id=alert["instance_id"], parameter_source=provider)
    row = await state.db.fetchrow(
        """INSERT INTO agent_runs(alert_id,target,status,proposal) VALUES($1,$2,$3,$4::jsonb)
        ON CONFLICT(alert_id,target) DO UPDATE SET alert_id=excluded.alert_id RETURNING *""",
        key,
        target,
        "LOCAL_REVIEW" if proposal.get("code") else "ALERT_ONLY",
        json.dumps(proposal),
    )
    return unpack(row)


@router.post("/trigger")
async def trigger(body: Trigger, request: Request):
    return await propose(request.app.state, body.alert_id, body.target)


@router.get("/config")
async def config():
    github_configured = all(
        os.getenv(k) for k in ("GITHUB_TOKEN", "GITHUB_REPO_OWNER", "GITHUB_REPO_NAME")
    )
    llm_provider = (
        "openai"
        if os.getenv("OPENAI_API_KEY")
        else "ollama"
        if os.getenv("OLLAMA_BASE_URL")
        else "template"
    )
    return {
        "github_configured": github_configured,
        "github_auto_draft": os.getenv("GITHUB_AUTO_DRAFT", "false").lower() == "true",
        "llm_provider": llm_provider,
    }


@router.get("/runs")
async def runs(request: Request):
    return [
        unpack(r)
        for r in await request.app.state.db.fetch(
            "SELECT * FROM agent_runs ORDER BY created_at DESC LIMIT 100"
        )
    ]


@router.get("/runs/{key}")
async def run(key: UUID, request: Request):
    return unpack(
        await request.app.state.db.fetchrow("SELECT * FROM agent_runs WHERE id=$1", key)
    )


async def github_call(func, *args):
    try:
        return await asyncio.to_thread(func, *args)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (GithubException, OSError) as exc:
        raise HTTPException(
            502, "GitHub request failed. Check repository permission and retry."
        ) from exc


@router.post("/runs/{key}/publish")
async def publish(key: UUID, request: Request):
    return await publish_run(request.app.state, key)


async def publish_run(state, key):
    async with state.db.acquire() as db, db.transaction():
        row = unpack(
            await db.fetchrow("SELECT * FROM agent_runs WHERE id=$1 FOR UPDATE", key)
        )
        if row["pr_url"]:
            return row
        if row["status"] != "LOCAL_REVIEW":
            raise HTTPException(409, "This proposal cannot be published")
        url, number = await github_call(github_pr.publish, key, row["proposal"])
        return unpack(
            await db.fetchrow(
                "UPDATE agent_runs SET status='PR_OPEN',pr_url=$2,pr_number=$3 WHERE id=$1 RETURNING *",
                key,
                url,
                number,
            )
        )


@router.post("/runs/{key}/deployment")
async def deployment(key: UUID, request: Request):
    async with request.app.state.db.acquire() as db, db.transaction():
        row = unpack(
            await db.fetchrow("SELECT * FROM agent_runs WHERE id=$1 FOR UPDATE", key)
        )
        if row["deployed_at"]:
            return row
        if row["status"] not in ("PR_OPEN", "LOCAL_REVIEW"):
            raise HTTPException(409, "No rollout proposal")
        if row["pr_number"] and not await github_call(
            github_pr.merged, row["pr_number"]
        ):
            raise HTTPException(
                409, "Merge and deploy the PR before recording deployment"
            )
        return unpack(
            await db.fetchrow(
                "UPDATE agent_runs SET status='AWAITING_METRICS',deployed_at=now() WHERE id=$1 RETURNING *",
                key,
            )
        )


@router.post("/runs/{key}/verify")
async def verify(key: UUID, request: Request):
    return await verify_run(request.app.state, key)


async def verify_run(state, key):
    row = unpack(await state.db.fetchrow("SELECT * FROM agent_runs WHERE id=$1", key))
    if row["status"] == "VERIFIED":
        return row
    if not row["deployed_at"]:
        raise HTTPException(409, "Record the deployment or simulated rollout first")
    p = row["proposal"]
    source = ForecastSource(service=p["service"], instance_id=p["instance_id"])
    history = await load_history(source, state.db)
    stamp = datetime.fromisoformat(history[-1]["time"])
    if row["verification"] and stamp <= datetime.fromisoformat(
        row["verification"]["observed_at"]
    ):
        return row
    window = 6 if p["metric"] == "pod_restarts" else 1
    if stamp - timedelta(minutes=window) < row["deployed_at"]:
        raise HTTPException(409, "Waiting for complete post-rollout observations")
    response = await state.ml.post("/api/predict", json={"history": history})
    if response.status_code != 200:
        raise HTTPException(
            409, "Waiting for enough observations to re-run the forecast"
        )
    predictions = response.json()["predictions"]
    if p["metric"] == "pod_restarts":
        after = await restart_count(state.db, source, stamp)
        if after is None:
            raise HTTPException(
                409, "Waiting for complete restart counter observations"
            )
        forecast = next(
            x["predicted_values"]
            for x in predictions
            if x["metric"] == "cpu_utilization"
        )
        unhealthy = after > 0 or any(
            x["is_anomaly"] or max(v["value"] for v in x["predicted_values"]) >= 90
            for x in predictions
            if x["metric"] in ("cpu_utilization", "memory_usage")
        )
    else:
        item = next(x for x in predictions if x["metric"] == p["metric"])
        after, forecast = item["current_value"], item["predicted_values"]
        unhealthy = item["is_anomaly"] or max(v["value"] for v in forecast) >= 90
    result = await workflow.ainvoke(
        {"before": p["before"], "after": after, "anomalous": unhealthy}
    )
    result.update(
        observed_at=stamp.isoformat(),
        forecast=forecast,
        mode="github" if row["pr_url"] else "simulation",
    )
    return unpack(
        await state.db.fetchrow(
            """UPDATE agent_runs SET status=$2,verification=$3::jsonb WHERE id=$1
      AND status<>'VERIFIED' AND (verification IS NULL OR
      (verification->>'observed_at')::timestamptz < $4) RETURNING *""",
            key,
            "VERIFIED" if result["verified"] else "NEEDS_REVIEW",
            json.dumps(result),
            stamp,
        )
        or await state.db.fetchrow("SELECT * FROM agent_runs WHERE id=$1", key)
    )
