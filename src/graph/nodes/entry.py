"""
Entry Node — Prepares context before calling the LLM.

Responsibilities:
1. Load long-term facts from SQLite
2. Search conversation archive (SQLite + sqlite-vec) for relevant past context
3. Summarize old messages when conversation exceeds threshold
4. Trim message history to stay within context window
"""

import logging
import re
import threading

from langchain_core.messages import HumanMessage, RemoveMessage

from src.config import config
from src.models.state import RoleplayState
from src.prompts import load_prompt
from src.services.archive import (
    get_embedding,
    get_embeddings,
    has_archive_entries,
    index_batch,
    search_archive,
)
from src.services.characters import get_character
from src.services.database import Database
from src.services.facts import load_facts
from src.services.llm import get_llm
from src.services.logger import log_ai_call, log_error
from src.utils.helpers import message_content_to_text
from src.utils.locks import character_activity

# Module-level database & executor — set at startup
_db: Database | None = None
_bg_executor = None
_archive_logger = logging.getLogger("archive")


def set_database(db: Database | None) -> None:
    """Set the shared database for facts and conversation archive. Called once at startup."""
    global _db
    _db = db


def set_bg_executor(executor):
    """Set the background thread executor. Called once at startup."""
    global _bg_executor
    _bg_executor = executor


def _safe_index_batch(db: Database, messages, character_name, thread_id, character_slug):
    """Safely index a batch of conversation messages in a background task."""
    try:
        index_batch(db, messages, character_name, thread_id, character_slug=character_slug)
    except Exception as error:
        log_error(
            "Background archive indexing failed",
            error,
            character_slug=character_slug,
            character=character_name,
            thread_id=thread_id,
        )
        _archive_logger.exception("Unexpected background archive indexing failure")


def _index_background(db: Database, messages, character_name, thread_id, character_slug):
    with character_activity():
        if get_character(character_slug, by_slug=True) is not None:
            _safe_index_batch(db, messages, character_name, thread_id, character_slug)


# ── Embedding-based RAG Intent Classifier ────────────────────────────────────

_recall_examples = [
    "What did we talk about before?",
    "Do you remember when I entered the cave?",
    "Who was that blacksmith?",
    "What happened last time?",
    "Tell me about Moonblade again",
    "Did we discuss Vex earlier?",
    "Remind me what I said about the forest",
    "What was their name?",
    "Earlier you mentioned something...",
    "Before, when we were at the tavern...",
    "Refresh my memory about the quest",
    "What did I decide back then?",
    "Can you recall our previous conversation?",
    "What was that thing you told me?",
]

_recall_lock = threading.Lock()
_recall_cache: tuple[str, list[list[float]]] | None = None


def _cached_recall_dim() -> int | None:
    cached = _recall_cache
    if cached is not None and cached[0] == config.embed_model_key and cached[1]:
        return len(cached[1][0])
    return None


def _load_recall_embeddings() -> list[list[float]]:
    """Compute embeddings for recall examples once per active embedding model."""
    global _recall_cache
    model_key = config.embed_model_key
    cached = _recall_cache
    if cached is not None and cached[0] == model_key:
        return cached[1]
    try:
        vectors = get_embeddings(_recall_examples)
    except Exception:
        return []  # transient failure: skip classifier this turn without poisoning cache
    with _recall_lock:
        cached = _recall_cache
        if cached is not None and cached[0] == model_key:
            return cached[1]
        _recall_cache = (model_key, vectors)
    return vectors


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two vectors."""
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(x * x for x in b) ** 0.5
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def _classify_rag_by_embedding(query: str) -> tuple[bool, list[float] | None]:
    """Decide if message needs RAG using embedding similarity and return the computed vector."""
    recall_embeddings = _load_recall_embeddings()
    if not recall_embeddings:
        return False, None
    try:
        query_emb = get_embedding(query)
    except Exception:
        return False, None
    max_sim = max(_cosine_similarity(query_emb, ex) for ex in recall_embeddings)
    return max_sim > 0.72, query_emb


_RECALL_KEYWORDS = re.compile(
    r"\b(remember|recall|before|earlier|last time|previous|again|back then|"
    r"did we|did you|did i|what did|who was|what was|tell me about|remind me)\b",
    re.IGNORECASE,
)


def _needs_rag_by_keyword(query: str) -> bool:
    """Fast keyword gate to trigger RAG without embedding cost."""
    return bool(_RECALL_KEYWORDS.search(query))


def _get_summary_llm():
    """Get the utility model for summarization."""
    return get_llm(model_name=config.utility_model)


def _summarize_messages(
    messages: list, existing_summary: str, character_name: str, *, character_slug: str = "", thread_id: str = ""
) -> str:
    """
    Summarize old messages into a concise paragraph.

    If there's an existing summary, incorporates it into the new summary.
    Includes character name for context-aware summarization.
    """
    llm = _get_summary_llm()

    # Format messages for summarization
    conversation_text = ""
    for msg in messages:
        role = "User" if msg.type == "human" else character_name
        conversation_text += f"{role}: {message_content_to_text(msg.content)}\n"

    template = "merge" if existing_summary else "summarize"
    prompt = load_prompt(template).format(
        character_name=character_name,
        existing_summary=existing_summary,
        conversation=conversation_text,
    )

    response = llm.invoke(
        [HumanMessage(content=prompt)], call_type="summarize", character_slug=character_slug, thread_id=thread_id
    )
    return message_content_to_text(response.content).strip()


def _get_trim_cutoff(messages: list, keep_count: int) -> int:
    """
    Choose a trim boundary that removes only complete human->AI exchanges.

    Entry runs after the latest human message is appended but before the AI
    response exists, so a naive "keep last N" can leave history starting with
    an orphan AI response.
    """
    min_cutoff = max(0, len(messages) - keep_count)
    cutoff = min_cutoff

    while cutoff > 0:
        prev_type = getattr(messages[cutoff - 1], "type", None)
        next_type = getattr(messages[cutoff], "type", None) if cutoff < len(messages) else None
        if prev_type == "ai" and next_type == "human":
            return cutoff
        cutoff -= 1

    return 0


def entry_node(state: RoleplayState) -> dict:
    """
    Prepare context before calling the LLM.

    1. Loads long-term facts from SQLite
    2. Searches conversation archive for relevant past context
    3. If messages exceed threshold: summarize old ones, then trim
    4. Increments turn counter
    """
    updates: dict = {}
    messages = state["messages"]
    max_messages = config.max_history_messages
    current_summary = state.get("conversation_summary", "")
    turn_count = state.get("turn_count", 0)
    thread_id = state.get("thread_id", "")
    character_slug = state.get("character_slug", "")

    # 1. Load long-term facts
    if _db is not None:
        facts = load_facts(
            _db,
            character_name=state["character_name"],
            character_slug=state.get("character_slug", "") if state.get("generated_slug") else "",
        )
        updates["long_term_facts"] = facts

    # 2. Search conversation archive for relevant past exchanges
    retrieved_context = ""
    if (
        _db is not None
        and _db.vec_enabled
        and messages
        and has_archive_entries(
            _db,
            state["character_name"],
            thread_id=thread_id,
            expected_dim=_cached_recall_dim(),
        )
    ):
        # Use the latest user message as query
        latest_user_msg = None
        for msg in reversed(messages):
            if msg.type == "human":
                latest_user_msg = message_content_to_text(msg.content)
                break

        # Hybrid intent detection: keyword gate first, fallback to embedding
        needs_rag = False
        query_embedding: list[float] | None = None
        if latest_user_msg:
            needs_rag = _needs_rag_by_keyword(latest_user_msg)
            if not needs_rag:
                needs_rag, query_embedding = _classify_rag_by_embedding(latest_user_msg)

        if needs_rag and latest_user_msg is not None:
            results = search_archive(
                _db,
                query=latest_user_msg,
                character_name=state["character_name"],
                thread_id=thread_id,
                top_k=3,
                score_threshold=config.rag_score_threshold,
                query_embedding=query_embedding,
                check_empty=False,
            )
            if results:
                context_parts = []
                for r in results:
                    context_parts.append(f"User: {r['user_message']}\n{state['character_name']}: {r['ai_response']}")
                retrieved_context = "\n---\n".join(context_parts)

                log_ai_call(
                    "rag_search",
                    query=latest_user_msg,
                    thread_id=thread_id,
                    character_slug=character_slug,
                    results_count=len(results),
                    top_score=results[0]["score"],
                )

    updates["retrieved_context"] = retrieved_context

    # 3. Summarize + trim if over threshold
    if len(messages) > max_messages:
        # Keep half the threshold — creates buffer before next trigger
        keep_count = max(1, max_messages // 2)

        # Messages to summarize (the old ones we're about to remove)
        trim_cutoff = _get_trim_cutoff(messages, keep_count)
        messages_to_remove = messages[:trim_cutoff]

        # Index batch into SQLite archive before removing (one vector for all exchanges)
        if _db is not None and _db.vec_enabled and messages_to_remove:
            if _bg_executor is not None:
                _bg_executor.submit(
                    _index_background,
                    _db,
                    messages_to_remove,
                    state["character_name"],
                    thread_id,
                    character_slug,
                )
            else:
                _safe_index_batch(_db, messages_to_remove, state["character_name"], thread_id, character_slug)

        # Generate summary from old messages
        if messages_to_remove:
            new_summary = _summarize_messages(
                messages_to_remove, current_summary, state["character_name"], character_slug=character_slug, thread_id=thread_id
            )
            updates["conversation_summary"] = new_summary

            # Use RemoveMessage to explicitly delete old messages from state
            # (add_messages reducer ignores simple list replacement — must use RemoveMessage)
            updates["messages"] = [RemoveMessage(id=message_id) for m in messages_to_remove if (message_id := m.id) is not None]

    # 4. Increment turn count
    updates["turn_count"] = turn_count + 1

    return updates
