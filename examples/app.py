import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi_cache_toolkit import Cache

client = None
if url := os.getenv("CACHE_URL"):
    from redis.asyncio import Redis
    client = Redis.from_url(url)

cache = Cache(client, namespace="catalog:v1")


@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        if client is not None:
            await client.aclose()


app = FastAPI(title="Catalog cache demo", lifespan=lifespan)


@cache(ttl=30)
async def lookup(item_id: int):
    return {"id": item_id, "generated_ns": str(time.time_ns())}


@app.get("/items/{item_id}")
async def item(item_id: int):
    return await lookup(item_id)


@app.delete("/items/{item_id}")
async def clear(item_id: int):
    return {"removed": bool(await lookup.invalidate(item_id))}


@app.get("/stats")
async def stats():
    return {"hits": cache.hits, "misses": cache.misses}
