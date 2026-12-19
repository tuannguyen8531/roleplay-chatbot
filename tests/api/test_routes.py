"""Check HTTP routing against an in-memory SQLite database."""

import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
from langchain_core.messages import AIMessage

from src.api.app import create_app
from src.api.dependencies import ApiRuntime
from src.config import config
from src.models.character import Character
from src.services import characters
from src.services.database import Database
from src.services.threads import create_thread_document, get_thread_document


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = create_app()
        self.db = Database(":memory:")
        self.addCleanup(self.db.close)

        with self.db.transaction() as conn:
            characters._insert_character_row(
                conn,
                characters._character_document(Character("Aria", "Ranger", "Forest", "Hi", slug="aria", generated_slug=False)),
            )
        self.enterContext(patch.object(characters, "_db", self.db))
        self.app.state.runtime = ApiRuntime(self.db, self.db.checkpointer, MagicMock())
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_character_routes_and_legacy_aliases(self):
        current = await self.client.get("/api/characters")
        legacy = await self.client.get("/characters")
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.json(), legacy.json())
        self.assertIn("aria", [c["slug"] for c in current.json()])
        self.assertEqual((await self.client.get("/api/characters/unknown")).status_code, 404)

    async def test_create_and_delete_character_with_generated_slug(self):
        profile = {"name": "An Hòa", "persona": "Merchant", "background": "Village", "greeting": "Hello"}
        invalid = await self.client.post("/api/characters", json=profile | {"slug": "manual"})
        self.assertEqual(invalid.status_code, 422)
        created = await self.client.post("/api/characters", json=profile)
        self.assertEqual(created.status_code, 201)
        slug = created.json()["slug"]
        self.assertIsNotNone(re.fullmatch(r"[a-z0-9]{7}", slug))
        self.assertEqual((await self.client.get(f"/api/characters/{slug}")).json()["name"], "An Hòa")
        self.assertIn(slug, [row["slug"] for row in (await self.client.get("/api/characters")).json()])

        owner = characters.get_character(slug, by_slug=True)
        assert owner is not None
        create_thread_document(self.db, owner, thread_id="old-thread")

        deleted = await self.client.delete(f"/api/characters/{slug}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual((await self.client.get(f"/api/characters/{slug}")).status_code, 404)
        self.assertNotIn(slug, [row["slug"] for row in (await self.client.get("/api/characters")).json()])
        self.assertEqual((await self.client.delete(f"/api/characters/{slug}")).status_code, 404)
        self.assertEqual((await self.client.post("/api/threads/old-thread/messages", json={"message": "Hi"})).status_code, 404)
        history = await self.client.get("/api/threads/old-thread/messages")
        self.assertEqual(history.status_code, 404)

    async def test_partial_character_delete_is_retryable(self):
        with patch.object(characters, "purge_character", side_effect=RuntimeError("database busy")):
            response = await self.client.delete("/api/characters/aria")
        self.assertEqual(response.status_code, 503)
        self.assertIn("Retry", response.json()["detail"])
        self.assertEqual((await self.client.get("/api/characters/aria")).status_code, 404)
        self.assertEqual((await self.client.delete("/api/characters/aria")).status_code, 204)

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
        self.assertEqual(response.json()["storage"], "sqlite")
        self.assertEqual(response.json()["archive"], "ok")
        del self.app.state.runtime
        self.assertEqual((await self.client.get("/api/health")).status_code, 503)

    async def test_create_thread_and_send_first_message(self):
        created = await self.client.post("/api/threads", json={"character_slug": "aria"})
        self.assertEqual(created.status_code, 201)
        thread_id = created.json()["thread_id"]
        self.assertTrue(thread_id.startswith("aria-"))
        with patch(
            "src.api.dependencies.run_chat_turn", return_value={"messages": [AIMessage(content="Hello, Rowan.")], "turn_count": 1}
        ) as turn:
            response = await self.client.post(f"/api/threads/{thread_id}/messages", json={"message": "Hello"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["response"], "Hello, Rowan.")
        self.assertEqual(turn.call_args.kwargs["thread_id"], thread_id)
        stored = get_thread_document(self.db, thread_id)
        assert stored is not None
        self.assertEqual(stored["turn_count"], 1)
        self.assertEqual(stored["message_count"], 1)

    async def test_streamed_reply_is_saved_and_replayed_as_one_assistant_message(self):
        created = await self.client.post("/api/threads", json={"character_slug": "aria"})
        path = f"/api/threads/{created.json()['thread_id']}/messages"
        requests = []
        first_delta = Event()

        class Reply(httpx.SyncByteStream):
            def __iter__(self):
                yield b'{"message":{"content":"First.","thinking":"hidden"}}\n'
                if not first_delta.wait(timeout=3):
                    raise RuntimeError("The API buffered the first delta")
                yield b'{"message":{"content":"\\n\\nSecond."}}\n{"done":true}\n'

        def ollama(request: httpx.Request) -> httpx.Response:
            payload = json.loads(request.content)
            self.assertTrue(payload["stream"])
            requests.append(payload["messages"])
            return httpx.Response(200, stream=Reply())

        async def observe_stream(scope, receive, send):
            async def observe(event):
                if b'"type": "delta"' in event.get("body", b""):
                    first_delta.set()
                await send(event)

            await self.app(scope, receive, observe)

        with (
            httpx.Client(transport=httpx.MockTransport(ollama)) as upstream,
            patch("src.services.llm.ollama.httpx.stream", upstream.stream),
            patch("src.services.llm.ollama.log_ai_request"),
            patch("src.services.llm.ollama.log_ai_response"),
            patch.object(config, "streaming", True),
            patch.object(config, "llm_provider", "ollama"),
        ):
            headers = {"Accept": "application/x-ndjson"}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=observe_stream), base_url="http://test") as client:
                response = await client.post(path, headers=headers, json={"message": "Hello"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["content-type"], "application/x-ndjson")
            events = [json.loads(line) for line in response.text.splitlines()]
            self.assertEqual(events[:-1], [{"type": "delta", "text": "First."}, {"type": "delta", "text": "\n\nSecond."}])
            self.assertEqual(events[-1]["type"], "done")
            self.assertEqual(events[-1]["result"]["response"], "First.\n\nSecond.")
            saved = await self.client.get(path)
            self.assertEqual(
                saved.json(), [{"role": "human", "content": "Hello"}, {"role": "assistant", "content": "First.\n\nSecond."}]
            )
            await self.client.post(path, headers=headers, json={"message": "Go on"})

        self.assertEqual([msg["content"] for msg in requests[1] if msg["role"] == "assistant"], ["Hi", "First.\n\nSecond."])

    async def test_incomplete_stream_does_not_save_partial_assistant_reply(self):
        created = await self.client.post("/api/threads", json={"character_slug": "aria"})
        thread_id = created.json()["thread_id"]
        path = f"/api/threads/{thread_id}/messages"
        transport = httpx.MockTransport(lambda _: httpx.Response(200, text='{"message":{"content":"Incomplete"}}\n'))
        with (
            httpx.Client(transport=transport) as upstream,
            patch("src.services.llm.ollama.httpx.stream", upstream.stream),
            patch("src.services.llm.ollama.log_ai_request"),
            patch("src.services.llm.base.log_error"),
            patch.object(config, "streaming", True),
            patch.object(config, "llm_provider", "ollama"),
        ):
            response = await self.client.post(path, headers={"Accept": "application/x-ndjson"}, json={"message": "Hello"})
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual([event["type"] for event in events], ["delta", "error"])
        self.assertEqual((await self.client.get(path)).json(), [])
        stored = get_thread_document(self.db, thread_id)
        assert stored is not None
        self.assertEqual(stored["turn_count"], 0)

    async def test_failed_non_streaming_turn_does_not_persist_user_message(self):
        created = await self.client.post("/api/threads", json={"character_slug": "aria"})
        thread_id = created.json()["thread_id"]
        path = f"/api/threads/{thread_id}/messages"
        provider = MagicMock()
        provider.invoke.side_effect = [AIMessage(content="First reply."), RuntimeError("403 forbidden")]

        with (
            patch("src.graph.nodes.entry._db", None),
            patch("src.graph.nodes.generate.get_llm", return_value=provider),
            patch.object(config, "llm_provider", "openai"),
        ):
            ok = await self.client.post(path, json={"message": "First message"})
            self.assertEqual(ok.status_code, 200)

            with self.assertRaises(RuntimeError):
                await self.client.post(path, json={"message": "Failed message"})

        self.assertEqual(
            (await self.client.get(path)).json(),
            [{"role": "human", "content": "First message"}, {"role": "assistant", "content": "First reply."}],
        )

    async def test_openai_stream_strips_reasoning_and_returns_ndjson(self):
        created = await self.client.post("/api/threads", json={"character_slug": "aria"})
        path = f"/api/threads/{created.json()['thread_id']}/messages"
        sse = "\n".join(
            [
                'data: {"choices": [{"delta": {"reasoning_content": "hidden thoughts"}}]}',
                'data: {"choices": [{"delta": {"content": "<think>more hidden</think>\\n\\nFirst."}}]}',
                'data: {"choices": [{"delta": {"content": "\\n\\nSecond."}, "finish_reason": "stop"}]}',
                "data: [DONE]",
                "",
            ]
        )
        transport = httpx.MockTransport(lambda _: httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"}))
        with (
            httpx.Client(transport=transport) as upstream,
            patch("src.services.llm.openai.httpx.stream", upstream.stream),
            patch("src.services.llm.openai.log_ai_request"),
            patch("src.services.llm.openai.log_ai_response"),
            patch.object(config, "streaming", True),
            patch.object(config, "llm_provider", "openai"),
            patch.object(config, "openai_base_url", "http://gateway:8080/v1"),
            patch.object(config, "openai_model", "reasoning-model"),
        ):
            response = await self.client.post(path, headers={"Accept": "application/x-ndjson"}, json={"message": "Hello"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/x-ndjson")
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual(events[:-1], [{"type": "delta", "text": "First."}, {"type": "delta", "text": "\n\nSecond."}])
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["result"]["response"], "First.\n\nSecond.")
        self.assertEqual(
            (await self.client.get(path)).json(),
            [{"role": "human", "content": "Hello"}, {"role": "assistant", "content": "First.\n\nSecond."}],
        )

    async def test_direct_chat_rejects_character_mismatch(self):
        kai = Character("Kai", "Mage", "Tower", "Yo", slug="kai")
        create_thread_document(self.db, kai, thread_id="kai-test")
        response = await self.client.post("/api/chat", json={"character": "aria", "thread_id": "kai-test", "message": "Hello"})
        self.assertEqual(response.status_code, 409)

    async def test_empty_message_is_rejected(self):
        response = await self.client.post("/api/chat", json={"character": "aria", "message": ""})
        self.assertEqual(response.status_code, 422)

    async def test_unknown_thread_and_existing_empty_thread(self):
        with patch("src.api.routes.threads.get_graph_state", return_value=SimpleNamespace(values={})):
            self.assertEqual((await self.client.get("/api/threads/missing/messages")).status_code, 404)
            aria = characters.get_character("aria", by_slug=True)
            assert aria is not None
            create_thread_document(self.db, aria, thread_id="aria-empty")
            response = await self.client.get("/api/threads/aria-empty/messages")
            self.assertEqual(response.json(), [])

    async def test_naive_timestamps_serialize_as_utc(self):
        naive_iso = "2026-12-02T07:22:00"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO threads (thread_id, character_slug, character_name, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("aria-utc1", "aria", "Aria", naive_iso, naive_iso),
            )
        response = await self.client.get("/api/threads")
        self.assertEqual(response.status_code, 200)
        thread = response.json()[0]
        self.assertTrue(thread["updated_at"].endswith(("Z", "+00:00")))
