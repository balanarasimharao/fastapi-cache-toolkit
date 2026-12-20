import asyncio
import os
import unittest
import uuid

from fastapi_cache_toolkit import Cache, Memory


class CacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_ttl_and_defaults(self):
        now = [0]
        cache = Cache(Memory(clock=lambda: now[0]))

        @cache(5)
        async def number(x=1):
            return [x, now[0]]

        (await number()).append(99)
        now[0] = 4
        self.assertEqual(await number(x=1), [1, 0])
        now[0] = 5
        self.assertEqual(await number(1), [1, 5])
        self.assertEqual((cache.hits, cache.misses), (1, 2))

    async def test_concurrent_null(self):
        cache = Cache()

        @cache()
        async def query():
            await asyncio.sleep(0.01)

        self.assertEqual(await asyncio.gather(*(query() for _ in range(10))), [None]*10)
        self.assertEqual(cache.misses, 1)

    async def test_custom_key(self):
        cache = Cache()

        @cache(key=lambda user, noise: user)
        async def load(user, noise):
            return user

        await load("a", 1)
        await load("a", 2)
        self.assertEqual(await load("b", 2), "b")
        self.assertEqual(cache.hits, 1)
        self.assertEqual(await load.invalidate("a", 3), 1)

    async def test_retry(self):
        cache = Cache()

        @cache()
        async def flaky():
            if cache.misses == 1:
                raise RuntimeError
            return 42

        with self.assertRaises(RuntimeError):
            await flaky()
        self.assertEqual(await flaky(), 42)

    async def test_capacity(self):
        backend = Memory(1)
        await backend.set("a", "1", ex=10)
        await backend.set("b", "2", ex=10)
        self.assertIsNone(await backend.get("a"))

    async def test_invalid_ttl(self):
        for bad in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                Cache()(bad)

    @unittest.skipUnless(os.getenv("TEST_CACHE_URL"), "Set TEST_CACHE_URL")
    async def test_server(self):
        from redis.asyncio import Redis
        client = Redis.from_url(os.environ["TEST_CACHE_URL"])
        self.addAsyncCleanup(client.aclose)
        cache = Cache(client, namespace=uuid.uuid4().hex)

        @cache(1)
        async def value():
            return cache.misses

        self.assertEqual(await value(), 1)
        self.assertEqual(await value(), 1)
        await asyncio.sleep(1.15)
        self.assertEqual(await value(), 2)
        self.assertEqual(await value.invalidate(), 1)


class ApiTests(unittest.TestCase):
    def test_demo(self):
        from fastapi.testclient import TestClient
        from examples.app import app
        with TestClient(app) as http:
            path = "/items/12"
            first = http.get(path).json()
            self.assertEqual(first["id"], 12)
            self.assertEqual(http.get(path).json(), first)
            self.assertTrue(http.delete(path).json()["removed"])
            self.assertNotEqual(http.get(path).json(), first)
            self.assertEqual(http.get("/stats").json()["hits"], 1)
