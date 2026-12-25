"""One client per server process. Exercise /items/42 with the local example server."""

import asyncio
from contextlib import asynccontextmanager

from config import connect
from fastapi import FastAPI

from logmind_sdk import LogMindMiddleware

client = connect(heartbeat_interval=30)


@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        await asyncio.to_thread(client.close)
        print(client.stats)


app = FastAPI(lifespan=lifespan)
app.add_middleware(LogMindMiddleware, client=client)


@app.get("/items/{item_id}")
async def item(item_id: int):
    return {"item_id": item_id}
