import sqlite3
from contextlib import closing
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from simulator import review_site
from simulator.review_store import checkout


def test_same_checkout_id_creates_one_receipt_across_retries(tmp_path):
    ledger = tmp_path / "receipts.sqlite"
    order_id = uuid4()
    receipt = checkout(ledger, order_id)
    assert checkout(ledger, order_id) == receipt
    assert receipt == {"order_id": str(order_id), "receipts": 1, "fulfilled_cents": 1000}
    checkout(ledger, uuid4())
    with closing(sqlite3.connect(ledger)) as db:
        assert db.execute("SELECT count(*), sum(cents) FROM receipts").fetchone() == (2, 2000)


@pytest.mark.asyncio
async def test_approval_requires_matching_pending_run_and_survives_retries(tmp_path, monkeypatch):
    monkeypatch.setattr(review_site, "DATA", tmp_path)
    site = review_site.ReviewSite(None)
    monkeypatch.setattr(review_site.app.state, "site", site, raising=False)
    key = str(uuid4())
    site.review = {"id": key, "phase": "Detecting", "events": []}
    path = f"/review/runs/{key}/approve"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=review_site.app), base_url="http://demo"
    ) as client:
        assert (await client.post(path)).status_code == 409
        site.review["phase"] = "Awaiting approval"
        assert (await client.post(f"/review/runs/{uuid4()}/approve")).status_code == 404
        assert (await client.post(path, headers={"Origin": "http://another-site"})).status_code == 403
        for _ in range(2):
            assert (await client.post(path)).status_code == 202
    assert site.wake.is_set() and len(site.review["events"]) == 1
    restored = review_site.ReviewSite(None)
    assert restored.review["phase"] == "Interrupted"


@pytest.mark.asyncio
async def test_gap_in_telemetry_waits_for_actual_verification(tmp_path, monkeypatch):
    monkeypatch.setattr(review_site, "DATA", tmp_path)
    evidence = {"before": 2, "after": 0, "verified": True}
    pending = httpx.Response(409, json={"detail": "Waiting for complete restart counter observations"})
    ready = httpx.Response(200, json={"status": "VERIFIED", "verification": evidence})
    responses = iter([pending, ready])
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: next(responses))) as http:
        site = review_site.ReviewSite(http)
        site.review = {"phase": "Verifying", "events": [], "agent_run": str(uuid4())}
        started = review_site.monotonic() - 1800
        assert not await site.check_recovery(started)
        assert site.review["phase"] == "Verifying" and "verification" not in site.review
        assert await site.check_recovery(started)
        assert site.review["phase"] == "Verified" and site.review["verification"] == evidence


@pytest.mark.asyncio
async def test_resume_checks_existing_rollout_and_counts_only_the_replacement(tmp_path, monkeypatch):
    monkeypatch.setattr(review_site, "DATA", tmp_path)
    receipt = {"order_id": str(uuid4()), "receipts": 1, "fulfilled_cents": 1000}

    def reply(request):
        assert request.method == "GET"
        if request.url.path.endswith("/agents/runs/existing"):
            return httpx.Response(200, json={"deployed_at": "2026-12-01T12:00:00Z", "status": "AWAITING_METRICS"})
        assert request.url.path.endswith("/metrics/shop") and request.url.params["instance_id"] == "sim-01"
        return httpx.Response(200, json=[{"metric_name": "pod_restarts", "value": 3}])

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as http:
        site = review_site.ReviewSite(http)
        site.worker = SimpleNamespace(pid=42)
        site.review = {"service": "shop", "phase": "Failed", "receipt": receipt, "agent_run": "existing", "events": []}
        await site.resume_monitoring()
        assert site.counter == 4
        assert site.review["receipt"] == receipt and site.review["phase"] == "Verifying"
        assert review_site.ReviewSite(None).review == site.review
