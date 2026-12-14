import json
from datetime import datetime
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request

from .predictions import ForecastSource, load_history
from ...alert_text import HIGH_USAGE_PERCENT, RESTART_LIMIT, describe_alert, describe_explanation
from ...language import narrate

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])
FIELDS = (
    "id,service,instance_id,metric,severity,status,observed_at,last_seen,resolved_at,"
    "snapshot,coalesce(snapshot ->> 'previous_value', CASE WHEN metric <> 'pod_restarts' "
    "THEN (history -> -2) ->> metric END) AS previous_reading"
)


def alert_card(row):
    alert = dict(row)
    snapshot = json.loads(alert.pop("snapshot"))
    previous = alert.pop("previous_reading")
    alert["title"], alert["description"] = describe_alert(
        alert["metric"], snapshot, float(previous) if previous is not None else None
    )
    return alert


async def restart_count(db, source, stamp):
    # Each bucket must have a sample. Counter resets start a new series.
    return await db.fetchval(
        """WITH buckets AS (
        SELECT time_bucket('1 minute',time) AS minute, last(value,time) AS value
        FROM metrics WHERE service=$1 AND instance_id=$2 AND metric_name='pod_restarts'
        AND time >= $3::timestamptz - interval '6 minutes' AND time < $3
        GROUP BY 1), changes AS (
        SELECT value,lag(value) OVER(ORDER BY minute) AS prior FROM buckets)
        SELECT CASE WHEN count(*)=6 THEN sum(CASE WHEN value>=prior THEN value-prior
        WHEN prior IS NOT NULL THEN value END) END FROM changes""",
        source.service,
        source.instance_id,
        stamp,
    )


async def analyze(state, source):
    history = await load_history(source, state.db)
    stamp = datetime.fromisoformat(history[-1]["time"])
    previous = await state.db.fetchval(
        "SELECT observed_at FROM analysis_cursors WHERE service=$1 AND instance_id=$2",
        source.service,
        source.instance_id,
    )
    if previous and previous >= stamp:
        return
    response = await state.ml.post("/api/predict", json={"history": history})
    if response.status_code != 200:
        raise HTTPException(
            response.status_code if response.status_code in (409, 422) else 503,
            "Prediction unavailable for this window",
        )
    result = response.json()
    async with state.db.acquire() as db, db.transaction():
        advanced = await db.fetchval(
            """INSERT INTO analysis_cursors VALUES($1,$2,$3)
          ON CONFLICT(service,instance_id) DO UPDATE SET observed_at=excluded.observed_at
          WHERE analysis_cursors.observed_at<excluded.observed_at RETURNING true""",
            source.service,
            source.instance_id,
            stamp,
        )
        if not advanced:
            return
        restarts = await restart_count(db, source, stamp)
        if restarts is not None:
            result["predictions"].append(
                {
                    "metric": "pod_restarts",
                    "current_value": restarts,
                    "predicted_values": [],
                    "is_anomaly": restarts >= RESTART_LIMIT,
                }
            )
        for item in result["predictions"]:
            metric = item["metric"]
            high = (
                item["is_anomaly"]
                if metric == "pod_restarts"
                else (
                    metric != "request_rate"
                    and max(
                        item["current_value"],
                        *(v["value"] for v in item["predicted_values"]),
                    )
                    >= HIGH_USAGE_PERCENT
                )
            )
            if item["is_anomaly"] or high:
                if high:
                    # Keep the original evidence immutable when a medium incident escalates.
                    await db.execute(
                        """UPDATE alerts SET status='ESCALATED',resolved_at=$4
                        WHERE service=$1 AND instance_id=$2 AND metric=$3 AND severity='MEDIUM'
                        AND status IN ('ACTIVE','ACKNOWLEDGED')""",
                        source.service,
                        source.instance_id,
                        metric,
                        stamp,
                    )
                await db.execute(
                    """INSERT INTO alerts(service,instance_id,metric,severity,observed_at,last_seen,snapshot,history)
                  VALUES($1,$2,$3,$4,$5,$5,$6::jsonb,$7::jsonb)
                  ON CONFLICT(service,instance_id,metric) WHERE status IN ('ACTIVE','ACKNOWLEDGED')
                  DO UPDATE SET last_seen=excluded.last_seen""",
                    source.service,
                    source.instance_id,
                    metric,
                    "HIGH" if high else "MEDIUM",
                    stamp,
                    json.dumps(
                        {
                            **item,
                            "previous_value": history[-2].get(metric) if len(history) > 1 else None,
                            "model": result["model"],
                            "model_version": result["model_version"],
                        }
                    ),
                    json.dumps(history),
                )
            else:
                await db.execute(
                    """UPDATE alerts SET status='RESOLVED',resolved_at=$4
                  WHERE service=$1 AND instance_id=$2 AND metric=$3 AND status IN ('ACTIVE','ACKNOWLEDGED')""",
                    source.service,
                    source.instance_id,
                    metric,
                    stamp,
                )

    await state.redis.publish(
        "alerts:updates",
        json.dumps(
            {
                "service": source.service,
                "instance_id": source.instance_id,
                "observed_at": stamp.isoformat(),
            }
        ),
    )


@router.post("/scan")
async def scan(source: ForecastSource, request: Request):
    if source.instance_id is None:
        raise HTTPException(422, "Select an instance")
    try:
        await analyze(request.app.state, source)
    except httpx.RequestError as exc:
        raise HTTPException(503, "ML service unavailable") from exc
    return [
        alert_card(row)
        for row in await request.app.state.db.fetch(
            f"SELECT {FIELDS} FROM alerts WHERE service=$1 AND instance_id=$2 ORDER BY observed_at DESC LIMIT 50",
            source.service,
            source.instance_id,
        )
    ]


@router.get("")
async def alerts(request: Request):
    return [
        alert_card(row)
        for row in await request.app.state.db.fetch(
            f"SELECT {FIELDS} FROM alerts ORDER BY observed_at DESC LIMIT 100"
        )
    ]


@router.put("/{key}/acknowledge")
async def acknowledge(key: UUID, request: Request):
    row = await request.app.state.db.fetchrow(
        "UPDATE alerts SET status='ACKNOWLEDGED' WHERE id=$1 AND status IN ('ACTIVE','ACKNOWLEDGED') RETURNING status",
        key,
    )
    if not row:
        raise HTTPException(409, "No active alert to acknowledge")
    await request.app.state.redis.publish(
        "alerts:updates", json.dumps({"id": str(key), **dict(row)})
    )
    return dict(row)


async def explain_alert(state, key):
    row = await state.db.fetchrow("SELECT * FROM alerts WHERE id=$1", key)
    if not row:
        raise HTTPException(404, "Alert not found")
    if row["explanation"]:
        return json.loads(row["explanation"])
    if row["metric"] == "pod_restarts":
        count = json.loads(row["snapshot"])["current_value"]
        evidence = {
            "metric": "pod_restarts",
            "generator": "counter rule",
            "count": count,
        }
        return {**evidence, "summary": describe_explanation(evidence)}
    try:
        r = await state.ml.post(
            "/api/explain",
            json={"metric": row["metric"], "history": json.loads(row["history"])},
        )
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Explanation engine unavailable") from exc
    evidence = r.json()
    evidence["summary"], evidence["generator"] = await narrate(
        "Explain this forecast in everyday English. Use the supplied numbers and units. "
        "Describe what influenced the estimate. Avoid claims about what caused an incident.",
        json.dumps(evidence),
        describe_explanation(evidence),
    )
    stored = await state.db.fetchval(
        "UPDATE alerts SET explanation=coalesce(explanation,$2::jsonb) WHERE id=$1 RETURNING explanation",
        key,
        json.dumps(evidence),
    )
    return json.loads(stored)


@router.get("/{key}/explanation")
async def explanation(key: UUID, request: Request):
    evidence = await explain_alert(request.app.state, key)
    # Historical explanations retain their original model output and generator.
    return {**evidence, "plain_summary": describe_explanation(evidence)}
