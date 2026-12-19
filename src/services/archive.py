"""
Conversation Archive — SQLite + sqlite-vec vector memory for past conversation retrieval.

Each trimmed batch of exchanges is embedded via the configured embedding provider
and stored in the unified SQLite database, queried with native C SIMD cosine
distance (`sqlite-vec`).
"""

import hashlib
import json
import logging
from datetime import UTC, datetime

import sqlite_vec

from src.config import config
from src.services.database import Database
from src.services.embeddings import get_embedder
from src.utils.helpers import message_content_to_text

logger = logging.getLogger("archive")


def get_embedding(text: str) -> list[float]:
    """Get embedding vector from the configured embedding provider."""
    return get_embedder().embed(text)


def get_embeddings(texts: list[str]) -> list[list[float]]:
    """Get embedding vectors for a list of texts in a single batch request."""
    return get_embedder().embed_batch(texts)


def _make_point_id(text: str, character: str, thread_id: str = "", embed_model: str = "") -> str:
    """Generate a deterministic ID scoped to thread + character + embed model + content."""
    content = f"{thread_id}:{character}:{embed_model}:{text}"
    return hashlib.md5(content.encode()).hexdigest()


def has_archive_entries(
    db: Database,
    character_name: str,
    thread_id: str = "",
    *,
    expected_dim: int | None = None,
) -> bool:
    """Return whether any compatible archived exchanges exist for the active embedding model."""
    if not db.vec_enabled:
        return False

    embed_model = config.embed_model_key
    where = "character_name = ? AND embed_model = ? AND length(embedding) > 0 AND length(embedding) % 4 = 0"
    params: list[object] = [character_name.lower(), embed_model]
    if expected_dim is not None and expected_dim > 0:
        where += " AND length(embedding) = ?"
        params.append(expected_dim * 4)
    if thread_id:
        where += " AND thread_id = ?"
        params.append(thread_id)
    try:
        with db.read() as conn:
            row = conn.execute(f"SELECT 1 FROM conversation_archive WHERE {where} LIMIT 1", params).fetchone()
    except Exception as error:
        logger.warning("Failed to check archive entries: %s", error)
        return False
    return row is not None


def search_archive(
    db: Database,
    query: str,
    character_name: str,
    thread_id: str = "",
    top_k: int = 3,
    score_threshold: float = 0.5,
    *,
    query_embedding: list[float] | None = None,
    check_empty: bool = True,
) -> list[dict]:
    """Search conversation archive for exchanges relevant to the query."""
    if not db.vec_enabled:
        return []

    if query_embedding is None:
        if check_empty and not has_archive_entries(db, character_name, thread_id=thread_id):
            return []
        try:
            query_embedding = get_embedding(query)
        except Exception as error:
            logger.warning("Failed to embed query: %s", error)
            return []

    embed_model = config.embed_model_key
    query_blob = sqlite_vec.serialize_float32(query_embedding)
    where = "character_name = ? AND embed_model = ? AND length(embedding) = ?"
    params: list[object] = [query_blob, character_name.lower(), embed_model, len(query_blob)]
    if thread_id:
        where += " AND thread_id = ?"
        params.append(thread_id)
    params.extend([score_threshold, top_k])

    # ponytail: pre-filtered SQL scan per character/thread; move to pgvector HNSW if global unfiltered search >100k batches.
    sql = f"""
        SELECT exchanges_json, score FROM (
            SELECT exchanges_json, (1.0 - vec_distance_cosine(embedding, ?)) AS score
            FROM conversation_archive
            WHERE {where}
        )
        WHERE score >= ?
        ORDER BY score DESC
        LIMIT ?
    """
    try:
        with db.read() as conn:
            rows = conn.execute(sql, params).fetchall()
    except Exception as error:
        logger.warning("Failed to search archive: %s", error)
        return []

    archive_results = []
    for row in rows:
        score = float(row["score"])
        for exchange in json.loads(row["exchanges_json"]):
            if "user_message" not in exchange or "ai_response" not in exchange:
                continue
            archive_results.append(
                {
                    "user_message": exchange["user_message"],
                    "ai_response": exchange["ai_response"],
                    "score": score,
                }
            )
    return archive_results


def index_batch(
    db: Database,
    messages: list,
    character_name: str,
    thread_id: str = "",
    *,
    character_slug: str = "",
) -> None:
    """Index a batch of conversation exchanges as a single embedded row."""
    if not db.vec_enabled:
        return

    exchanges = []
    index = 0
    while index < len(messages) - 1:
        if messages[index].type == "human" and messages[index + 1].type == "ai":
            exchanges.append(
                (
                    message_content_to_text(messages[index].content),
                    message_content_to_text(messages[index + 1].content),
                )
            )
            index += 2
        else:
            index += 1

    if not exchanges:
        return

    embed_model = config.embed_model_key
    combined_parts = [f"User: {user_msg}\n{character_name}: {ai_resp}" for user_msg, ai_resp in exchanges]
    combined_text = "\n---\n".join(combined_parts)
    point_id = _make_point_id(combined_text, character_name, thread_id, embed_model)

    try:
        embedding = get_embedding(combined_text)
    except Exception as error:
        logger.warning("Failed to embed batch: %s", error)
        return

    exchanges_json = json.dumps([{"user_message": u, "ai_response": a} for u, a in exchanges], ensure_ascii=False)
    embedding_blob = sqlite_vec.serialize_float32(embedding)
    now = datetime.now(UTC).isoformat()

    try:
        with db.transaction() as conn:
            if thread_id:
                exists = conn.execute(
                    """
                    SELECT 1 FROM threads WHERE thread_id = ?
                    UNION ALL
                    SELECT 1 FROM checkpoints WHERE thread_id = ?
                    LIMIT 1
                    """,
                    (thread_id, thread_id),
                ).fetchone()
                if exists is None:
                    return
            conn.execute(
                """
                INSERT OR REPLACE INTO conversation_archive (
                    id, character_name, character_slug, thread_id, embed_model,
                    exchanges_json, combined_text, embedding, indexed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    point_id,
                    character_name.lower(),
                    character_slug,
                    thread_id,
                    embed_model,
                    exchanges_json,
                    combined_text,
                    embedding_blob,
                    now,
                ),
            )
    except Exception as error:
        logger.warning("Failed to upsert batch: %s", error)
        return

    logger.info("Indexed batch of %d exchanges into SQLite archive", len(exchanges))
