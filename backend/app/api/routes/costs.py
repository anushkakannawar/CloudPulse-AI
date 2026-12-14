import hashlib
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from ...models.metrics import Identifier

router = APIRouter(prefix="/api/v1/costs", tags=["costs"])
# Illustrative USD rates per instance-hour, GiB-hour, and GiB transferred.
PRICES = {
    "m5.xlarge": "0.192",
    "t3.medium": "0.0416",
    "gp3": "0.00011",
    "transfer": "0.09",
}


class Charge(BaseModel):
    hour: AwareDatetime
    service: Identifier
    resource: Identifier
    sku: Identifier
    quantity: float = Field(ge=0, le=1_000_000, allow_inf_nan=False)
    cpu_peak: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    io_ops: int | None = Field(default=None, ge=0, le=2**63 - 1)
    cost: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)

    @field_validator("hour")
    @classmethod
    def whole_hour(cls, value):
        value = value.astimezone(timezone.utc)
        if (
            value.minute
            or value.second
            or value.microsecond
            or value
            >= datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        ):
            raise ValueError("Expected the start of a completed UTC hour")
        return value

    @model_validator(mode="after")
    def check_usage(self):
        if self.cost is None and self.sku not in PRICES:
            raise ValueError("Provide cost in USD for non-illustrative SKUs")
        if self.cost is None:
            if self.sku in ("m5.xlarge", "t3.medium") and (
                self.cpu_peak is None or self.quantity != 1
            ):
                raise ValueError(
                    "Compute lines require one instance-hour and its peak CPU"
                )
            if self.sku == "gp3" and self.io_ops is None:
                raise ValueError("Volume lines require an I/O count")
        return self


class BillingBatch(BaseModel):
    charges: list[Charge] = Field(min_length=1, max_length=4000)


@router.post("/billing")
async def ingest(batch: BillingBatch, request: Request):
    rows = [
        (
            c.hour,
            c.service,
            c.resource,
            c.sku,
            c.quantity,
            c.cpu_peak,
            c.io_ops,
            Decimal(str(c.cost))
            if c.cost is not None
            else Decimal(str(c.quantity)) * Decimal(PRICES[c.sku]),
        )
        for c in batch.charges
    ]
    await request.app.state.db.executemany(
        """INSERT INTO billing_hours VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
           ON CONFLICT (service,resource,hour) DO NOTHING""",
        rows,
    )
    return {"accepted": len(rows)}


def recommend(row):
    sku = row["sku"]
    if (
        sku in ("m5.xlarge", "t3.medium")
        and row["n24"] == 24
        and row["max24"] is not None
        and row["max24"] < 5
    ):
        action, savings, reason = (
            "Stop idle instance",
            float(PRICES[sku]) * 730,
            "Peak CPU stayed below 5% for 24 hours.",
        )
    elif sku == "m5.xlarge" and row["n7"] == 168 and row["avg7"] < 20:
        action, savings, reason = (
            "Resize to t3.medium",
            (float(PRICES[sku]) - float(PRICES["t3.medium"])) * 730,
            "Mean hourly peak CPU was below 20% over seven days.",
        )
    elif sku == "gp3" and row["n30"] == 720 and row["io30"] == 0:
        action, savings, reason = (
            "Review unused volume",
            float(row["last_quantity"]) * float(PRICES[sku]) * 730,
            "No I/O was observed for 30 days. Confirm ownership and snapshot before removal.",
        )
    else:
        return None
    key = "\0".join((row["service"], row["resource"], sku, action))
    return {
        "id": hashlib.sha256(key.encode()).hexdigest()[:24],
        "service": row["service"],
        "resource": row["resource"],
        "current_sku": sku,
        "action": action,
        "reason": reason,
        "monthly_savings_usd": round(savings, 2),
    }


async def recommendations(db):
    rows = await db.fetch("""WITH hours AS (
        SELECT *, date_trunc('hour',now())-hour AS age FROM billing_hours
        WHERE hour >= date_trunc('hour',now())-interval '30 days' AND hour<date_trunc('hour',now()))
        SELECT service,resource,sku,count(*) FILTER(WHERE age<=interval '1 day') AS n24,
        max(cpu_peak) FILTER(WHERE age<=interval '1 day') AS max24,
        count(*) FILTER(WHERE age<=interval '7 days') AS n7,avg(cpu_peak) FILTER(WHERE age<=interval '7 days') AS avg7,
        count(*) AS n30,sum(io_ops) AS io30,(array_agg(quantity ORDER BY hour DESC))[1] AS last_quantity
        FROM hours GROUP BY service,resource,sku""")
    reviews = {r["id"] for r in await db.fetch("SELECT id FROM cost_reviews")}
    result = [rec for row in rows if (rec := recommend(row))]
    for rec in result:
        rec["status"] = "review requested" if rec["id"] in reviews else "open"
    return sorted(result, key=lambda r: (-r["monthly_savings_usd"], r["id"]))


@router.get("/recommendations")
async def list_recommendations(request: Request):
    return await recommendations(request.app.state.db)


@router.post("/recommendations/{key}/apply")
async def request_review(key: str, request: Request):
    db = request.app.state.db
    if not any(r["id"] == key for r in await recommendations(db)):
        raise HTTPException(404, "Recommendation is no longer active")
    await db.execute(
        "INSERT INTO cost_reviews(id) VALUES ($1) ON CONFLICT DO NOTHING", key
    )
    return {"id": key, "status": "review requested"}


@router.get("/summary")
async def summary(request: Request):
    db = request.app.state.db
    rows = await db.fetch("""SELECT date_trunc('day',hour) AS day,
        CASE
            WHEN sku='gp3' OR lower(sku) ~ '(storage|ebs|s3|efs|glacier)' THEN 'storage'
            WHEN sku='transfer' OR lower(sku) ~ '(transfer|egress|cloudfront|data_transfer)' THEN 'transfer'
            ELSE 'compute'
        END AS category,
        sum(cost)::float AS usd FROM billing_hours WHERE hour >= date_trunc('hour',now())-interval '30 days'
        GROUP BY 1,2 ORDER BY 1,2""")
    recs = await recommendations(db)
    spikes = await db.fetch("""WITH hourly AS (
        SELECT service,hour,sum(cost) AS usd FROM billing_hours WHERE sku='transfer'
        AND hour>=date_trunc('hour',now())-interval '8 days' GROUP BY service,hour
        ), prior AS (SELECT *,avg(usd) OVER w AS normal,count(*) OVER w AS samples
        FROM hourly WINDOW w AS (PARTITION BY service ORDER BY hour RANGE BETWEEN
        interval '168 hours' PRECEDING AND interval '1 hour' PRECEDING))
        SELECT service,hour,usd::float AS usd,normal::float AS baseline_usd FROM prior
        WHERE hour>=date_trunc('hour',now())-interval '24 hours' AND samples=168
        AND usd>=normal+1 AND usd>3*normal ORDER BY hour DESC,service""")
    return {
        "days": [dict(r) for r in rows],
        "total_usd": round(sum(r["usd"] for r in rows), 2),
        "monthly_savings_usd": round(sum(r["monthly_savings_usd"] for r in recs), 2),
        "recommendations": recs,
        "transfer_spikes": [dict(s) for s in spikes],
    }
