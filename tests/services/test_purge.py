from threading import Event, Thread

import sqlite_vec

from src.models.character import Character
from src.services import characters, logger
from src.services.database import Database
from src.services.facts import load_facts, save_facts
from src.utils import locks


def test_delete_character_purges_owned_data_and_preserves_logs(monkeypatch, tmp_path):
    monkeypatch.setattr(locks, "CHARACTER_LOCK_PATH", tmp_path / "characters.lock")
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")

    db = Database(":memory:")
    try:
        own_char = Character("Aria", "Ranger", "Forest", "Hello", slug="abcdef1", generated_slug=True)
        other_char = Character("Aria", "Bard", "City", "Greetings", slug="other12", generated_slug=True)
        with db.transaction() as conn:
            characters._insert_character_row(conn, characters._character_document(own_char))
            characters._insert_character_row(conn, characters._character_document(other_char))
        monkeypatch.setattr(characters, "_db", db)

        own = "custom-thread"
        orphan = "abcdef1-abcdef01"
        other = "abcdef1-1abcdef0"
        archive_only = "old-custom-thread"

        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO threads (thread_id, character_slug, character_name, created_at, updated_at) "
                "VALUES (?, ?, ?, '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')",
                (own, "abcdef1", "Aria"),
            )
            conn.execute(
                "INSERT INTO threads (thread_id, character_slug, character_name, created_at, updated_at) "
                "VALUES (?, ?, ?, '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')",
                (other, "other12", "Aria"),
            )
            for tid in (own, orphan, other, archive_only):
                conn.execute(
                    "INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id) VALUES (?, '', 'cp1')",
                    (tid,),
                )
                conn.execute(
                    "INSERT INTO writes (thread_id, checkpoint_ns, checkpoint_id, task_id, task_path, idx, channel) "
                    "VALUES (?, '', 'cp1', 't1', '', 0, 'messages')",
                    (tid,),
                )
            vec = sqlite_vec.serialize_float32([1.0])
            archive_rows = [
                ("0", "aria", "", own),
                ("1", "aria", "", orphan),
                ("2", "aria", "", other),
                ("3", "aria", "abcdef1", archive_only),
                ("4", "aria", "", ""),
                ("5", "aria", "other12", ""),
            ]
            conn.executemany(
                """
                INSERT INTO conversation_archive
                    (id, character_name, character_slug, thread_id, exchanges_json, combined_text, embedding, indexed_at)
                VALUES (?, ?, ?, ?, '[]', 'text', ?, '2026-01-01T00:00:00+00:00')
                """,
                [(aid, cname, cslug, tid, vec) for aid, cname, cslug, tid in archive_rows],
            )

        save_facts(db, ["Own fact"], "Aria", character_slug="abcdef1")
        save_facts(db, ["Other fact"], "Aria", character_slug="other12")

        logger.log_ai_call("rag_search", thread_id=archive_only)
        logger.log_ai_call("rag_search", thread_id=other)
        logger.log_ai_call("rag_search", character_slug="abcdef1", thread_id=own)
        call = logger.LogCall("generate", character_slug="abcdef1", thread_id=own)
        logger.log_ai_response(call, character_slug=call.character_slug, thread_id=call.thread_id, response="Reply")
        logger.log_error("test", ValueError("Error"), character_slug=call.character_slug, thread_id=call.thread_id)
        logs_before = {path: path.read_bytes() for path in logger.LOG_DIR.glob("*/*.log")}
        assert {path.name for path in logs_before} == {"request.log", "response.log", "error.log"}

        assert characters.delete_character("abcdef1")

        with db.read() as conn:
            remaining_archive = {str(r["id"]) for r in conn.execute("SELECT id FROM conversation_archive").fetchall()}
            remaining_threads = {str(r["thread_id"]) for r in conn.execute("SELECT thread_id FROM threads").fetchall()}
            remaining_checkpoints = {str(r["thread_id"]) for r in conn.execute("SELECT thread_id FROM checkpoints").fetchall()}
            remaining_writes = {str(r["thread_id"]) for r in conn.execute("SELECT thread_id FROM writes").fetchall()}
            remaining_chars = {str(r["slug"]) for r in conn.execute("SELECT slug FROM characters").fetchall()}

        assert remaining_archive == {"2", "4", "5"}
        assert remaining_threads == {other}
        assert remaining_checkpoints == {other}
        assert remaining_writes == {other}
        assert remaining_chars == {"other12"}
        assert load_facts(db, "Aria", character_slug="abcdef1") == []
        assert load_facts(db, "Aria", character_slug="other12") == ["Other fact"]
        assert {path: path.read_bytes() for path in logger.LOG_DIR.glob("*/*.log")} == logs_before
    finally:
        db.close()


def test_character_deletion_lock_waits_for_active_writer(monkeypatch, tmp_path):
    monkeypatch.setattr(locks, "CHARACTER_LOCK_PATH", tmp_path / "characters.lock")
    attempting = Event()
    acquired = Event()

    def delete():
        attempting.set()
        with locks.character_activity(exclusive=True):
            acquired.set()

    with locks.character_activity():
        worker = Thread(target=delete, daemon=True)
        worker.start()
        assert attempting.wait(2)
        assert not acquired.wait(0.05)

    assert acquired.wait(2)
    worker.join(timeout=2)
