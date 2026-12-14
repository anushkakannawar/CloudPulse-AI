import json
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest

from backend.app.main import app
from backend.app.worker import store_batch


@pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION_TESTS") != "1", reason="Requires Redis and TimescaleDB"
)
@pytest.mark.asyncio
async def test_forecast_queries_completed_minutes_for_requested_instance():
    service = "forecast-test-" + uuid4().hex
    boundary = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    history_sent = []

    def predict(request):
        history = json.loads(request.content)["history"]
        history_sent.append(history)
        return httpx.Response(
            200,
            json={
                "model": "prophet",
                "timestamp": history[-1]["time"],
                "predictions": [],
            },
        )

    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as api, httpx.AsyncClient(
        transport=httpx.MockTransport(predict), base_url="http://ml"
    ) as ml:
        app.state.ml = ml
        latest = f"/api/v1/predictions/{service}"
        params = {"instance_id": "one"}
        try:
            assert (await api.get(latest, params=params)).status_code == 404
            samples = []
            for number in range(12):
                for instance, value in (("one", 20), ("two", 80)):
                    for name in ("cpu_utilization", "memory_usage", "request_rate"):
                        samples.append(
                            dict(
                                time=(
                                    boundary - timedelta(minutes=11 - number)
                                ).isoformat(),
                                service=service,
                                instance_id=instance,
                                metric_name=name,
                                value=value,
                                tags={},
                            )
                        )
            await store_batch(app.state.db, json.dumps(samples))
            # Freeze the assertion to the bucket boundary used by the database;
            # the test can straddle a real clock tick.
            response = await api.get(latest, params=params)
            assert response.status_code == 200
            assert response.json()["instance_id"] == "one"
            assert len(history_sent[0]) in (11, 12)
            assert all(row["cpu_utilization"] == 20 for row in history_sent[0])
            assert datetime.fromisoformat(history_sent[0][-1]["time"]) <= datetime.now(
                timezone.utc
            )
            await api.get(latest, params=params)
            assert len(history_sent) == 1
            await api.post("/api/v1/predictions/forecast", json={"service": service})
            assert all(row["cpu_utilization"] == 50 for row in history_sent[-1])
            await api.post(
                "/api/v1/predictions/forecast", json={"service": service, **params}
            )
            assert len(history_sent) == 3
        finally:
            await app.state.db.execute("DELETE FROM metrics WHERE service=$1", service)
