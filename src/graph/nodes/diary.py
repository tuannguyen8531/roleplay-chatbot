"""
Diary Node — Extracts facts from conversation for long-term memory.

Runs periodically (every N turns) to analyze recent conversation
and extract important facts about the user for cross-session memory.
"""

from langchain_core.messages import HumanMessage

from src.config import config
from src.models.state import RoleplayState
from src.prompts import load_prompt
from src.services.facts import load_facts, save_facts
from src.services.llm import get_llm
from src.utils.helpers import message_content_to_text

# Module-level mongo_client — set by main.py at startup
_mongo_client = None


def set_mongo_client(client):
    """Set the MongoDB client for facts saving. Called once at startup."""
    global _mongo_client
    _mongo_client = client


def _get_extraction_llm():
    """Get the utility model for fact extraction."""
    return get_llm(model_name=config.utility_model)


def should_run_diary(state: RoleplayState) -> str:
    """
    Conditional edge: decide whether to run diary or skip to END.

    Runs every DIARY_INTERVAL turns.
    """
    turn_count = state.get("turn_count", 0)
    if turn_count > 0 and turn_count % config.diary_interval == 0:
        return "diary"
    return "end"


def diary_node(state: RoleplayState) -> dict:
    """
    Extract facts from recent conversation and save to MongoDB.

    Reads recent messages and uses LLM to identify important facts
    about the user (preferences, decisions, relationships, etc.)
    Passes existing facts to LLM to avoid duplicates.
    """
    if _mongo_client is None:
        return {}

    messages = state["messages"]
    if len(messages) < 4:  # Need at least 2 exchanges
        return {}

    llm = _get_extraction_llm()

    # Reload freshest facts from DB to avoid duplicates from concurrent/background runs
    character_slug = state.get("character_slug", "") if state.get("generated_slug") else ""
    existing_facts = load_facts(
        _mongo_client,
        character_name=state["character_name"],
        character_slug=character_slug,
    )
    existing_facts_text = ""
    if existing_facts:
        existing_facts_text = "\nAlready known facts (DO NOT repeat or rephrase these):\n"
        existing_facts_text += "\n".join(f"- {f}" for f in existing_facts)
        existing_facts_text += "\n"

    # Format recent messages
    recent = messages[-10:]  # Last 5 exchanges
    character_name = state["character_name"]
    conversation_text = ""
    for msg in recent:
        role = "User" if msg.type == "human" else character_name
        conversation_text += f"{role}: {message_content_to_text(msg.content)}\n"

    # Extract facts with improved prompt + few-shot examples
    prompt = load_prompt("diary").format(
        character_name=character_name,
        conversation=conversation_text,
        existing_facts=existing_facts_text,
    )

    response = llm.invoke(
        [HumanMessage(content=prompt)],
        call_type="diary",
        character_slug=state.get("character_slug", ""),
        thread_id=state.get("thread_id", ""),
    )
    content = message_content_to_text(response.content).strip()

    if content.upper() == "NONE" or not content:
        return {}

    # Parse facts — filter out NONE lines, empty lines, and negative/vague facts
    new_facts = []
    negative_phrases = [
        "did not reveal",
        "did not state",
        "did not mention",
        "no information",
        "not reveal",
        "not explicitly",
        "did not express",
        "no clear",
    ]
    for line in content.split("\n"):
        fact = line.strip().lstrip("•-· ").strip()
        if not fact or fact.upper() == "NONE":
            continue
        # Filter out negative/vague facts
        if any(phrase in fact.lower() for phrase in negative_phrases):
            continue
        new_facts.append(fact)

    if not new_facts:
        return {}

    # Save to MongoDB
    save_facts(
        _mongo_client,
        facts=new_facts,
        character_name=character_name,
        character_slug=character_slug,
    )

    return {}
