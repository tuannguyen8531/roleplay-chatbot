"""Exercise the real LangGraph with local checkpoints and a fake model."""

import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from src.application.chat import chat_turn_events, get_graph_state, run_chat_turn
from src.config import config
from src.models.character import Character
from src.services.database import Database
from src.services.threads import thread_prefixes, touch_thread_document
from src.utils import locks


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.character = Character("Aria", "A ranger", "A forest", "Hello", slug="aria")
        self.checkpointer = InMemorySaver()
        self.model = Mock()
        self.model.invoke.side_effect = lambda *args, **kwargs: AIMessage(content="Welcome back, traveler.")
        for target, value in (
            ("src.graph.nodes.entry._db", None),
            ("src.graph.nodes.generate.get_llm", Mock(return_value=self.model)),
        ):
            mock = patch(target, value)
            mock.start()
            self.addCleanup(mock.stop)

    def turn(self, message, **kwargs):
        assert self.character is not None
        return run_chat_turn(
            character=self.character,
            thread_id="aria-test",
            message=message,
            checkpointer=self.checkpointer,
            **kwargs,
        )

    def test_resume_retains_character_and_conversation(self):
        self.turn("My name is Rowan.")
        result = self.turn("Do you remember me?")
        self.assertEqual(result["turn_count"], 2)
        self.assertEqual(len(result["messages"]), 4)
        self.assertEqual(result["messages"][0].content, "My name is Rowan.")
        state = get_graph_state("aria-test", self.checkpointer)
        self.assertEqual(state.values["character_name"], "Aria")
        self.assertEqual(state.values["character_slug"], "aria")
        self.assertEqual(state.values["thread_id"], "aria-test")

    def test_generated_slug_owns_only_its_own_thread_prefix(self):
        legacy = Character("Aria", "Ranger", "Forest", "Hi", slug="rangers")
        created = Character("Aria", "Merchant", "Market", "Hello", slug="x8te47z", generated_slug=True)
        self.assertEqual(thread_prefixes(legacy), ["rangers", "aria"])
        self.assertEqual(thread_prefixes(created), ["x8te47z"])

    def test_summary_survives_history_trimming(self):
        with (
            patch.object(config, "max_history_messages", 2),
            patch("src.graph.nodes.entry._summarize_messages", return_value="Rowan entered the forest."),
        ):
            self.turn("I enter the forest.")
            result = self.turn("What do I see?")
        self.assertEqual(result["conversation_summary"], "Rowan entered the forest.")
        self.assertEqual([m.type for m in result["messages"]], ["human", "ai"])
        self.assertIn("Rowan entered the forest.", self.model.invoke.call_args.args[0][0].content)

    def test_diary_is_scheduled_through_shared_workflow(self):
        executor = Mock()
        with patch.object(config, "diary_interval", 1):
            self.turn("Call me Rowan.", bg_executor=executor)
        executor.submit.assert_called_once()
        snapshot = executor.submit.call_args.args[1]
        self.assertEqual(snapshot["character_name"], "Aria")
        self.assertEqual(len(snapshot["messages"]), 2)

    def test_sqlite_checkpoints_prune_to_latest_snapshot_without_losing_state(self):
        db = Database(":memory:")
        self.addCleanup(db.close)
        for text in ("First message", "Second message", "Third message"):
            result = run_chat_turn(
                character=self.character,
                thread_id="aria-prune",
                message=text,
                checkpointer=db.checkpointer,
            )
            touch_thread_document(db, self.character, "aria-prune", result=result)

        with db.read() as conn:
            checkpoint_count = conn.execute("SELECT COUNT(*) FROM checkpoints WHERE thread_id = ?", ("aria-prune",)).fetchone()[0]
            writes_count = conn.execute("SELECT COUNT(*) FROM writes WHERE thread_id = ?", ("aria-prune",)).fetchone()[0]

        self.assertEqual(checkpoint_count, 1)
        self.assertEqual(writes_count, 0)

        state = get_graph_state("aria-prune", db.checkpointer)
        self.assertEqual(state.values["turn_count"], 3)
        self.assertEqual(
            [m.content for m in state.values["messages"] if m.type == "human"],
            ["First message", "Second message", "Third message"],
        )

    def test_failed_turn_rolls_back_user_message_for_memory_and_sqlite_checkpointers(self):
        db = Database(":memory:")
        self.addCleanup(db.close)

        for name, checkpointer in (("memory", InMemorySaver()), ("sqlite", db.checkpointer)):
            thread_id = f"aria-fail-{name}"
            # Failure on the very first turn leaves no orphaned human message
            self.model.invoke.side_effect = RuntimeError("provider unavailable")
            with self.assertRaises(RuntimeError):
                run_chat_turn(
                    character=self.character,
                    thread_id=thread_id,
                    message="Unanswered opening",
                    checkpointer=checkpointer,
                )
            empty_state = get_graph_state(thread_id, checkpointer)
            self.assertEqual(empty_state.values.get("messages", []), [])

            # Turn 1 succeeds
            self.model.invoke.side_effect = lambda *args, **kwargs: AIMessage(content="First reply.")
            result = run_chat_turn(
                character=self.character,
                thread_id=thread_id,
                message="First message",
                checkpointer=checkpointer,
            )
            if name == "sqlite":
                touch_thread_document(db, self.character, thread_id, result=result)

            # Turn 2 fails and must roll back to Turn 1's exact state
            self.model.invoke.side_effect = RuntimeError("403 forbidden")
            with self.assertRaises(RuntimeError):
                run_chat_turn(
                    character=self.character,
                    thread_id=thread_id,
                    message="Failed follow-up",
                    checkpointer=checkpointer,
                )

            rolled_back = get_graph_state(thread_id, checkpointer)
            self.assertEqual(rolled_back.values["turn_count"], 1)
            self.assertEqual(
                [(m.type, m.content) for m in rolled_back.values["messages"]],
                [("human", "First message"), ("ai", "First reply.")],
            )

            # Turn 3 succeeds cleanly without receiving the failed follow-up
            self.model.invoke.side_effect = lambda *args, **kwargs: AIMessage(content="Second reply.")
            recovered = run_chat_turn(
                character=self.character,
                thread_id=thread_id,
                message="Recovered message",
                checkpointer=checkpointer,
            )
            self.assertEqual(recovered["turn_count"], 2)
            self.assertEqual(
                [(m.type, m.content) for m in recovered["messages"]],
                [
                    ("human", "First message"),
                    ("ai", "First reply."),
                    ("human", "Recovered message"),
                    ("ai", "Second reply."),
                ],
            )

    def test_concurrent_turns_on_same_thread_serialize_so_rollback_preserves_succeeded_turn(self):
        db = Database(":memory:")
        self.addCleanup(db.close)
        thread_id = "aria-concurrent"

        req_a_started = threading.Event()
        release_a = threading.Event()
        req_b_entered_llm = threading.Event()
        errors: list[Exception] = []
        results: list[dict] = []

        def fake_invoke(messages, **_kwargs):
            last_text = messages[-1].content
            if last_text == "Request A":
                req_a_started.set()
                release_a.wait(timeout=3)
                raise RuntimeError("Request A failed")
            req_b_entered_llm.set()
            return AIMessage(content="Reply to B.")

        self.model.invoke.side_effect = fake_invoke

        def worker_a():
            try:
                run_chat_turn(
                    character=self.character,
                    thread_id=thread_id,
                    message="Request A",
                    checkpointer=db.checkpointer,
                )
            except Exception as error:
                errors.append(error)

        def worker_b():
            result = run_chat_turn(
                character=self.character,
                thread_id=thread_id,
                message="Request B",
                checkpointer=db.checkpointer,
            )
            touch_thread_document(db, self.character, thread_id, result=result)
            results.append(dict(result))

        thread_a = threading.Thread(target=worker_a, daemon=True)
        thread_b = threading.Thread(target=worker_b, daemon=True)
        thread_a.start()
        self.assertTrue(req_a_started.wait(timeout=2))

        thread_b.start()
        # Request B must wait on the per-thread lock while Request A is active
        self.assertFalse(req_b_entered_llm.wait(timeout=0.05))

        release_a.set()
        thread_a.join(timeout=3)
        thread_b.join(timeout=3)

        self.assertEqual(len(errors), 1)
        self.assertEqual(len(results), 1)
        state = get_graph_state(thread_id, db.checkpointer)
        self.assertEqual(state.values["turn_count"], 1)
        self.assertEqual(
            [(m.type, m.content) for m in state.values["messages"]],
            [("human", "Request B"), ("ai", "Reply to B.")],
        )
        self.assertNotIn(thread_id, locks._thread_locks)

    def test_streaming_lock_handles_next_and_close_across_different_worker_threads(self):
        db = Database(":memory:")
        self.addCleanup(db.close)
        thread_id = "aria-stream-workers"

        def streaming_invoke(_messages, *, on_delta=None, **_kwargs):
            if on_delta is not None:
                on_delta("Part 1")
                on_delta("Part 2")
            return AIMessage(content="Part 1Part 2")

        self.model.invoke.side_effect = streaming_invoke
        events = chat_turn_events(
            character=self.character,
            thread_id=thread_id,
            message="Start stream",
            checkpointer=db.checkpointer,
            stream=True,
        )

        with ThreadPoolExecutor(max_workers=1) as worker_a, ThreadPoolExecutor(max_workers=1) as worker_b:
            first_chunk = worker_a.submit(next, events).result(timeout=3)
            self.assertEqual(first_chunk, "Part 1")

            # Even the same worker thread that acquired the lock must be blocked from re-entering
            def try_reacquire_on_same_worker() -> bool:
                thread_lock, _ = locks._thread_locks[thread_id]
                acquired = thread_lock.acquire(blocking=False)
                if acquired:
                    thread_lock.release()
                return acquired

            self.assertFalse(worker_a.submit(try_reacquire_on_same_worker).result(timeout=3))

            # Closing the generator from a different worker thread must release cleanly and roll back
            worker_b.submit(events.close).result(timeout=3)

        self.assertNotIn(thread_id, locks._thread_locks)
        self.assertEqual(get_graph_state(thread_id, db.checkpointer).values.get("messages", []), [])

        # Subsequent turns on the same thread proceed cleanly without deadlocking
        recovered = run_chat_turn(
            character=self.character,
            thread_id=thread_id,
            message="Next message",
            checkpointer=db.checkpointer,
        )
        self.assertEqual(recovered["turn_count"], 1)
        self.assertEqual(
            [(m.type, m.content) for m in recovered["messages"]],
            [("human", "Next message"), ("ai", "Part 1Part 2")],
        )
