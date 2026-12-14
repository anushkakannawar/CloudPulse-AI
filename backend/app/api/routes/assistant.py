import json
import os
import re
from typing import Literal
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ...language import narrate
from ...models.metrics import Identifier

router = APIRouter(prefix="/api/v1/rag", tags=["knowledge assistant"])


async def index_request(path, body):
    try:
        async with httpx.AsyncClient(timeout=90) as client:
            res = await client.post(
                os.getenv("RAG_BASE_URL", "http://localhost:8003") + path, json=body
            )
            res.raise_for_status()
            return res.json()
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Knowledge index unavailable") from exc


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: UUID = Field(default_factory=uuid4)
    request_id: UUID = Field(default_factory=uuid4)
    service: Identifier | None = None


def turn(row):
    return {**dict(row), "sources": json.loads(row["sources"])}


@router.post("/index")
async def index():
    return await index_request("/index", {})


@router.get("/chat/{session}/history")
async def history(session: UUID, request: Request):
    return [
        turn(r)
        for r in reversed(
            await request.app.state.db.fetch(
                "SELECT * FROM chat_turns WHERE session_id=$1 ORDER BY created_at DESC LIMIT 100",
                session,
            )
        )
    ]


def friendly_alert_text(event, signal, latest_run) -> str:
    metric_labels = {
        "cpu_utilization": "CPU usage",
        "memory_usage": "Memory usage",
        "request_rate": "Customer traffic",
        "pod_restarts": "Service restarts",
    }
    metric_name = metric_labels.get(event["metric"], event["metric"].replace("_", " "))
    if event["metric"] == "pod_restarts":
        summary = (
            f"What happened: {event['service']} crashed and restarted "
            f"{int(round(signal['current_value']))} times within 5 minutes."
        )
    elif event["metric"] in ("cpu_utilization", "memory_usage"):
        summary = (
            f"What happened: {event['service']} reached {signal['current_value']:.1f}% "
            f"{metric_name} (threshold is 90%)."
        )
    else:
        summary = (
            f"What happened: {event['service']} showed an unusual spike in "
            f"{metric_name} ({signal['current_value']:.1f})."
        )

    parts = [summary]
    if event["explanation"]:
        exp = json.loads(event["explanation"])
        if exp.get("summary"):
            parts.append(f"Why: {exp['summary']}")
        shap_rows = exp.get("shap") or []
        if shap_rows:
            top = shap_rows[0]
            top_name = metric_labels.get(top["feature"], top["feature"].replace("_", " "))
            direction = "pushed load up" if top["contribution"] >= 0 else "pulled load down"
            parts.append(
                f"Main driver: Recent {top_name.lower()} {direction} by {abs(top['contribution']):.1f} points."
            )
    if latest_run:
        prop = json.loads(latest_run["proposal"])
        target_label = "Kubernetes" if latest_run["target"] == "kubernetes" else "Terraform"
        status_label = {
            "LOCAL_REVIEW": "ready for your approval in Auto-Fixes",
            "PR_OPEN": "open as a GitHub pull request",
            "AWAITING_METRICS": "deployed and waiting for recovery checks",
            "VERIFIED": "applied and verified healthy",
            "NEEDS_REVIEW": "applied, but load is still high",
        }.get(latest_run["status"], latest_run["status"].lower())
        parts.append(
            f"Fix status: A {target_label} {prop.get('action', 'remediation')} fix is {status_label}."
        )
    return " ".join(parts)


def friendly_runbook_extract(text: str) -> str:
    clean = re.sub(r"^#[^\n]*\n", "", text).strip()
    first_para = clean.split("\n\n")[0].strip()
    return first_para


@router.post("/chat")
async def chat(body: Question, request: Request):
    async with request.app.state.db.acquire() as db, db.transaction():
        await db.execute(
            "INSERT INTO chat_sessions VALUES($1) ON CONFLICT DO NOTHING",
            body.session_id,
        )
        await db.fetchval(
            "SELECT id FROM chat_sessions WHERE id=$1 FOR UPDATE", body.session_id
        )
        existing = await db.fetchrow(
            "SELECT * FROM chat_turns WHERE id=$1", body.request_id
        )
        if existing:
            if (
                existing["session_id"] != body.session_id
                or existing["question"] != body.question
            ):
                raise HTTPException(409, "Request ID already in use")
            return turn(existing)
        previous = await db.fetchrow(
            "SELECT question,answer FROM chat_turns WHERE session_id=$1 ORDER BY created_at DESC LIMIT 1",
            body.session_id,
        )
        query = body.question
        if previous and len(query.split()) < 7:
            query += "\nPrevious question: " + previous["question"][:500]
        live_service = body.service
        event = None
        if live_service:
            event = await db.fetchrow(
                "SELECT id,service,metric,severity,observed_at,status,snapshot,explanation FROM alerts WHERE service=$1 ORDER BY observed_at DESC LIMIT 1",
                live_service,
            )
        elif re.search(
            r"\b(spike|crash\w*|crahs\w*|caused|happened|incident|outage|alert|down|restart\w*|why)\b",
            body.question,
            re.I,
        ):
            event = await db.fetchrow(
                "SELECT id,service,metric,severity,observed_at,status,snapshot,explanation FROM alerts ORDER BY (status IN ('ACTIVE','ACKNOWLEDGED')) DESC, (severity='HIGH') DESC, observed_at DESC LIMIT 1"
            )
        metric_hint = {
            "pod_restarts": "CrashLoopBackOff pod restarts container logs",
            "cpu_utilization": "CPU utilization traffic spike scaling",
            "memory_usage": "memory usage OOMKilled container limit",
            "request_rate": "request rate traffic spike",
        }
        search_text = (
            f"{query} {metric_hint.get(event['metric'], event['metric'].replace('_', ' '))}"
            if event
            else query
        )
        ranked = (await index_request("/search", {"text": search_text}))["sources"]
        sources = [r for r in ranked if r["relevance"] >= 0.10]
        if event:
            signal = json.loads(event["snapshot"])
            latest_run = await db.fetchrow(
                "SELECT target,status,proposal FROM agent_runs WHERE alert_id=$1 ORDER BY created_at DESC LIMIT 1",
                event["id"],
            )
            sources.insert(
                0,
                {
                    "source": "alerts/" + str(event["id"]),
                    "offset": 0,
                    "relevance": None,
                    "text": friendly_alert_text(event, signal, latest_run),
                },
            )
        confidence = max((s["relevance"] or 0 for s in sources), default=0)
        if sources:
            extracts = [friendly_runbook_extract(s["text"]) for s in sources[:2]]
            fallback = "\n\n".join(f"{t} [{i}]" for i, t in enumerate(extracts, 1))
            formatted_sources = "\n".join(
                f"[{i}] {s['text']}" for i, s in enumerate(sources, 1)
            )
            evidence = f"Question: {body.question}\n\nSources:\n{formatted_sources}"
            answer, generator = await narrate(
                "You are CloudPulse AI Assistant. Answer the user's question in simple, clear, friendly English "
                "using only the numbered sources. Write 2-4 concise sentences explaining what happened, why, and what to do next. "
                "Include source citations like [1].",
                evidence,
                fallback,
            )
            refs = re.findall(r"\[(\d+)\]", answer)
            if any(not 1 <= int(n) <= len(sources) for n in refs):
                answer, generator = fallback, "template"
            elif not refs:
                if generator == "template":
                    answer = fallback
                else:
                    answer = f"{answer.rstrip()} [1]"
        else:
            answer, generator = (
                "I could not find supporting evidence in the indexed sources.",
                "retrieval",
            )
        row = await db.fetchrow(
            """INSERT INTO chat_turns(id,session_id,question,answer,sources,confidence,generator)
          VALUES($1,$2,$3,$4,$5::jsonb,$6,$7) RETURNING *""",
            body.request_id,
            body.session_id,
            body.question,
            answer,
            json.dumps(sources),
            confidence,
            generator,
        )
        return turn(row)


class Rating(BaseModel):
    rating: Literal["positive", "negative"]


@router.post("/messages/{key}/feedback")
async def feedback(key: UUID, body: Rating, request: Request):
    if not await request.app.state.db.fetchval(
        "UPDATE chat_turns SET feedback=$2 WHERE id=$1 RETURNING id", key, body.rating
    ):
        raise HTTPException(404, "Message not found")
    return {"feedback": body.rating}
