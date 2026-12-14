import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

from ..config import CHANNEL, settings

router = APIRouter()


@router.websocket("/ws/metrics")
async def stream_metrics(socket: WebSocket):
    await stream(socket, CHANNEL)


@router.websocket("/ws/alerts")
async def stream_alerts(socket: WebSocket):
    await stream(socket, "alerts:updates")


async def stream(socket: WebSocket, channel: str):
    origin = socket.headers.get("origin")
    if origin is not None and origin not in settings.browser_origins:
        await socket.close(code=1008)
        return

    async def wait_for_close():
        while (await socket.receive())["type"] != "websocket.disconnect":
            pass

    async def forward(subscription):
        async for message in subscription.listen():
            if message["type"] == "message":
                await socket.send_text(message["data"])

    try:
        async with socket.app.state.redis.pubsub() as subscription:
            await subscription.subscribe(channel)
            # Establish the subscription before the client loads its history.
            if await subscription.get_message(timeout=5) is None:
                await socket.close(code=1013)
                return
            await socket.accept()
            tasks = [
                asyncio.create_task(wait_for_close()),
                asyncio.create_task(forward(subscription)),
            ]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except WebSocketDisconnect:
        pass
    except RedisError:
        await socket.close(code=1013)
