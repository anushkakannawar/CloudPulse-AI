from pathlib import Path

import asyncpg
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis

STREAM = "metrics"
GROUP = "metric-writers"
CHANNEL = "metrics:persisted"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore"
    )
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "cloudpulse"
    postgres_user: str = "cloudpulse"
    postgres_password: SecretStr = SecretStr("cloudpulse_dev")
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: SecretStr = SecretStr("")
    ml_service_host: str = "localhost"
    ml_service_port: int = 8001
    cors_origins: str = "http://localhost:3000"

    @property
    def browser_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",")]


settings = Settings()


def redis_client() -> Redis:
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password.get_secret_value() or None,
        decode_responses=True,
        socket_connect_timeout=5,
    )


async def database_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        min_size=1,
        max_size=5,
        command_timeout=15,
    )
