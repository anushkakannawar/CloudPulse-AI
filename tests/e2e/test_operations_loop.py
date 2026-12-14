"""Run inside the Compose backend network with RUN_E2E_TESTS=1."""

import asyncio
import os
from uuid import uuid4

import httpx
import pytest

from backend.app.main import app
from simulator.demo import replay
from tests.unit.test_operations import fake_repository


@pytest.mark.skipif(os.getenv("RUN_E2E_TESTS") != "1", reason="Requires the full stack")
@pytest.mark.asyncio
async def test_cost_replay_is_idempotent_and_flags_transfer_spike():
    service = "test-billing-" + uuid4().hex[:8]
    async with app.router.lifespan_context(app):
        try:
            for _ in range(2):
                demo = await asyncio.to_thread(
                    replay, "http://backend:8000/api/v1", "cost_anomaly", service
                )
                assert sum(
                    r["monthly_savings_usd"] for r in demo["recommendations"]
                ) == pytest.approx(290.10)
                assert len(demo["transfer_spikes"]) == 1
                spike = demo["transfer_spikes"][0]
                assert spike["usd"] > 6.75 and spike["baseline_usd"] == pytest.approx(
                    0.09
                )
        finally:
            await app.state.db.execute(
                "DELETE FROM billing_hours WHERE service=$1", service
            )


@pytest.mark.skipif(
    os.getenv("RUN_E2E_TESTS") != "1", reason="Requires the complete local stack"
)
@pytest.mark.asyncio
async def test_simulator_to_draft_pr_and_cited_chat(monkeypatch):
    service = "test-loop-" + uuid4().hex[:8]
    repo = fake_repository(monkeypatch)
    session = str(uuid4())
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        try:
            result = await asyncio.to_thread(
                replay, "http://backend:8000/api/v1", "traffic_spike", service
            )
            assert result["status"] == "LOCAL_REVIEW"
            evidence = result["proposal"]["evidence"]
            assert evidence["baseline"] + sum(
                p["contribution"] for p in evidence["shap"]
            ) == pytest.approx(evidence["forecast"])
            assert len(evidence["lime"]) == 3
            path = "/api/v1/agents/runs/" + result["id"]
            for _ in range(2):
                assert (await client.post(path + "/publish")).json()["pr_number"] == 42
            repo.create_pull.assert_called_once()
            repo.get_pull.return_value.is_merged.return_value = False
            assert (await client.post(path + "/deployment")).status_code == 409
            repo.get_pull.return_value.is_merged.return_value = True
            assert (await client.post(path + "/deployment")).json()[
                "status"
            ] == "AWAITING_METRICS"
            assert (await client.post(path + "/verify")).status_code == 409
            body = {
                "session_id": session,
                "request_id": str(uuid4()),
                "question": "What causes a Kubernetes pod crash loop?",
            }
            for _ in range(2):
                response = await client.post("/api/v1/rag/chat", json=body)
                response.raise_for_status()
                turn = response.json()
                assert "runbooks/pod-restarts.md" in [
                    s["source"] for s in turn["sources"]
                ]
                assert "[1]" in turn["answer"]
            assert (
                len(
                    (
                        await client.get("/api/v1/rag/chat/" + session + "/history")
                    ).json()
                )
                == 1
            )
            assert (
                await client.post(
                    "/api/v1/rag/messages/" + turn["id"] + "/feedback",
                    json={"rating": "positive"},
                )
            ).status_code == 200
        finally:
            async with app.state.db.acquire() as db, db.transaction():
                await db.execute(
                    "DELETE FROM agent_runs WHERE alert_id IN (SELECT id FROM alerts WHERE service=$1)",
                    service,
                )
                for table in ("alerts", "analysis_cursors", "metrics"):
                    await db.execute(f"DELETE FROM {table} WHERE service=$1", service)
                await db.execute("DELETE FROM chat_turns WHERE session_id=$1", session)
                await db.execute("DELETE FROM chat_sessions WHERE id=$1", session)
