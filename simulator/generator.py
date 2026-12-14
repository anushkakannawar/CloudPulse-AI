"""Generate a stream of correlated cloud metrics, using only the standard library."""

import argparse
import json
import math
import os
import random
import sys
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SCENARIOS = (
    "normal",
    "traffic_spike",
    "resource_exhaustion",
    "disk_exhaustion",
    "cost_anomaly",
    "pod_crash_loop",
)


def generate_batch(
    scenario: str,
    elapsed: float,
    timestamp: datetime,
    rng: random.Random,
    service: str = "api-gateway",
    instance_id: str = "sim-01",
) -> dict:
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario}")
    # All throughput metrics share the same workload. Scenario time is in seconds.
    baseline = 1 + 0.07 * math.sin(elapsed / 75) + rng.uniform(-0.03, 0.03)
    ramp = min(elapsed / 1200, 1) if scenario == "traffic_spike" else 0
    load = baseline * (1 + 2 * ramp)
    requests = 160 * load
    cpu = min(99.5, 12 + 28 * load + rng.uniform(-2, 2))
    memory = 47 + 4 * load + rng.uniform(-0.8, 0.8)
    disk = 37.0
    errors = 0.08 + max(0, cpu - 80) * 0.12
    latency = 24 + load * 9 + max(0, cpu - 75) * 1.8
    restarts = 0
    if scenario == "resource_exhaustion":
        memory += elapsed / 60 * 0.5
    elif scenario == "disk_exhaustion":
        disk += min(elapsed / 7200, 1) * 58
    elif scenario == "pod_crash_loop":
        restarts = int(elapsed // 120)
        if restarts and elapsed % 120 < 20:
            errors += 25
            latency *= 4
            requests *= 0.55

    values = {
        "cpu_utilization": cpu,
        "memory_usage": min(99.5, memory),
        "network_in_bytes_per_second": requests * 1800,
        "network_out_bytes_per_second": requests * 4200,
        "disk_iops": 90 * load,
        "disk_usage": disk,
        "request_rate": requests,
        "error_rate": errors,
        "response_latency_ms": latency,
        "active_connections": round(requests * latency / 1000),
        "estimated_hourly_cost_usd": 0.192
        * (1.4 if scenario == "cost_anomaly" and elapsed >= 60 else 1),
        "pod_restarts": restarts,
    }
    return {
        "metrics": [
            {
                "time": timestamp.isoformat(),
                "service": service,
                "instance_id": instance_id,
                "metric_name": name,
                "value": round(value, 5),
                "tags": {"source": "simulator", "scenario": scenario},
            }
            for name, value in values.items()
        ]
    }


def publish(url: str, payload: str) -> None:
    request = Request(
        url, data=payload.encode(), headers={"Content-Type": "application/json"}
    )
    delay = 1
    while True:
        try:
            with urlopen(request, timeout=10) as response:
                if response.status != 202:
                    raise RuntimeError(f"Expected HTTP 202, received {response.status}")
            return
        except (URLError, TimeoutError, ConnectionError) as exc:
            if isinstance(exc, HTTPError) and exc.code < 500 and exc.code != 429:
                raise
            print(
                f"Ingestion unavailable ({exc}), retrying in {delay}s",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)
            delay = min(delay * 2, 30)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        choices=SCENARIOS,
        default=os.getenv("SIMULATOR_SCENARIO", "normal"),
    )
    parser.add_argument(
        "--interval", type=float, default=os.getenv("SIMULATOR_INTERVAL_SECONDS", "10")
    )
    parser.add_argument(
        "--url",
        default=os.getenv("SIMULATOR_URL", "http://localhost:8000/api/v1/metrics"),
    )
    parser.add_argument("--service", default="api-gateway")
    parser.add_argument("--instance-id", default="sim-01")
    parser.add_argument("--count", type=int, help="Stop after this many batches")
    parser.add_argument("--seed", type=int, help="Repeat the same noise sequence")
    parser.add_argument(
        "--stdout", action="store_true", help="Write JSON lines locally"
    )
    args = parser.parse_args()
    if not 1 <= args.interval <= 30:
        parser.error("--interval must be between 1 and 30 seconds")
    if args.count is not None and args.count < 1:
        parser.error("--count must be positive")
    if args.scenario not in SCENARIOS:
        parser.error("unknown SIMULATOR_SCENARIO")
    rng = random.Random(args.seed)
    start = time.monotonic()
    tick = 0
    while args.count is None or tick < args.count:
        batch = generate_batch(
            args.scenario,
            time.monotonic() - start,
            datetime.now(timezone.utc),
            rng,
            args.service,
            args.instance_id,
        )
        payload = json.dumps(batch, allow_nan=False)
        if args.stdout:
            print(payload, flush=True)
        else:
            publish(args.url, payload)
        tick += 1
        if tick != args.count:
            time.sleep(args.interval)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
