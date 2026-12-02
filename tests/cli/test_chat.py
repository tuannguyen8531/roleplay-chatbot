"""The terminal adapter uses the same workflow as HTTP requests."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage

from src.cli import chat
from src.services.characters import get_character


class CliTests(unittest.TestCase):
    def test_terminal_turn_calls_shared_workflow_and_updates_metadata(self):
        mongo, checkpointer, executor = Mock(), Mock(), Mock()
        character = get_character("aria")
        assert character is not None
        result = {"messages": [AIMessage(content="Welcome.")], "turn_count": 1}
        with (
            patch("builtins.input", side_effect=["Hello", "quit"]),
            patch("builtins.print"),
            patch.object(chat, "Spinner"),
            patch.object(chat, "get_graph_state", return_value=SimpleNamespace(values={})),
            patch.object(chat, "run_chat_turn", return_value=result) as turn,
            patch.object(chat, "touch_thread_document") as touch,
        ):
            outcome = chat.run_chat(character, checkpointer, "aria-test", executor, mongo_client=mongo)
        self.assertEqual(outcome, "quit")
        self.assertEqual(turn.call_args.kwargs["message"], "Hello")
        self.assertIs(turn.call_args.kwargs["bg_executor"], executor)
        touch.assert_called_once_with(mongo, get_character("aria"), "aria-test", result=result)

    def test_qdrant_failure_does_not_block_cli(self):
        args = SimpleNamespace(config=False, list=False, new="aria", resume=None, thread=None, provider=None)
        with (
            patch.object(chat, "parse_args", return_value=args),
            patch.object(chat, "ensure_settings_file"),
            patch.object(chat, "validate_llm_provider"),
            patch.object(chat, "connect_mongo", return_value=(Mock(), Mock())),
            patch.object(chat, "connect_qdrant", side_effect=ConnectionError("offline")),
            patch.object(chat, "setup_background_executor"),
            patch.object(chat, "run_single_cli_session") as session,
            patch("builtins.print"),
        ):
            chat.main()
        session.assert_called_once()
        self.assertIsNone(session.call_args.kwargs["qdrant_client"])
