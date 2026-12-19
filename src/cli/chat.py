"""
AI Roleplay Chatbot — Terminal REPL

A local AI-powered roleplay chatbot using Ollama + LangGraph.
Run: uv run python main.py
"""

import argparse
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
from pathlib import Path

import httpx
from langgraph.checkpoint.base import BaseCheckpointSaver

from src.application.chat import get_graph_state, get_thread_character, run_chat_turn
from src.application.runtime import (
    connect_database,
    setup_background_executor,
    shutdown_background_executor,
)
from src.config import config, ensure_settings_file
from src.models.character import Character, CharacterInput
from src.services.characters import CharacterPurgeError, create_character, delete_character, get_character, list_characters
from src.services.database import Database
from src.services.threads import (
    delete_thread as delete_thread_records,
)
from src.services.threads import (
    find_recent_threads,
    get_latest_thread,
    make_thread_id,
    touch_thread_document,
)
from src.utils.enums import Provider
from src.utils.helpers import message_content_to_text
from src.utils.locks import character_activity

# ── ANSI Colors ──────────────────────────────────────────────────────────────

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
MAGENTA = "\033[35m"
RED = "\033[31m"


def parse_args() -> argparse.Namespace:
    """Parse CLI flags for startup workflow overrides."""
    parser = argparse.ArgumentParser(
        description="AI-powered roleplay chatbot using Ollama, Gemini, or an OpenAI-compatible API.",
    )
    parser.add_argument(
        "-p",
        "--provider",
        choices=list(Provider),
        help="Override LLM_PROVIDER from environment.",
    )
    parser.add_argument(
        "--embed-provider",
        choices=list(Provider),
        help="Override EMBED_PROVIDER from environment.",
    )
    parser.add_argument(
        "-c",
        "--config",
        action="store_true",
        help="Print the effective config and exit.",
    )
    parser.add_argument(
        "-l",
        "--list",
        action="store_true",
        help="List available characters and exit.",
    )

    session_group = parser.add_mutually_exclusive_group()
    session_group.add_argument(
        "-n",
        "--new",
        metavar="SLUG",
        help="Select a character and start a new thread.",
    )
    session_group.add_argument(
        "-r",
        "--resume",
        metavar="SLUG",
        help="Resume the latest thread for a character, or start a new one.",
    )
    session_group.add_argument(
        "-t",
        "--thread",
        metavar="ID",
        help="Resume a specific thread id.",
    )
    session_group.add_argument(
        "--add-character",
        metavar="PROFILE.json",
        help="Create a character from a JSON profile. Use - to read from stdin.",
    )
    session_group.add_argument(
        "--delete-character",
        metavar="SLUG",
        help="Permanently delete a character, its conversations, and related data.",
    )
    return parser.parse_args()


def apply_cli_overrides(args: argparse.Namespace):
    """Apply CLI overrides after .env/env loading."""
    if args.provider:
        config.llm_provider = args.provider
    if getattr(args, "embed_provider", None):
        config.embed_provider = args.embed_provider


def _display_value(name: str, value) -> str:
    """Render config values while avoiding printing secrets in full."""
    if "key" in name.lower() or "password" in name.lower():
        return "<set>" if value else ""
    return str(value)


def print_effective_config():
    """Print the current effective config, including derived models."""
    print(f"{BOLD}Effective config:{RESET}")
    for field in fields(config):
        value = getattr(config, field.name)
        print(f"{field.name}: {_display_value(field.name, value)}")
    print(f"active_model: {config.active_model}")
    print(f"utility_model: {config.utility_model}")
    print(f"active_embed_model: {config.active_embed_model}")


def print_character_list():
    """Print available characters from the active character store."""
    rows = list_characters()

    if not rows:
        print(f"{YELLOW}No characters found.{RESET}")
        return

    slug_width = max(len("slug"), *(len(character.slug) for character in rows))
    name_width = max(len("name"), *(len(character.name) for character in rows))

    print(f"{BOLD}Available characters:{RESET}")
    print(f"{DIM}{'slug'.ljust(slug_width)}  {'name'.ljust(name_width)}  background{RESET}")
    print(f"{DIM}{'-' * slug_width}  {'-' * name_width}  {'-' * 48}{RESET}")

    for character in rows:
        preview = character.background.replace("\n", " ")
        if len(preview) > 48:
            preview = f"{preview[:45]}..."
        print(f"{character.slug.ljust(slug_width)}  {character.name.ljust(name_width)}  {preview}")


class Spinner:
    """Animated spinner for terminal — shows while AI is thinking."""

    FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def __init__(self, message: str = "thinking"):
        self.message = message
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _animate(self):
        i = 0
        while not self._stop_event.is_set():
            frame = self.FRAMES[i % len(self.FRAMES)]
            print(f"\r{DIM}{frame} {self.message}...{RESET}", end="", flush=True)
            i += 1
            self._stop_event.wait(0.1)
        # Clear the spinner line
        print(f"\r{' ' * (len(self.message) + 10)}\r", end="", flush=True)

    def start(self):
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._animate, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *args):
        self.stop()


def select_character() -> Character:
    """Interactive character selection."""
    characters = list_characters()
    if not characters:
        raise SystemExit("No characters found. Use --add-character to create one.")

    print(f"{YELLOW}{BOLD}Available Characters:{RESET}")
    for i, char in enumerate(characters, 1):
        preview = char.background.replace("\n", " ")
        if len(preview) > 60:
            preview = f"{preview[:57]}..."
        print(f"  {CYAN}{i}.{RESET} {BOLD}{char.name}{RESET} — {DIM}{preview}{RESET}")

    print()
    while True:
        choice = input(f"{YELLOW}Select character (1-{len(characters)}) or name: {RESET}").strip()

        if any(character.slug == choice.lower() for character in characters):
            char = get_character(choice)
            if char is not None:
                return char

        # Try as number
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(characters):
                char = get_character(characters[idx].slug)
                if char:
                    return char
        except ValueError:
            pass

        # Try as name
        char = get_character(choice)
        if char:
            return char

        print(f"{RED}Unknown character. Try again.{RESET}")


def print_character_greeting(character: Character):
    """Display the character's greeting message."""
    print(f"\n{DIM}{'─' * 56}{RESET}")
    print(f"{GREEN}{BOLD}{character.name}:{RESET} {character.greeting}")
    print(f"{DIM}{'─' * 56}{RESET}")
    print(f"{DIM}Commands: 'quit' to exit · 'switch' to change character · 'clear' to start new thread{RESET}\n")


def select_thread(character: Character, db: Database) -> str | None:
    """
    Let user choose to resume an existing thread, start a new one, or delete one.

    Returns thread_id string, or None for a new thread.
    """
    while True:
        # Find distinct thread_ids that match this character
        threads = find_recent_threads(character, db, limit=10)

        if not threads:
            return None  # No existing threads, start new

        print(f"\n{YELLOW}{BOLD}Existing conversations:{RESET}")
        print(f"  {CYAN}0.{RESET} {BOLD}New conversation{RESET}")
        for i, t in enumerate(threads, 1):
            steps = t.get("step", "?")
            print(f"  {CYAN}{i}.{RESET} {t['_id']} {DIM}({steps} steps){RESET}")

        print()
        choice = input(f"{YELLOW}Select (0 for new, 1-{len(threads)} to resume, d<number> to delete, e.g. d1): {RESET}").strip()

        if not choice:
            continue

        # Check if delete command (e.g. d1 or d 1 or del1)
        is_delete = False
        idx_str = choice
        if choice.lower().startswith("d"):
            is_delete = True
            idx_str = choice[3:].strip() if choice.lower().startswith("del") else choice[1:].strip()

        try:
            idx = int(idx_str)
            if is_delete:
                if 1 <= idx <= len(threads):
                    target_thread = threads[idx - 1]["_id"]
                    result = delete_thread_records(target_thread, db)
                    print(f"Deleted session {target_thread}: {result['records_deleted']} records")
                    # Loop will re-query and re-display updated list
                    continue
                else:
                    print(f"{RED}Invalid thread number to delete.{RESET}")
            else:
                if idx == 0:
                    return None
                if 1 <= idx <= len(threads):
                    return threads[idx - 1]["_id"]
        except ValueError:
            pass

        print(f"{RED}Invalid input. Use 0, a number, or d<number> to delete.{RESET}")


def run_chat(
    character: Character,
    checkpointer: BaseCheckpointSaver,
    thread_id: str,
    bg_executor: ThreadPoolExecutor | None = None,
    db: Database | None = None,
):
    """
    Main chat loop for a single character session.

    Uses LangGraph with SQLite checkpointer for persistent conversations.
    """
    # Check if resuming — load existing state
    existing_state = get_graph_state(thread_id, checkpointer)
    is_resume = existing_state.values.get("messages", []) != []

    if is_resume:
        messages = existing_state.values["messages"]
        print(f"\n{DIM}{'─' * 56}{RESET}")
        print(f"{GREEN}↻ Resuming thread: {thread_id} ({len(messages)} messages){RESET}")
        # Show last few messages for context
        recent = messages[-4:]  # last 2 exchanges
        for msg in recent:
            role = msg.type
            content = message_content_to_text(msg.content)
            if role == "human":
                print(f"  {CYAN}You:{RESET} {content[:80]}{'...' if len(content) > 80 else ''}")
            else:
                print(f"  {GREEN}{character.name}:{RESET} {content[:80]}{'...' if len(content) > 80 else ''}")
        print(f"{DIM}{'─' * 56}{RESET}\n")
    else:
        print_character_greeting(character)

    print(f"{DIM}Thread: {thread_id}{RESET}\n")

    while True:
        # Get user input
        try:
            user_input = input(f"{CYAN}{BOLD}You:{RESET} ").strip()
        except KeyboardInterrupt, EOFError:
            print(f"\n{DIM}Goodbye!{RESET}")
            return "quit"

        if not user_input:
            continue

        # Handle commands
        if user_input.lower() == "quit":
            print(f"\n{DIM}Farewell, traveler.{RESET}")
            return "quit"
        elif user_input.lower() == "switch":
            return "switch"
        elif user_input.lower() == "clear":
            # Start a new thread (old one remains in SQLite)
            thread_id = make_thread_id(character)
            print(f"{DIM}New conversation started.{RESET}")
            print(f"{DIM}Thread: {thread_id}{RESET}\n")
            print_character_greeting(character)
            continue

        try:
            with character_activity(), Spinner(f"{character.name} is thinking"):
                if get_character(character.slug, by_slug=True) is None:
                    print(f"{RED}Character has been deleted: {character.slug}{RESET}")
                    return "switch"
                result = run_chat_turn(
                    character=character,
                    thread_id=thread_id,
                    message=user_input,
                    checkpointer=checkpointer,
                    bg_executor=bg_executor,
                )
                if db is not None:
                    touch_thread_document(db, character, thread_id, result=result)

            # Extract AI response from result
            ai_message = result["messages"][-1]
            print(f"{GREEN}{BOLD}{character.name}:{RESET} {message_content_to_text(ai_message.content)}")

        except Exception as e:
            print(f"\n{RED}Error: {e}{RESET}")
            print(f"{DIM}Make sure Ollama is running: ollama serve{RESET}")

        print()


def validate_llm_provider():
    """Validate configured LLM and embedding provider dependencies."""
    provider = config.llm_provider.strip().lower()
    embed_provider = config.embed_provider.strip().lower()
    if provider == Provider.GEMINI:
        print(f"{DIM}Using Gemini provider with model {config.gemini_model}...{RESET}")
        api_key = config.gemini_api_key or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            print(f"{RED}✗ Gemini API key is missing. Set GEMINI_API_KEY in .env or GOOGLE_API_KEY in environment.{RESET}")
            sys.exit(1)
        print(f"{GREEN}✓ Gemini configuration checked (API key present).{RESET}")
    elif provider == Provider.OPENAI:
        if not config.openai_base_url.strip() or not config.openai_model.strip():
            print(f"{RED}✗ Set OPENAI_BASE_URL and OPENAI_MODEL to use an OpenAI-compatible provider.{RESET}")
            sys.exit(1)
        print(f"{DIM}Using OpenAI-compatible provider with model {config.openai_model}...{RESET}")

    if embed_provider == Provider.GEMINI:
        api_key = config.gemini_api_key or os.getenv("GOOGLE_API_KEY")
        if not api_key or not config.gemini_embed_model.strip():
            print(
                f"{YELLOW}⚠ Gemini embedding configuration is incomplete. "
                f"Set GEMINI_API_KEY (or GOOGLE_API_KEY) and GEMINI_EMBED_MODEL to enable conversation archive.{RESET}"
            )
        else:
            print(f"{DIM}Using Gemini embeddings with model {config.gemini_embed_model}...{RESET}")
    elif embed_provider == Provider.OPENAI:
        embed_base_url = (config.openai_embed_base_url or config.openai_base_url).strip()
        if not embed_base_url or not config.openai_embed_model.strip():
            print(
                f"{YELLOW}⚠ OpenAI-compatible embedding configuration is incomplete. "
                f"Set OPENAI_EMBED_MODEL and OPENAI_EMBED_BASE_URL (or OPENAI_BASE_URL) to enable conversation archive.{RESET}"
            )
        else:
            print(f"{DIM}Using OpenAI-compatible embeddings with model {config.openai_embed_model}...{RESET}")
    elif embed_provider != Provider.OLLAMA:
        print(f"{YELLOW}⚠ Unsupported EMBED_PROVIDER '{config.embed_provider}'. Conversation archive will be disabled.{RESET}")

    if provider != Provider.OLLAMA and embed_provider != Provider.OLLAMA:
        return

    # Check if Ollama is reachable
    print(f"{DIM}Connecting to Ollama at {config.ollama_base_url}...{RESET}")
    ollama_ok = False
    try:
        resp = httpx.get(f"{config.ollama_base_url}/api/tags", timeout=5)
        models = [m["name"] for m in resp.json().get("models", [])]
        if models:
            print(f"{GREEN}✓ Ollama connected. Available models: {', '.join(models)}{RESET}")
            ollama_ok = True
        else:
            print(f"{YELLOW}⚠ Ollama connected but no models found. Run: ollama pull {config.ollama_model}{RESET}")
            if provider == Provider.OLLAMA:
                sys.exit(1)

        if ollama_ok and provider == Provider.OLLAMA and not any(config.ollama_model in m for m in models):
            print(f"{YELLOW}⚠ Model '{config.ollama_model}' not found. Run: ollama pull {config.ollama_model}{RESET}")
            sys.exit(1)

        # Also check embedding model when using Ollama embeddings
        if ollama_ok and embed_provider == Provider.OLLAMA and not any(config.ollama_embed_model in m for m in models):
            print(
                f"{YELLOW}⚠ Embedding model '{config.ollama_embed_model}' not found. "
                f"Run: ollama pull {config.ollama_embed_model}{RESET}"
            )
            print(f"  {DIM}Conversation archive will be disabled until the model is available.{RESET}")
    except (httpx.ConnectError, httpx.TimeoutException, Exception) as e:
        if provider == Provider.OLLAMA:
            print(f"{RED}✗ Cannot connect to Ollama ({e}). Make sure it's running:{RESET}")
            print(f"  {DIM}ollama serve{RESET}")
            sys.exit(1)
        else:
            print(f"{YELLOW}⚠ Ollama not reachable ({e}). Local conversation archive and embedding features disabled.{RESET}")


def run_single_cli_session(
    args: argparse.Namespace,
    db: Database,
    checkpointer: BaseCheckpointSaver,
    bg_executor: ThreadPoolExecutor,
):
    """Run a non-interactive startup selection from --new/--resume/--thread."""
    if args.thread:
        character = get_thread_character(args.thread, checkpointer, db)
        if character is None:
            print(f"{RED}Cannot resolve character for thread: {args.thread}{RESET}")
            sys.exit(1)
        thread_id = args.thread
    else:
        slug = args.new or args.resume
        character = get_character(slug)
        if character is None:
            print(f"{RED}Unknown character: {slug}{RESET}")
            sys.exit(1)

        thread_id = make_thread_id(character) if args.new else get_latest_thread(character, db) or make_thread_id(character)

    print(f"\n{GREEN}✓ Playing as {BOLD}{character.name}{RESET}")
    run_chat(character, checkpointer, thread_id, bg_executor, db)


def _manage_character(args: argparse.Namespace) -> None:
    character = None
    if args.add_character:
        try:
            data = sys.stdin.read() if args.add_character == "-" else Path(args.add_character).read_text(encoding="utf-8")
            character = CharacterInput.model_validate_json(data).to_character()
        except (OSError, ValueError) as error:
            raise SystemExit(str(error)) from error

    db, _ = connect_database()
    try:
        if character is not None:
            created = create_character(character)
            print(f"Created character: {created.slug}")
        elif delete_character(args.delete_character):
            print(f"Deleted character: {args.delete_character}")
        else:
            raise SystemExit(f"Character not found: {args.delete_character}")
    except CharacterPurgeError as error:
        raise SystemExit(str(error)) from error
    finally:
        db.close()


def main():
    """Main entry point."""
    args = parse_args()
    ensure_settings_file(config)
    apply_cli_overrides(args)

    if args.config:
        print_effective_config()
        return

    if args.add_character or args.delete_character:
        _manage_character(args)
        return

    if not args.list:
        validate_llm_provider()

    db, checkpointer = connect_database()
    bg_executor = None
    try:
        if args.list:
            print_character_list()
            return

        if not db.vec_enabled:
            print(f"{YELLOW}sqlite-vec unavailable. Conversation archive disabled.{RESET}")

        print()

        bg_executor = setup_background_executor(register_atexit=False)

        if args.new or args.resume or args.thread:
            run_single_cli_session(
                args,
                db,
                checkpointer,
                bg_executor,
            )
            return

        # Main loop: select character → chat → repeat
        while True:
            character = select_character()
            print(f"\n{GREEN}✓ Playing as {BOLD}{character.name}{RESET}")

            # Let user resume existing thread or start new
            existing_thread = select_thread(character, db)
            thread_id = existing_thread or make_thread_id(character)

            result = run_chat(character, checkpointer, thread_id, bg_executor, db)

            if result == "quit":
                break
            # result == "switch" → loop back to character selection

        print(f"\n{MAGENTA}{BOLD}Thanks for playing! 🎭{RESET}\n")
    finally:
        shutdown_background_executor(bg_executor)
        db.close()


if __name__ == "__main__":
    main()
