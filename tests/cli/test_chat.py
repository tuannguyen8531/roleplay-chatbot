"""The terminal adapter uses the same workflow as HTTP requests."""

import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage

from src.cli import chat
from src.models.character import Character
from src.services.database import Database
from src.services.facts import load_facts, save_facts


class CliTests(unittest.TestCase):
    def test_add_and_delete_commands_only_require_database(self):
        profile = '{"name":"An Hòa","persona":"Merchant","background":"Village","greeting":"Hello"}'
        created = Character("An Hòa", "Merchant", "Village", "Hello", slug="x8te47z")
        db = Mock()
        with (
            patch.object(chat, "ensure_settings_file"),
            patch.object(chat, "connect_database", return_value=(db, Mock())),
            patch.object(chat, "validate_llm_provider") as validate,
            patch.object(chat, "create_character", return_value=created) as create,
            patch.object(chat, "delete_character", return_value=True) as delete,
            patch("sys.stdin", StringIO(profile)),
            patch("builtins.print") as output,
        ):
            with patch("sys.argv", ["cli", "--add-character", "-"]):
                chat.main()
            with patch("sys.argv", ["cli", "--delete-character", "x8te47z"]):
                chat.main()

        self.assertEqual(create.call_args.args[0].name, "An Hòa")
        self.assertEqual(create.call_args.args[0].slug, "")
        delete.assert_called_once_with("x8te47z")
        output.assert_any_call("Created character: x8te47z")
        validate.assert_not_called()
        self.assertEqual(db.close.call_count, 2)

    def test_terminal_turn_calls_shared_workflow_and_updates_metadata(self):
        db, checkpointer, executor = Mock(), Mock(), Mock()
        character = Character("Aria", "A ranger", "A forest", "Hello", slug="aria")
        result = {"messages": [AIMessage(content="Welcome.")], "turn_count": 1}
        with (
            patch("builtins.input", side_effect=["Hello", "quit"]),
            patch("builtins.print"),
            patch.object(chat, "Spinner"),
            patch.object(chat, "get_character", return_value=character),
            patch.object(chat, "get_graph_state", return_value=SimpleNamespace(values={})),
            patch.object(chat, "run_chat_turn", return_value=result) as turn,
            patch.object(chat, "touch_thread_document") as touch,
        ):
            outcome = chat.run_chat(character, checkpointer, "aria-test", executor, db=db)
        self.assertEqual(outcome, "quit")
        self.assertEqual(turn.call_args.kwargs["message"], "Hello")
        self.assertIs(turn.call_args.kwargs["bg_executor"], executor)
        touch.assert_called_once_with(db, character, "aria-test", result=result)

    def test_disabled_vector_extension_does_not_block_cli(self):
        args = SimpleNamespace(
            config=False,
            list=False,
            new="aria",
            resume=None,
            thread=None,
            provider=None,
            add_character=None,
            delete_character=None,
        )
        db = Mock(vec_enabled=False)
        with (
            patch.object(chat, "parse_args", return_value=args),
            patch.object(chat, "ensure_settings_file"),
            patch.object(chat, "validate_llm_provider"),
            patch.object(chat, "connect_database", return_value=(db, Mock())),
            patch.object(chat, "setup_background_executor"),
            patch.object(chat, "run_single_cli_session") as session,
            patch("builtins.print"),
        ):
            chat.main()
        session.assert_called_once()
        db.close.assert_called_once()

    def test_cli_waits_for_background_writes_before_closing_database(self):
        args = SimpleNamespace(
            config=False,
            list=False,
            new="aria",
            resume=None,
            thread=None,
            provider=None,
            add_character=None,
            delete_character=None,
        )
        db = Database(":memory:")
        errors: list[Exception] = []
        observed_facts: list[str] = []

        def slow_write():
            time.sleep(0.05)
            try:
                save_facts(db, ["Remembered fact"], "Aria", character_slug="aria")
                observed_facts.extend(load_facts(db, "Aria", character_slug="aria"))
            except Exception as error:
                errors.append(error)

        def fake_session(_args, _db, _checkpointer, bg_executor: ThreadPoolExecutor):
            bg_executor.submit(slow_write)

        with (
            patch.object(chat, "parse_args", return_value=args),
            patch.object(chat, "ensure_settings_file"),
            patch.object(chat, "validate_llm_provider"),
            patch.object(chat, "connect_database", return_value=(db, db.checkpointer)),
            patch.object(chat, "run_single_cli_session", side_effect=fake_session),
            patch("builtins.print"),
        ):
            chat.main()

        self.assertEqual(errors, [])
        self.assertEqual(observed_facts, ["Remembered fact"])

    def test_validate_skips_ollama_probe_when_llm_and_embed_are_external(self):
        with (
            patch.object(chat.config, "llm_provider", "openai"),
            patch.object(chat.config, "embed_provider", "openai"),
            patch.object(chat.config, "openai_base_url", "https://api.openai.com/v1"),
            patch.object(chat.config, "openai_model", "gpt-4o-mini"),
            patch.object(chat.config, "openai_embed_base_url", ""),
            patch.object(chat.config, "openai_embed_model", "text-embedding-3-small"),
            patch.object(chat.httpx, "get", side_effect=AssertionError("unexpected Ollama probe")),
            patch("builtins.print"),
        ):
            chat.validate_llm_provider()
