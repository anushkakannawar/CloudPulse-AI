"""Replay 30 days of illustrative, immutable hourly AWS-style charges."""

import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen


def ledger(end, hours=720, anomaly=False):
    for offset in range(hours, 0, -1):
        hour = end - timedelta(hours=offset)
        wave = math.sin(hour.hour * math.tau / 24)
        for resource, sku, quantity, cpu, io in (
            ("batch-idle", "m5.xlarge", 1, 2 + wave, None),
            ("api-primary", "m5.xlarge", 1, 14 + 3 * wave, None),
            ("archive-volume", "gp3", 500, None, 0),
            ("gateway-egress", "transfer", 1 + 0.4 * wave, None, None),
        ):
            yield dict(
                hour=hour.isoformat(),
                service="billing-demo",
                resource=resource,
                sku=sku,
                quantity=quantity,
                cpu_peak=cpu,
                io_ops=io,
            )
        if anomaly and offset == 1:
            yield dict(
                hour=hour.isoformat(),
                service="billing-demo",
                resource="unexpected-egress",
                sku="transfer",
                quantity=75,
            )


if __name__ == "__main__":
    last = None
    while True:
        end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        if end != last:
            hours = (
                720
                if last is None
                else min(720, max(1, int((end - last).total_seconds() / 3600)))
            )
            charges = list(
                ledger(end, hours, os.getenv("SIMULATOR_SCENARIO") == "cost_anomaly")
            )
            req = Request(
                os.getenv("BILLING_URL", "http://localhost:8000/api/v1/costs/billing"),
                data=json.dumps({"charges": charges}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urlopen(req, timeout=60) as response:
                print(
                    f"Ingested {len(charges)} billing lines: HTTP {response.status}",
                    flush=True,
                )
            last = end
        time.sleep(30)
