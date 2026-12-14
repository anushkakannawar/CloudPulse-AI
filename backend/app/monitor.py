import asyncio
import logging
import os
from fastapi import HTTPException
from .api.routes.alerts import analyze
from .api.routes.predictions import ForecastSource
from .main import app
from .api.routes.agent_runs import propose, publish_run, verify_run


async def monitor():
    targets = [
        t.strip()
        for t in os.getenv("AUTO_REMEDIATE_TARGETS", "kubernetes,terraform").split(",")
        if t.strip() in ("kubernetes", "terraform")
    ] or ["kubernetes"]
    async with app.router.lifespan_context(app):
        while True:
            rows = await app.state.db.fetch(
                """SELECT DISTINCT service,instance_id FROM metrics
               WHERE metric_name='cpu_utilization' AND time BETWEEN now()-interval '2 minutes' AND now()"""
            )
            for row in rows:
                try:
                    await analyze(app.state, ForecastSource(**dict(row)))
                    for target in targets:
                        new = await app.state.db.fetch(
                            """SELECT a.id,a.metric FROM alerts a WHERE service=$1 AND instance_id=$2
                          AND severity='HIGH' AND status='ACTIVE' AND NOT EXISTS
                          (SELECT FROM agent_runs r WHERE r.alert_id=a.id AND r.target=$3)""",
                            row["service"],
                            row["instance_id"],
                            target,
                        )
                        for alert in new:
                            if target == "terraform" and alert["metric"] == "pod_restarts":
                                continue
                            await propose(app.state, alert["id"], target)
                    pending = await app.state.db.fetch(
                        """SELECT r.id,r.status FROM agent_runs r
                        JOIN alerts a ON a.id=r.alert_id WHERE a.service=$1 AND a.instance_id=$2 AND
                        (r.status IN ('AWAITING_METRICS','NEEDS_REVIEW') OR
                         (r.status='LOCAL_REVIEW' AND a.status='ACTIVE' AND $3))""",
                        row["service"],
                        row["instance_id"],
                        os.getenv("GITHUB_AUTO_DRAFT", "false").lower() == "true",
                    )
                    for run in pending:
                        try:
                            if run["status"] == "LOCAL_REVIEW":
                                await publish_run(app.state, run["id"])
                            else:
                                await verify_run(app.state, run["id"])
                        except HTTPException as exc:
                            logging.info("Run %s: %s", run["id"], exc.detail)
                except HTTPException as exc:
                    if exc.status_code != 409:
                        logging.warning("Analysis %s: %s", row["service"], exc.detail)
                except Exception:
                    logging.exception("Analysis failed for %s", row["service"])
            await asyncio.sleep(30)


if __name__ == "__main__":
    asyncio.run(monitor())
