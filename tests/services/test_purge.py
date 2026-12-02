from threading import Event, Thread
from unittest.mock import MagicMock

from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PointStruct, VectorParams

from src.services import characters, logger
from src.services.archive import COLLECTION_NAME
from src.utils import locks


def test_delete_character_purges_owned_data_and_preserves_logs(monkeypatch, tmp_path):
    monkeypatch.setattr(locks, "CHARACTER_LOCK_PATH", tmp_path / "characters.lock")
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    profile = {
        "_id": "own-profile",
        "slug": "abcdef1",
        "name": "Aria",
        "persona": "Ranger",
        "background": "Forest",
        "greeting": "Hello",
        "generated_slug": True,
    }
    db = MagicMock()
    collections = {
        name: MagicMock()
        for name in ("characters", "threads", "checkpoints", "checkpoint_writes", "checkpoint_blobs", "user_facts")
    }
    db.__getitem__.side_effect = collections.__getitem__
    collection = db["characters"]
    collection.database = db
    collection.find_one.return_value = profile
    collection.find.return_value = [{"name": "Aria", "generated_slug": True}]
    monkeypatch.setattr(characters, "_collection", collection)
    threads = db["threads"]
    own = "custom-thread"
    orphan = "abcdef1-abcdef01"
    other = "abcdef1-1abcdef0"
    archive_only = "old-custom-thread"
    threads.distinct.side_effect = lambda _, query: [other] if isinstance(query.get("character_slug"), dict) else [own]
    db["checkpoint_writes"].distinct.return_value = [orphan, other]

    logger.log_ai_call("rag_search", thread_id=archive_only)
    logger.log_ai_call("rag_search", thread_id=other)
    logger.log_ai_call("rag_search", character_slug="abcdef1", thread_id=own)
    call = logger.LogCall("generate", character_slug="abcdef1", thread_id=own)
    logger.log_ai_response(call, character_slug=call.character_slug, thread_id=call.thread_id, response="Reply")
    logger.log_error("test", ValueError("Error"), character_slug=call.character_slug, thread_id=call.thread_id)
    logs_before = {path: path.read_bytes() for path in logger.LOG_DIR.glob("*/*.log")}
    assert {path.name for path in logs_before} == {"request.log", "response.log", "error.log"}
    client = QdrantClient(":memory:")
    try:
        client.create_collection(COLLECTION_NAME, vectors_config=VectorParams(size=1, distance=Distance.DOT))
        payloads = [
            {"character_name": "aria", "thread_id": own},
            {"character_name": "aria", "thread_id": orphan},
            {"character_name": "aria", "thread_id": other},
            {"character_name": "aria", "thread_id": archive_only, "character_slug": "abcdef1"},
            {"character_name": "aria"},
            {"character_name": "aria", "character_slug": "other12"},
        ]
        client.upsert(COLLECTION_NAME, [PointStruct(id=i, vector=[1.0], payload=payload) for i, payload in enumerate(payloads)])

        assert characters.delete_character("abcdef1", client)
        points, _ = client.scroll(COLLECTION_NAME)
        assert {point.id for point in points} == {2, 4, 5}
    finally:
        client.close()

    profile_filter = {"_id": "own-profile"}
    assert collection.update_one.call_args_list[0].args[0] == profile_filter
    assert collection.update_one.call_args_list[0].args[1]["$set"]["is_active"] is False
    assert collection.update_one.call_args_list[1].args[1] == {"$addToSet": {"purge_thread_ids": {"$each": [archive_only]}}}
    collection.delete_one.assert_called_once_with(profile_filter)
    for name in ("threads", "checkpoints", "checkpoint_writes", "checkpoint_blobs"):
        db[name].delete_many.assert_called_once_with({"thread_id": {"$in": sorted([own, orphan, archive_only])}})
    db["user_facts"].delete_many.assert_called_once_with({"character_slug": "abcdef1"})
    assert {path: path.read_bytes() for path in logger.LOG_DIR.glob("*/*.log")} == logs_before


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
