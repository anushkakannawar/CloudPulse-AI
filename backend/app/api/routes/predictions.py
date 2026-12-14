import json
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from redis.exceptions import RedisError

from ...models.metrics import Identifier

router = APIRouter(prefix="/api/v1/predictions", tags=["predictions"])


class ForecastSource(BaseModel):
    service: Identifier
    instance_id: Identifier | None = None


async def load_history(source: ForecastSource, db):
    # A timestamp denotes the end of a completed minute. Do not train or
    # forecast from a partially filled minute at the live edge.
    rows = await db.fetch(
        """SELECT time_bucket('1 minute', time) + interval '1 minute' AS minute_end,
                  avg(value) FILTER (WHERE metric_name='cpu_utilization') AS cpu_utilization,
                  avg(value) FILTER (WHERE metric_name='memory_usage') AS memory_usage,
                  avg(value) FILTER (WHERE metric_name='request_rate') AS request_rate
           FROM metrics WHERE service=$1 AND ($2::text IS NULL OR instance_id=$2)
             AND metric_name IN ('cpu_utilization', 'memory_usage', 'request_rate')
             AND time >= date_trunc('minute', now()) - interval '8 days'
             AND time < date_trunc('minute', now())
           GROUP BY 1 HAVING count(DISTINCT metric_name)=3 ORDER BY 1""",
        source.service,
        source.instance_id,
    )
    if not rows:
        exists = await db.fetchval(
            "SELECT 1 FROM metrics WHERE service=$1 AND ($2::text IS NULL OR instance_id=$2) LIMIT 1",
            source.service,
            source.instance_id,
        )
        if not exists:
            raise HTTPException(404, "Metric source not found")
        raise HTTPException(
            409, "Waiting for complete minutes containing CPU, memory and request rate"
        )
    if rows[-1]["minute_end"] < datetime.now(timezone.utc) - timedelta(minutes=2):
        raise HTTPException(
            409, "Waiting for recent CPU, memory and request rate observations"
        )
    return [
        {
            "time": r["minute_end"].isoformat(),
            "cpu_utilization": r["cpu_utilization"],
            "memory_usage": r["memory_usage"],
            "request_rate": r["request_rate"],
        }
        for r in rows
    ]


async def forecast(source: ForecastSource, request: Request, refresh: bool):
    state = request.app.state
    key = "forecast:v1:" + source.model_dump_json()
    if not refresh:
        try:
            cached = await state.redis.get(key)
        except RedisError:
            cached = None
        if cached:
            return json.loads(cached)
    history = await load_history(source, state.db)
    try:
        response = await state.ml.post("/api/predict", json={"history": history})
    except httpx.RequestError as exc:
        raise HTTPException(503, "Prediction engine unavailable") from exc
    if response.status_code in (409, 422):
        raise HTTPException(response.status_code, response.json()["detail"])
    if response.status_code != 200:
        raise HTTPException(503, "Prediction engine could not complete this forecast")
    result = {**source.model_dump(), **response.json()}
    try:
        await state.redis.set(key, json.dumps(result), ex=30)
    except RedisError:
        pass
    return result


@router.get("/{service}")
async def latest(
    service: Identifier, request: Request, instance_id: Identifier | None = None
):
    return await forecast(
        ForecastSource(service=service, instance_id=instance_id), request, refresh=False
    )


@router.post("/forecast")
async def on_demand(source: ForecastSource, request: Request):
    return await forecast(source, request, refresh=True)
