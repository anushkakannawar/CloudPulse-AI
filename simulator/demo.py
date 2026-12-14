"""Replay one scenario through the live API. Use --recover to exercise rollout verification."""

import argparse
import json
import random
import time
from datetime import datetime, timezone, timedelta
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from simulator.generator import generate_batch
from simulator.billing import ledger


def request(base, path, body=None):
    req = Request(
        base + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=120) as response:
        return json.load(response)


def minute():
    return datetime.now(timezone.utc).replace(second=0, microsecond=0)


def readings(scenario, service, end, age, rng):
    result = []
    for sec in range(0, 60, 10):
        stamp = end - timedelta(seconds=60 - sec)
        result.extend(
            generate_batch(scenario, age * 60 + sec, stamp, rng, service, "sim-01")[
                "metrics"
            ]
        )
    return result


def ingest(base, samples):
    for pos in range(0, len(samples), 240):
        request(base, "/metrics", {"metrics": samples[pos : pos + 240]})


def wait_stored(base, service, stamp):
    for _ in range(90):
        rows = request(base, "/metrics/" + service)
        if rows and min(
            datetime.fromisoformat(r["time"].replace("Z", "+00:00")) for r in rows
        ) >= stamp - timedelta(seconds=10):
            return
        time.sleep(1)
    raise RuntimeError("Worker did not persist the last demo batch")


def replay(base, scenario, service, recover=False, target="kubernetes"):
    end = minute()
    if scenario == "cost_anomaly":
        charges = list(ledger(end.replace(minute=0), 720, True))
        for charge in charges:
            charge["service"] = service
        request(base, "/costs/billing", {"charges": charges})
        summary = request(base, "/costs/summary")
        return {
            "service": service,
            "transfer_spikes": [
                s for s in summary["transfer_spikes"] if s["service"] == service
            ],
            "recommendations": [
                r for r in summary["recommendations"] if r["service"] == service
            ],
        }
    rng = random.Random(41)
    samples = []
    for i in range(65):
        abnormal = i >= 54
        age = (i - 54) + 12 if abnormal else i
        samples.extend(
            readings(
                scenario if abnormal else "normal",
                service,
                end - timedelta(minutes=64 - i),
                age,
                rng,
            )
        )
    ingest(base, samples)
    wait_stored(base, service, end)
    source = {"service": service, "instance_id": "sim-01"}
    alerts = request(base, "/alerts/scan", source)
    metric = "pod_restarts" if scenario == "pod_crash_loop" else "cpu_utilization"
    alert = next(r for r in alerts if r["metric"] == metric and r["severity"] == "HIGH")
    run = request(
        base, "/agents/trigger", {"alert_id": alert["id"], "target": target}
    )
    print(f"Review {run['id']} for {service} ({target}): {run['status']}", flush=True)
    if not recover:
        return run
    return recover_run(base, run, end, rng)


def recover_run(base, run, end, rng):
    """Continue a simulated rollout through complete, recent recovery minutes."""
    service = run["proposal"]["service"]
    path = "/agents/runs/" + run["id"]
    run = request(base, path + "/deployment", {})
    if run["status"] == "VERIFIED":
        return run
    start = end
    for _ in range(12):
        next_tick = end + timedelta(minutes=1, seconds=1)
        time.sleep(max(0, (next_tick - datetime.now(timezone.utc)).total_seconds()))
        completed = minute()
        # A paused laptop can wake several buckets later. Refill the last model
        # window with simulated observations before asking the verifier again.
        cursor = max(end, completed - timedelta(minutes=65))
        samples = []
        while cursor < completed:
            cursor += timedelta(minutes=1)
            age = 64 + int((cursor - start).total_seconds() // 60)
            samples.extend(readings("normal", service, cursor, age, rng))
        if not samples:
            continue
        ingest(base, samples)
        wait_stored(base, service, completed)
        end = completed
        try:
            run = request(base, path + "/verify", {})
        except HTTPError as exc:
            if exc.code == 409:
                print(f"{end.isoformat()} {json.load(exc)['detail']}", flush=True)
                continue
            raise
        print(f"{end.isoformat()} {run['status']}", flush=True)
        if run["status"] == "VERIFIED":
            return run
    return request(base, path)


SCENARIO_SERVICES = {
    "traffic_spike": "checkout-api",
    "pod_crash_loop": "order-worker",
    "cost_anomaly": "cloud-egress",
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        choices=["traffic_spike", "cost_anomaly", "pod_crash_loop"],
        default="traffic_spike",
    )
    parser.add_argument("--service", default=None)
    parser.add_argument("--base", default="http://localhost:8000/api/v1")
    parser.add_argument(
        "--target",
        choices=["kubernetes", "terraform"],
        default="kubernetes",
    )
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    service = args.service or (
        f"{SCENARIO_SERVICES[args.scenario]}-{datetime.now(timezone.utc).strftime('%H%M')}"
    )
    result = replay(args.base, args.scenario, service, args.recover, args.target)
    print(json.dumps(result, indent=2), flush=True)
    if args.recover and args.scenario != "cost_anomaly" and result["status"] != "VERIFIED":
        raise SystemExit("CloudPulse has not verified this rollout.")
