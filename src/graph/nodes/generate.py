"""
Generate Response Node — Calls the configured LLM to generate the character's response.

This is the core node that:
1. Builds the full prompt (system + summary + facts + conversation history)
2. Calls the configured chat provider
3. Returns the AI response to be appended to messages
"""

from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer

from src.models.state import RoleplayState
from src.services.llm import get_llm


def _build_system_prompt(state: RoleplayState) -> str:
    """Build the full system prompt with character, summary, facts, and RAG context."""
    base_prompt = state["character_prompt"]

    # Append conversation summary if available
    summary = state.get("conversation_summary", "")
    if summary:
        base_prompt += f"\n\n## Previous Conversation Summary\n{summary}"

    # Append long-term facts if available (limit to last 15 facts to avoid context bloat)
    facts = state.get("long_term_facts", [])
    if facts:
        recent_facts = facts[-15:]
        facts_str = "\n".join(f"- {f}" for f in recent_facts)
        base_prompt += f"\n\n## Known Facts About This User\n{facts_str}"

    # Append retrieved past conversation context (from RAG)
    retrieved = state.get("retrieved_context", "")
    if retrieved:
        base_prompt += (
            f"\n\n## Relevant Past Conversations\n"
            f"The following are past exchanges that may be relevant to the current conversation. "
            f"Use them to maintain consistency and recall details accurately.\n\n{retrieved}"
        )

    return base_prompt


def generate_node(state: RoleplayState, config: RunnableConfig) -> dict:
    """
    Generate a response from the character using the configured provider.

    Reads:
    - state["character_prompt"] → base system message
    - state["conversation_summary"] → summary of older messages
    - state["long_term_facts"] → cross-session facts
    - state["messages"] → recent conversation history

    Writes:
    - Appends AI response to messages
    """
    llm = get_llm()

    # Build enriched system prompt (character + summary + facts)
    system_prompt = _build_system_prompt(state)
    system_msg = SystemMessage(content=system_prompt)

    # Combine: [system_prompt, (optional greeting), ...conversation_history]
    greeting = state.get("character_greeting", "")
    history = state["messages"]
    if greeting and not state.get("conversation_summary"):
        history = [AIMessage(content=greeting), *history]
    all_messages = [system_msg, *history]

    on_delta = get_stream_writer() if config.get("configurable", {}).get("stream_reply") else None
    response = llm.invoke(
        all_messages, character_slug=state.get("character_slug", ""), thread_id=state.get("thread_id", ""), on_delta=on_delta
    )
    return {"messages": [response]}
