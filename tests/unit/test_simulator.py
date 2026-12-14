import random
from datetime import datetime, timedelta, timezone
from io import BytesIO
from urllib.error import HTTPError

import pytest
from pydantic import ValidationError

from backend.app.models.metrics import MetricBatch
from simulator import demo
from simulator.generator import SCENARIOS, generate_batch

STAMP = datetime(2026, 1, 1, tzinfo=timezone.utc)


def batch(scenario, elapsed):
    return generate_batch(scenario, elapsed, STAMP, random.Random(42))


def values(scenario, elapsed):
    return {
        point["metric_name"]: point["value"]
        for point in batch(scenario, elapsed)["metrics"]
    }


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_simulator_generates_valid_reproducible_batches(scenario):
    payload = batch(scenario, 120)
    assert payload == batch(scenario, 120)
    samples = MetricBatch.model_validate(payload).metrics
    assert len(samples) == len({point.metric_name for point in samples})
    assert all(point.time == STAMP and point.value >= 0 for point in samples)


def test_scenario_signals():
    normal = values("normal", 1200)
    spike = values("traffic_spike", 1200)
    assert spike["request_rate"] == pytest.approx(3 * normal["request_rate"])
    assert spike["cpu_utilization"] > normal["cpu_utilization"]
    assert (
        values("resource_exhaustion", 1200)["memory_usage"]
        == normal["memory_usage"] + 10
    )
    assert values("disk_exhaustion", 7200)["disk_usage"] == 95
    assert values("cost_anomaly", 60)["estimated_hourly_cost_usd"] == pytest.approx(
        1.4 * 0.192
    )
    assert values("pod_crash_loop", 600)["pod_restarts"] == 5
    assert (
        values("pod_crash_loop", 600)["error_rate"]
        > values("pod_crash_loop", 630)["error_rate"]
    )


@pytest.mark.parametrize(
    "invalid",
    [
        {"value": float("inf")},
        {"time": "2026-01-01T12:30:00"},
        {"tags": {"source": "bad\x00tag"}},
        {"service": ""},
    ],
)
def test_invalid_samples_are_rejected(invalid):
    payload = batch("normal", 0)
    payload["metrics"][0].update(invalid)
    with pytest.raises(ValidationError):
        MetricBatch.model_validate(payload)


def test_recovery_after_clock_gap_uses_recent_complete_buckets_and_persisted_status(monkeypatch):
    end = STAMP
    current = end + timedelta(minutes=20)
    run = {"id": "test", "proposal": {"service": "demo"}, "status": "LOCAL_REVIEW"}
    stored = {**run, "status": "AWAITING_METRICS"}
    samples = []
    monkeypatch.setattr(demo.time, "sleep", lambda _: None)
    monkeypatch.setattr(demo, "minute", lambda: current)
    monkeypatch.setattr(demo, "readings", lambda scenario, service, stamp, age, rng: [stamp])
    monkeypatch.setattr(demo, "ingest", lambda base, batch: samples.extend(batch))
    monkeypatch.setattr(demo, "wait_stored", lambda *args: None)

    def request(base, path, body=None):
        if path.endswith("/verify"):
            raise HTTPError(path, 409, "Not ready", {}, BytesIO(b'{"detail":"Waiting for observations"}'))
        return stored

    monkeypatch.setattr(demo, "request", request)
    result = demo.recover_run("unused", run, end, random.Random(1))
    assert samples == [end + timedelta(minutes=i) for i in range(1, 21)]
    assert result["status"] == "AWAITING_METRICS"
