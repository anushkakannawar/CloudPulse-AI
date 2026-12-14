import json
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AwareDatetime
from redis.exceptions import RedisError

from ...config import STREAM
from ...models.metrics import Metric, MetricBatch

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])
ROLLUPS = {"1m": "metrics_1m", "5m": "metrics_5m", "1h": "metrics_1h"}


@router.post("", status_code=202)
async def ingest(batch: MetricBatch, request: Request):
    samples = json.dumps(batch.model_dump(mode="json")["metrics"], allow_nan=False)
    try:
        entry_id = await request.app.state.redis.xadd(STREAM, {"samples": samples})
    except RedisError as exc:
        raise HTTPException(503, "Metric queue unavailable") from exc
    return {"batch_id": entry_id, "accepted": len(batch.metrics)}


@router.get("")
async def sources(request: Request):
    return [
        dict(row)
        for row in await request.app.state.db.fetch(
            """SELECT DISTINCT service, instance_id FROM metrics
           WHERE time >= now() - interval '24 hours' ORDER BY service, instance_id"""
        )
    ]


@router.get("/{service}", response_model=list[Metric])
async def latest(service: str, request: Request, instance_id: str | None = None):
    rows = await request.app.state.db.fetch(
        """SELECT DISTINCT ON (instance_id, metric_name) * FROM metrics
           WHERE service = $1 AND ($2::text IS NULL OR instance_id = $2)
           ORDER BY instance_id, metric_name, time DESC""",
        service,
        instance_id,
    )
    return [dict(row, tags=json.loads(row["tags"])) for row in rows]


@router.get("/{service}/history")
async def history(
    service: str,
    request: Request,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    metric_name: str | None = None,
    bucket: Literal["raw", "1m", "5m", "1h"] = "5m",
    instance_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=20000)] = 5000,
):
    end = end or datetime.now(timezone.utc)
    start = start or end - timedelta(hours=1)
    if start >= end or end - start > timedelta(days=31):
        raise HTTPException(422, "Choose an increasing time range of at most 31 days")
    if bucket == "raw":
        rows = await request.app.state.db.fetch(
            """SELECT * FROM metrics WHERE service = $1 AND time >= $2 AND time < $3
               AND ($4::text IS NULL OR metric_name = $4)
               AND ($5::text IS NULL OR instance_id = $5)
               ORDER BY time DESC, instance_id, metric_name LIMIT $6""",
            service,
            start,
            end,
            metric_name,
            instance_id,
            limit,
        )
        return [dict(row, tags=json.loads(row["tags"])) for row in reversed(rows)]
    if instance_id is not None:
        raise HTTPException(
            422, "Service rollups combine instances. Use bucket=raw for an instance."
        )
    view = ROLLUPS[bucket]
    rows = await request.app.state.db.fetch(
        f"""SELECT * FROM {view} WHERE service = $1 AND bucket >= $2 AND bucket < $3
            AND ($4::text IS NULL OR metric_name = $4)
            ORDER BY bucket DESC, metric_name LIMIT $5""",
        service,
        start,
        end,
        metric_name,
        limit,
    )
    return [dict(row) for row in reversed(rows)]
