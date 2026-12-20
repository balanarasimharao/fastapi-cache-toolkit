# Cache configuration

## Choose storage

`Cache()` stores up to 512 entries in a single event loop. To change the bound, use
`Cache(Memory(capacity=100))` after importing Memory from fastapi_cache_toolkit.
Least recently used entries are evicted first. Expired entries disappear on read or eviction.

For Redis or Valkey, install the redis extra and pass a client:

```python
import os
from redis.asyncio import Redis
from fastapi_cache_toolkit import Cache

client = Redis.from_url(os.environ["CACHE_URL"])
cache = Cache(client, namespace="store:prod:v2")
```

Use a separate namespace per application, deployment and schema version.
The demo accepts CACHE_URL, for example redis://localhost:6379/0.
Close the client with `await client.aclose()` during shutdown as in [the demo](../examples/app.py).
Connection errors propagate to the caller.

## Key design

Default keys combine namespace, module, qualified function name and a hash of bound arguments including defaults.
Use JSON data with string object keys, finite numbers, lists, strings, booleans and null.
Results round-trip through JSON even on misses. Convert models to JSON-compatible dictionaries first.

```python
@cache(ttl=60, key=lambda tenant, sku, trace_id: [tenant, sku])
async def stock(tenant, sku, trace_id):
    return {"tenant": tenant, "sku": sku, "units": 4}
```

Here the tracing ID has no effect on stock. Include every input that changes the result, especially tenant,
user, permissions and locale. Never cache access checks or secrets. Invalidate with the same call signature.
TTL is a positive integer in seconds and starts after computation. Reads do not extend it.

## Concurrency

Concurrent calls for one key on the same decorated function share a local lock.
Avoid recursive calls with the same key. Separate processes can compute the same miss or race with invalidation.
Use versioned keys or bypass caching when stale reads are unacceptable.
Exceptions are not cached. Each failed computation still counts as a miss.

## Packaging

Install build with `python -m pip install build`, then run `python -m build`.
Check name availability and the contents of both distributions before publishing.
