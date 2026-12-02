"""Check HTTP routing without starting real database services."""

import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from langchain_core.messages import AIMessage

from src.api.app import create_app
from src.api.dependencies import ApiRuntime
from src.config import config


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = create_app()
        self.mongo = MagicMock()
        self.collection = self.mongo[config.mongodb_db_name]["threads"]
        self.app.state.runtime = ApiRuntime(self.mongo, MagicMock(), MagicMock())
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_character_routes_and_legacy_aliases(self):
        current = await self.client.get("/api/characters")
        legacy = await self.client.get("/characters")
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.json(), legacy.json())
        self.assertIn("aria", [c["slug"] for c in current.json()])
        self.assertEqual((await self.client.get("/api/characters/unknown")).status_code, 404)

    async def test_openapi_documents_only_canonical_routes(self):
        schema = (await self.client.get("/openapi.json")).json()
        self.assertIn("/api/chat", schema["paths"])
        self.assertIn("/api/threads/{thread_id}/messages", schema["paths"])
        self.assertNotIn("/chat", schema["paths"])
        self.assertEqual((await self.client.get("/api/missing")).status_code, 404)

    async def test_built_web_is_served_alongside_api(self):
        with TemporaryDirectory() as directory:
            dist = Path(directory)
            (dist / "index.html").write_text('<script src="/assets/app.js"></script>', encoding="utf-8")
            (dist / "assets").mkdir()
            (dist / "assets" / "app.js").write_text("console.log('Ready')", encoding="utf-8")
            transport = httpx.ASGITransport(app=create_app(web_dist=dist))
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                page = await client.get("/?thread=aria-example")
                self.assertEqual(page.status_code, 200)
                self.assertIn("text/html", page.headers["content-type"])
                self.assertIn("/assets/app.js", page.text)
                self.assertEqual((await client.head("/")).status_code, 200)
                self.assertEqual((await client.get("/assets/app.js")).text, "console.log('Ready')")
                self.assertEqual((await client.get("/assets/missing.js")).status_code, 404)
                self.assertEqual((await client.get("/api/characters")).status_code, 200)
                self.assertEqual((await client.get("/api/missing")).status_code, 404)
                self.assertEqual((await client.get("/docs")).status_code, 200)

    async def test_missing_web_build_reports_command_and_keeps_api_available(self):
        with TemporaryDirectory() as directory:
            transport = httpx.ASGITransport(app=create_app(web_dist=Path(directory) / "dist"))
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.get("/")
                self.assertEqual(response.status_code, 503)
                self.assertIn("uv run build", response.text)
                self.assertEqual((await client.get("/api/characters")).status_code, 200)

    async def test_runtime_health_and_uninitialized_runtime(self):
        response = await self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["qdrant"], "disabled")
        del self.app.state.runtime
        self.assertEqual((await self.client.get("/api/health")).status_code, 503)

    async def test_create_thread_and_send_first_message(self):
        created = await self.client.post("/api/threads", json={"character_slug": "aria"})
        self.assertEqual(created.status_code, 201)
        thread_id = created.json()["thread_id"]
        self.assertTrue(thread_id.startswith("aria-"))
        self.collection.find_one.return_value = {"thread_id": thread_id, "character_slug": "aria"}
        with (
            patch("src.api.routes.threads.get_thread_character", return_value=None),
            patch(
                "src.api.dependencies.run_chat_turn",
                return_value={"messages": [AIMessage(content="Hello, Rowan.")], "turn_count": 1},
            ) as turn,
        ):
            response = await self.client.post(f"/api/threads/{thread_id}/messages", json={"message": "Hello"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["response"], "Hello, Rowan.")
        self.assertEqual(turn.call_args.kwargs["thread_id"], thread_id)
        self.assertEqual(self.collection.update_one.call_count, 2)

    async def test_direct_chat_rejects_character_mismatch(self):
        self.collection.find_one.return_value = {"character_slug": "kai"}
        response = await self.client.post("/api/chat", json={"character": "aria", "thread_id": "kai-test", "message": "Hello"})
        self.assertEqual(response.status_code, 409)

    async def test_empty_message_is_rejected(self):
        response = await self.client.post("/api/chat", json={"character": "aria", "message": ""})
        self.assertEqual(response.status_code, 422)

    async def test_unknown_thread_and_existing_empty_thread(self):
        with patch("src.api.routes.threads.get_graph_state", return_value=SimpleNamespace(values={})):
            self.collection.find_one.return_value = None
            self.assertEqual((await self.client.get("/api/threads/missing/messages")).status_code, 404)
            self.collection.find_one.return_value = {"thread_id": "aria-empty"}
            response = await self.client.get("/api/threads/aria-empty/messages")
            self.assertEqual(response.json(), [])

    async def test_naive_mongo_timestamps_serialize_as_utc(self):
        naive_utc = datetime(2026, 12, 2, 7, 22, 0)
        cursor = MagicMock()
        cursor.sort.return_value.limit.return_value = [
            {
                "thread_id": "aria-utc1",
                "character_slug": "aria",
                "character_name": "Aria",
                "created_at": naive_utc,
                "updated_at": naive_utc,
            }
        ]
        self.collection.find.return_value = cursor
        response = await self.client.get("/api/threads")
        self.assertEqual(response.status_code, 200)
        thread = response.json()[0]
        self.assertTrue(thread["updated_at"].endswith(("Z", "+00:00")))
