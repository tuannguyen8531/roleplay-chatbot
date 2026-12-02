"""Exercise the real LangGraph with local checkpoints and a fake model."""

import unittest
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from src.application.chat import get_graph_state, run_chat_turn
from src.config import config
from src.models.character import Character
from src.services.database import Database
from src.services.threads import thread_prefixes, touch_thread_document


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
