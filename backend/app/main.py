from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from asyncpg import PostgresError
from redis.exceptions import RedisError

from .api.routes.metrics import router as metrics_router
from .api.routes.alerts import router as alerts_router
from .api.routes.agent_runs import router as agent_router
from .api.routes.assistant import router as rag_router
from .api.routes.costs import router as costs_router
from .db.schema import migrate
from .api.routes.predictions import router as predictions_router
from .api.websocket import router as websocket_router
from .config import database_pool, redis_client, settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with (
        await database_pool() as db,
        redis_client() as redis,
        httpx.AsyncClient(
            base_url=f"http://{settings.ml_service_host}:{settings.ml_service_port}",
            timeout=httpx.Timeout(45, connect=3),
        ) as ml,
    ):
        app.state.db = db
        await migrate(db)
        app.state.redis = redis
        app.state.ml = ml
        yield


app = FastAPI(title="CloudPulse AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.browser_origins,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)
app.include_router(metrics_router)
app.include_router(costs_router)
app.include_router(alerts_router)
app.include_router(agent_router)
app.include_router(rag_router)
app.include_router(predictions_router)
app.include_router(websocket_router)


@app.get("/health")
async def health():
    try:
        await app.state.redis.ping()
        await app.state.db.execute("SELECT 1 FROM metrics LIMIT 0")
    except (RedisError, PostgresError, OSError, TimeoutError) as exc:
        raise HTTPException(503, "Metrics storage unavailable") from exc
    return {"status": "ok"}
