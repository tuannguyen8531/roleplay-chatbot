"""Shared conversation workflows for the CLI and HTTP adapters."""

from concurrent.futures import ThreadPoolExecutor
from typing import cast

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver

from src.graph.builder import build_graph
from src.graph.nodes.diary import diary_node, should_run_diary
from src.models.character import Character
from src.models.state import RoleplayState
from src.services.characters import get_character
from src.utils.helpers import message_content_to_text


def get_graph_state(thread_id: str, checkpointer: BaseCheckpointSaver):
    """Load LangGraph state for a thread."""
    graph = build_graph(checkpointer=checkpointer)
    graph_config = cast(RunnableConfig, {"configurable": {"thread_id": thread_id}})
    return graph.get_state(graph_config)


def get_thread_character(thread_id: str, checkpointer: BaseCheckpointSaver) -> Character | None:
    """Resolve a thread's character from its checkpointed graph state."""
    state = get_graph_state(thread_id, checkpointer)
    character_name = state.values.get("character_name")
    if not character_name:
        return None
    return get_character(character_name)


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
) -> RoleplayState:
    """Run one user message through the graph and return the resulting state."""
    graph = build_graph(checkpointer=checkpointer)
    graph_config = cast(RunnableConfig, {"configurable": {"thread_id": thread_id}})
    graph_input = cast(
        RoleplayState,
        {
            "messages": [HumanMessage(content=message)],
            "character_name": character.name,
            "character_prompt": character.build_system_prompt(),
            "thread_id": thread_id,
        },
    )
    result = cast(
        RoleplayState,
        graph.invoke(
            graph_input,
            config=graph_config,
        ),
    )

    if bg_executor is not None and should_run_diary(result) == "diary":
        state_snapshot = cast(
            RoleplayState,
            {
                "messages": list(result.get("messages", [])),
                "character_name": result.get("character_name", ""),
                "long_term_facts": list(result.get("long_term_facts", [])),
                "turn_count": result.get("turn_count", 0),
            },
        )
        bg_executor.submit(_run_diary_safe, state_snapshot)

    return result


def _run_diary_safe(state_snapshot: RoleplayState):
    """Safely run diary extraction in a background thread."""
    try:
        diary_node(state_snapshot)
    except Exception:
        import logging

        logging.getLogger("diary").exception("Background diary extraction failed")
