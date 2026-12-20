"""Async JSON caching for FastAPI service functions."""
import asyncio
import hashlib
import inspect
import json
import time
import weakref
from collections import OrderedDict
from functools import wraps


def _encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


class Memory:
    """Bounded LRU for one event loop."""

    def __init__(self, capacity=512, clock=time.monotonic):
        if type(capacity) is not int or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        self.capacity, self.clock = capacity, clock
        self.data = OrderedDict()

    async def get(self, key):
        if key in self.data:
            deadline, value = self.data.pop(key)
            if deadline > self.clock():
                self.data[key] = deadline, value
                return value
        return None

    async def set(self, key, value, *, ex):
        self.data[key] = self.clock() + ex, value
        self.data.move_to_end(key)
        if len(self.data) > self.capacity:
            self.data.popitem(last=False)

    async def delete(self, key):
        return int(self.data.pop(key, None) is not None)


class Cache:
    """Use Memory or an asynchronous Redis-compatible client."""

    def __init__(self, backend=None, namespace="fct:v1"):
        self.backend = Memory() if backend is None else backend
        self.namespace = namespace
        self.hits = self.misses = 0

    def __call__(self, ttl=60, *, key=None):
        if type(ttl) is not int or ttl <= 0:
            raise ValueError("ttl must be a positive integer in seconds")

        def decorate(fn):
            if not inspect.iscoroutinefunction(fn):
                raise TypeError("decorate an async function")
            signature = inspect.signature(fn)
            locks = weakref.WeakValueDictionary()

            def address(*args, **kwargs):
                bound = signature.bind(*args, **kwargs)
                bound.apply_defaults()
                parts = bound.arguments if key is None else key(*args, **kwargs)
                digest = hashlib.sha256(_encode(parts).encode()).hexdigest()
                name = f"{self.namespace}:{fn.__module__}.{fn.__qualname__}:{digest}"
                return name, locks.setdefault(name, asyncio.Lock())

            async def invalidate(*args, **kwargs):
                name, lock = address(*args, **kwargs)
                async with lock:
                    return await self.backend.delete(name)

            @wraps(fn)
            async def cached(*args, **kwargs):
                name, lock = address(*args, **kwargs)
                async with lock:
                    raw = await self.backend.get(name)
                    if raw is None:
                        self.misses += 1
                        raw = _encode(await fn(*args, **kwargs))
                        await self.backend.set(name, raw, ex=ttl)
                    else:
                        self.hits += 1
                    return json.loads(raw)

            cached.invalidate = invalidate
            return cached
        return decorate
