"""Seed paths and SQLite + sqlite-vec storage behavior."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import patch

from langchain_core.messages import AIMessage, HumanMessage

from src.models.character import Character
from src.paths import CHARACTER_SEED_PATH, LOG_DIR, PROJECT_ROOT
from src.services import archive, characters
from src.services.database import Database
from src.services.facts import load_facts, save_facts
from src.services.threads import create_thread_document, delete_thread


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.close)

    def test_seed_is_independent_of_working_directory(self):
        previous = os.getcwd()
        with TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                defaults = characters._load_seed_documents()
                aria = next(doc for doc in defaults if doc["name"] == "Aria")
                prompt = characters._character_from_mapping(aria).build_system_prompt()
            finally:
                os.chdir(previous)
        self.assertEqual({doc["name"] for doc in defaults}, {"Aria", "Kai", "Elizabeth"})
        self.assertEqual(len({doc["slug"] for doc in defaults}), 3)
        for doc in defaults:
            self.assertRegex(doc["slug"], r"^[a-z0-9]{7}$")
        self.assertEqual(CHARACTER_SEED_PATH, PROJECT_ROOT / "src/configs/characters.json")
        self.assertEqual(LOG_DIR, PROJECT_ROOT / "runtime/logs")
        self.assertIn("You are roleplaying as Aria.", prompt)

    def test_first_seed_runs_once_and_does_not_reread_json(self):
        pending = characters._load_seed_documents()
        with (
            patch.object(characters, "_db", None),
            patch.object(characters, "_load_seed_documents", return_value=pending) as seed,
        ):
            characters.initialize_character_store(self.db)
            characters.initialize_character_store(self.db)
            loaded = characters.list_characters()

        seed.assert_called_once()
        self.assertEqual({c.name for c in loaded}, {"Aria", "Kai", "Elizabeth"})

    def test_existing_character_table_is_not_seeded(self):
        with self.db.transaction() as conn:
            characters._insert_character_row(
                conn,
                characters._character_document(Character("Custom", "P", "B", "G", slug="custom1")),
            )
        with (
            patch.object(characters, "_db", None),
            patch.object(characters, "_load_seed_documents", side_effect=AssertionError("unexpected seed read")),
        ):
            characters.initialize_character_store(self.db)
            loaded = characters.list_characters()
        self.assertEqual([c.slug for c in loaded], ["custom1"])

    def test_slug_collision_retries_with_a_new_code(self):
        with self.db.transaction() as conn:
            characters._insert_character_row(
                conn,
                characters._character_document(Character("Existing", "P", "B", "G", slug="aaaaaaa")),
            )
        character = Character("Name", "Persona", "Background", "Greeting")
        with (
            patch.object(characters, "_db", self.db),
            patch.object(characters.secrets, "choice", side_effect="a" * 7 + "x8te47z"),
        ):
            created = characters.create_character(character)

        self.assertEqual(created.slug, "x8te47z")

    def test_new_character_facts_use_slug_and_legacy_facts_use_name(self):
        save_facts(self.db, ["A fact", "A fact", "Second fact"], "Aria", character_slug="x8te47z")
        self.assertEqual(load_facts(self.db, "Aria", character_slug="x8te47z"), ["A fact", "Second fact"])
        self.assertEqual(load_facts(self.db, "Aria"), [])

        save_facts(self.db, ["Legacy fact"], "Aria")
        self.assertEqual(load_facts(self.db, "Aria"), ["Legacy fact"])

    def test_shared_delete_clears_metadata_checkpoints_and_archive(self):
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(self.db, aria, thread_id="aria-test")
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO checkpoints (thread_id, checkpoint_ns, checkpoint_id) VALUES (?, '', 'cp1')",
                ("aria-test",),
            )
            conn.execute(
                "INSERT INTO writes (thread_id, checkpoint_ns, checkpoint_id, task_id, task_path, idx, channel) "
                "VALUES (?, '', 'cp1', 't1', '', 0, 'messages')",
                ("aria-test",),
            )
        with patch.object(archive, "get_embedding", return_value=[1.0, 0.0, 0.0]):
            archive.index_batch(
                self.db,
                [HumanMessage(content="Hello"), AIMessage(content="Hi there")],
                character_name="Aria",
                thread_id="aria-test",
                character_slug="aria",
            )

        result = delete_thread("aria-test", self.db)
        self.assertEqual(result["records_deleted"], 3)
        self.assertTrue(result["archive_deleted"])

    def test_sqlite_vec_archive_indexes_and_recalls_matching_thread(self):
        self.assertTrue(self.db.vec_enabled)
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(self.db, aria, thread_id="aria-1")
        embeddings = {
            "User: Tell me about Moonblade\nAria: Moonblade is an elven sword.": [1.0, 0.0, 0.0],
            "User: What is for dinner?\nAria: Roasted venison.": [0.0, 1.0, 0.0],
            "Moonblade": [0.99, 0.1, 0.0],
        }
        with patch.object(archive, "get_embedding", side_effect=lambda text: embeddings[text]):
            archive.index_batch(
                self.db,
                [HumanMessage(content="Tell me about Moonblade"), AIMessage(content="Moonblade is an elven sword.")],
                character_name="Aria",
                thread_id="aria-1",
                character_slug="aria",
            )
            archive.index_batch(
                self.db,
                [HumanMessage(content="What is for dinner?"), AIMessage(content="Roasted venison.")],
                character_name="Aria",
                thread_id="aria-1",
                character_slug="aria",
            )
            hits = archive.search_archive(self.db, "Moonblade", character_name="Aria", thread_id="aria-1", score_threshold=0.7)

        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["ai_response"], "Moonblade is an elven sword.")
        self.assertGreater(hits[0]["score"], 0.9)

    def test_late_archive_index_does_not_resurrect_deleted_thread(self):
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(self.db, aria, thread_id="aria-gone")
        delete_thread("aria-gone", self.db)

        with patch.object(archive, "get_embedding", return_value=[1.0, 0.0, 0.0]):
            archive.index_batch(
                self.db,
                [HumanMessage(content="Old message"), AIMessage(content="Old reply")],
                character_name="Aria",
                thread_id="aria-gone",
                character_slug="aria",
            )

        with self.db.read() as conn:
            count = conn.execute("SELECT COUNT(*) FROM conversation_archive WHERE thread_id = ?", ("aria-gone",)).fetchone()[0]
        self.assertEqual(count, 0)

    def test_transaction_uses_begin_immediate_across_connections(self):
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "shared.db"
            db1 = Database(db_path)
            db2 = Database(db_path)
            try:
                aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
                create_thread_document(db1, aria, thread_id="aria-race")

                tx_started = Event()
                release_tx = Event()
                delete_finished = Event()

                def hold_write_tx():
                    with db2.transaction() as conn:
                        conn.execute("SELECT 1 FROM threads WHERE thread_id = ?", ("aria-race",)).fetchone()
                        tx_started.set()
                        release_tx.wait(timeout=2)
                        conn.execute("DELETE FROM threads WHERE thread_id = ?", ("aria-race",))
                    delete_finished.set()

                deleter = Thread(target=hold_write_tx, daemon=True)
                deleter.start()
                self.assertTrue(tx_started.wait(timeout=2))

                index_done = Event()

                def run_late_index():
                    with patch.object(archive, "get_embedding", return_value=[1.0, 0.0, 0.0]):
                        archive.index_batch(
                            db1,
                            [HumanMessage(content="Late msg"), AIMessage(content="Late reply")],
                            character_name="Aria",
                            thread_id="aria-race",
                            character_slug="aria",
                        )
                    index_done.set()

                indexer = Thread(target=run_late_index, daemon=True)
                indexer.start()
                # index_batch must block on BEGIN IMMEDIATE while db2 holds the write lock
                self.assertFalse(index_done.wait(timeout=0.05))

                release_tx.set()
                deleter.join(timeout=2)
                indexer.join(timeout=2)
                self.assertTrue(delete_finished.is_set())
                self.assertTrue(index_done.is_set())

                with db1.read() as conn:
                    count = conn.execute(
                        "SELECT COUNT(*) FROM conversation_archive WHERE thread_id = ?", ("aria-race",)
                    ).fetchone()[0]
                self.assertEqual(count, 0)
            finally:
                db1.close()
                db2.close()

    def test_archive_search_isolates_embedding_models_and_dimensions(self):
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(self.db, aria, thread_id="aria-mixed")

        with (
            patch.object(archive.config, "ollama_embed_model", "model-3d"),
            patch.object(archive, "get_embedding", return_value=[1.0, 0.0, 0.0]),
        ):
            archive.index_batch(
                self.db,
                [HumanMessage(content="Tell me about Moonblade"), AIMessage(content="An elven blade.")],
                character_name="Aria",
                thread_id="aria-mixed",
                character_slug="aria",
            )

        with (
            patch.object(archive.config, "ollama_embed_model", "model-4d"),
            patch.object(archive, "get_embedding", return_value=[0.0, 1.0, 0.0, 0.0]),
        ):
            archive.index_batch(
                self.db,
                [HumanMessage(content="Tell me about Silverwood"), AIMessage(content="An ancient forest.")],
                character_name="Aria",
                thread_id="aria-mixed",
                character_slug="aria",
            )
            hits_4d = archive.search_archive(
                self.db, "Silverwood", character_name="Aria", thread_id="aria-mixed", score_threshold=0.7
            )

        with (
            patch.object(archive.config, "ollama_embed_model", "model-3d"),
            patch.object(archive, "get_embedding", return_value=[1.0, 0.0, 0.0]),
        ):
            hits_3d = archive.search_archive(
                self.db, "Moonblade", character_name="Aria", thread_id="aria-mixed", score_threshold=0.7
            )

        self.assertEqual([h["ai_response"] for h in hits_4d], ["An ancient forest."])
        self.assertEqual([h["ai_response"] for h in hits_3d], ["An elven blade."])
