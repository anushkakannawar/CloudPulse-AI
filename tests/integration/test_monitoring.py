import asyncio
import json
import os
import random
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest

from backend.app import worker
from backend.app.api.routes import metrics
from backend.app.main import app
from simulator.generator import generate_batch


@pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION_TESTS") != "1", reason="Requires Redis 7 and TimescaleDB"
)
@pytest.mark.asyncio
async def test_monitoring_pipeline_recovers_a_committed_pending_batch(monkeypatch):
    service = "test-" + uuid4().hex
    stream = "metrics:test:" + service
    monkeypatch.setattr(worker, "STREAM", stream)
    monkeypatch.setattr(metrics, "STREAM", stream)
    monkeypatch.setattr(worker, "CHANNEL", stream + ":persisted")
    now = datetime.now(timezone.utc)
    payload = generate_batch("traffic_spike", 1200, now, random.Random(1), service)
    expected = {m["metric_name"]: m["value"] for m in payload["metrics"]}
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        redis, db = app.state.redis, app.state.db
        task = None
        try:
            invalid = await client.post("/api/v1/metrics", json={"metrics": []})
            assert invalid.status_code == 422
            response = await client.post("/api/v1/metrics", json=payload)
            assert response.status_code == 202
            assert response.json()["accepted"] == len(expected)
            await worker.ensure_group(redis)
            [(key, [(entry_id, fields)])] = await redis.xreadgroup(
                worker.GROUP, "old", {stream: ">"}
            )
            await worker.store_batch(db, fields["samples"])
            # Simulate a worker crash after commit, then age the pending claim.
            await redis.xclaim(key, worker.GROUP, "old", 0, [entry_id], idle=31000)
            async with redis.pubsub() as events:
                await events.subscribe(worker.CHANNEL)
                await events.get_message(timeout=5)
                task = asyncio.create_task(worker.consume(redis, db, "replacement"))
                recovered = await events.get_message(timeout=8)
                assert recovered is not None
                replay = payload["metrics"][0]
                replay["value"] += 1
                await client.post("/api/v1/metrics", json={"metrics": [replay]})
                event = await events.get_message(timeout=8)
                assert (
                    json.loads(event["data"])["metrics"][0]["value"]
                    == expected[replay["metric_name"]]
                )
            assert await redis.xlen(stream) == 0
            assert (await redis.xpending(stream, worker.GROUP))["pending"] == 0
            path = "/api/v1/metrics/" + service
            latest = (await client.get(path)).json()
            assert {m["metric_name"]: m["value"] for m in latest} == expected
            raw = (await client.get(path + "/history", params={"bucket": "raw"})).json()
            assert len(raw) == len(expected)
            assert {m["metric_name"]: m["value"] for m in raw} == expected
            assert all(datetime.fromisoformat(m["time"]) == now for m in raw)
            assert {"service": service, "instance_id": "sim-01"} in (
                await client.get("/api/v1/metrics")
            ).json()
            for bucket in ["1m", "5m", "1h"]:
                history = await client.get(
                    path + "/history",
                    params={
                        "bucket": bucket,
                        "start": (now - timedelta(hours=2)).isoformat(),
                        "metric_name": "cpu_utilization",
                    },
                )
                [row] = history.json()
                assert row["avg_value"] == expected["cpu_utilization"]
                assert row["sample_count"] == 1
            assert (
                await client.get(
                    path + "/history",
                    params={"start": (now + timedelta(hours=1)).isoformat()},
                )
            ).status_code == 422
        finally:
            if task is not None:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            await redis.delete(stream)
            await db.execute("DELETE FROM metrics WHERE service=$1", service)
