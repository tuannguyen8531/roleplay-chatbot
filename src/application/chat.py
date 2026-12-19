"""Shared conversation workflows for the CLI and HTTP adapters."""

from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from typing import cast

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver, CheckpointTuple
from langgraph.checkpoint.sqlite import SqliteSaver

from src.graph.builder import build_graph
from src.graph.nodes.diary import diary_node, should_run_diary
from src.models.character import Character
from src.models.state import RoleplayState
from src.services.characters import get_character
from src.services.database import Database
from src.services.threads import get_thread_document
from src.utils.helpers import message_content_to_text
from src.utils.locks import character_activity, thread_turn_lock


def get_graph_state(thread_id: str, checkpointer: BaseCheckpointSaver):
    """Load LangGraph state for a thread."""
    graph = build_graph(checkpointer=checkpointer)
    graph_config = cast(RunnableConfig, {"configurable": {"thread_id": thread_id}})
    return graph.get_state(graph_config)


def get_thread_character(thread_id: str, checkpointer: BaseCheckpointSaver, db: Database | None = None) -> Character | None:
    """Resolve the active character for a stored thread."""
    if db is not None:
        doc = get_thread_document(db, thread_id)
        if doc and doc.get("character_slug"):
            return get_character(doc["character_slug"], by_slug=True)
    state = get_graph_state(thread_id, checkpointer)
    slug = state.values.get("character_slug")
    if slug:
        return get_character(slug, by_slug=True)
    name = state.values.get("character_name")
    return get_character(name) if name else None


def message_to_dict(message) -> dict:
    """Serialize a LangChain message for API responses."""
    role = "assistant" if message.type == "ai" else message.type
    return {
        "role": role,
        "content": message_content_to_text(message.content),
    }


def run_chat_turn(
    *,
    character: Character,
    thread_id: str,
    message: str,
    checkpointer: BaseCheckpointSaver,
    bg_executor: ThreadPoolExecutor | None = None,
    acquire_lock: bool = True,
) -> RoleplayState:
    """Run one user message through the graph and return the resulting state."""
    with closing(
        chat_turn_events(
            character=character,
            thread_id=thread_id,
            message=message,
            checkpointer=checkpointer,
            bg_executor=bg_executor,
            acquire_lock=acquire_lock,
        )
    ) as events:
        return cast(RoleplayState, next(events))


def _rollback_thread_checkpoint(
    checkpointer: BaseCheckpointSaver,
    thread_id: str,
    previous: CheckpointTuple | None,
) -> None:
    """Restore thread checkpoint state after a failed or aborted turn."""
    if previous is None:
        checkpointer.delete_thread(thread_id)
        return

    previous_id = previous.checkpoint["id"]
    if isinstance(checkpointer, SqliteSaver):
        with checkpointer.cursor() as cur:
            cur.execute(
                "DELETE FROM checkpoints WHERE thread_id = ? AND checkpoint_id > ?",
                (thread_id, previous_id),
            )
            cur.execute(
                "DELETE FROM writes WHERE thread_id = ? AND checkpoint_id > ?",
                (thread_id, previous_id),
            )
        return

    checkpointer.delete_thread(thread_id)
    restore_config = previous.parent_config or cast(
        RunnableConfig, {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}
    )
    checkpointer.put(
        restore_config,
        previous.checkpoint,
        previous.metadata,
        previous.checkpoint["channel_versions"],
    )


def chat_turn_events(
    *,
    character: Character,
    thread_id: str,
    message: str,
    checkpointer: BaseCheckpointSaver,
    bg_executor: ThreadPoolExecutor | None = None,
    stream: bool = False,
    acquire_lock: bool = True,
) -> Generator[str | RoleplayState]:
    """Yield streamed text, followed by the final persisted graph state."""
    graph = build_graph(checkpointer=checkpointer)
    thread_config = cast(RunnableConfig, {"configurable": {"thread_id": thread_id}})
    graph_config = RunnableConfig(
        configurable={"thread_id": thread_id, "stream_reply": stream}, metadata={"character_slug": character.slug}
    )
    graph_input = cast(
        RoleplayState,
        {
            "messages": [HumanMessage(content=message)],
            "character_name": character.name,
            "character_slug": character.slug,
            "generated_slug": character.generated_slug,
            "character_prompt": character.build_system_prompt(),
            "character_greeting": character.greeting,
            "thread_id": thread_id,
        },
    )
    lock_context = thread_turn_lock(thread_id) if acquire_lock else nullcontext()
    with lock_context:
        previous_checkpoint = checkpointer.get_tuple(thread_config)
        completed = False
        try:
            if stream:
                result = graph_input
                for mode, value in graph.stream(
                    graph_input, config=graph_config, stream_mode=["custom", "values"], durability="sync"
                ):
                    if mode == "custom":
                        yield cast(str, value)
                    else:
                        result = cast(RoleplayState, value)
            else:
                result = cast(RoleplayState, graph.invoke(graph_input, config=graph_config))
            completed = True
        finally:
            if not completed:
                _rollback_thread_checkpoint(checkpointer, thread_id, previous_checkpoint)

        if bg_executor is not None and should_run_diary(result) == "diary":
            state_snapshot = cast(
                RoleplayState,
                {
                    "messages": list(result.get("messages", [])),
                    "character_name": result.get("character_name", ""),
                    "character_slug": result.get("character_slug", ""),
                    "generated_slug": result.get("generated_slug", False),
                    "thread_id": thread_id,
                    "long_term_facts": list(result.get("long_term_facts", [])),
                    "turn_count": result.get("turn_count", 0),
                },
            )
            bg_executor.submit(_run_diary_safe, state_snapshot)

        yield result


def _run_diary_safe(state_snapshot: RoleplayState):
    """Safely run diary extraction in a background thread."""
    try:
        with character_activity():
            if get_character(state_snapshot.get("character_slug", ""), by_slug=True) is not None:
                diary_node(state_snapshot)
    except Exception:
        import logging

        logging.getLogger("diary").exception("Background diary extraction failed")
