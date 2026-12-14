import asyncio
import socket

import asyncpg
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from .config import CHANNEL, GROUP, STREAM, database_pool, redis_client


async def ensure_group(redis: Redis) -> None:
    try:
        await redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def store_batch(pool: asyncpg.Pool, payload: str) -> str:
    async with pool.acquire() as connection, connection.transaction():
        await connection.execute(
            """INSERT INTO metrics (time, service, instance_id, metric_name, value, tags)
               SELECT time, service, instance_id, metric_name, value, tags
               FROM jsonb_to_recordset($1::jsonb) AS input(
                   time timestamptz, service text, instance_id text, metric_name text,
                   value double precision, tags jsonb)
               ON CONFLICT DO NOTHING""",
            payload,
        )
        # A retried POST can contain a key already stored. Broadcast the durable
        # value even when that POST supplied a different value for the same key.
        return await connection.fetchval(
            """SELECT jsonb_build_object('metrics', jsonb_agg(to_jsonb(m)))::text
               FROM metrics m JOIN (
                   SELECT DISTINCT * FROM jsonb_to_recordset($1::jsonb) AS input(
                       time timestamptz, service text, instance_id text, metric_name text)
               ) keys USING (time, service, instance_id, metric_name)""",
            payload,
        )


async def process_entry(
    redis: Redis, pool: asyncpg.Pool, entry_id: str, fields: dict
) -> None:
    event = await store_batch(pool, fields["samples"])
    # After a crash between commit and ACK, a consumer can replay safely.
    async with redis.pipeline(transaction=True) as pipe:
        pipe.publish(CHANNEL, event)
        pipe.xack(STREAM, GROUP, entry_id)
        pipe.xdel(STREAM, entry_id)
        await pipe.execute()


async def consume(redis: Redis, pool: asyncpg.Pool, name: str) -> None:
    await ensure_group(redis)
    cursor = "0-0"
    while True:
        cursor, pending, _ = await redis.xautoclaim(
            STREAM, GROUP, name, min_idle_time=30_000, start_id=cursor, count=16
        )
        for entry_id, fields in pending:
            await process_entry(redis, pool, entry_id, fields)
        streams = await redis.xreadgroup(
            GROUP, name, {STREAM: ">"}, count=16, block=1000
        )
        for _, entries in streams:
            for entry_id, fields in entries:
                await process_entry(redis, pool, entry_id, fields)


async def main() -> None:
    async with redis_client() as redis, await database_pool() as pool:
        await consume(redis, pool, socket.gethostname())


if __name__ == "__main__":
    asyncio.run(main())
