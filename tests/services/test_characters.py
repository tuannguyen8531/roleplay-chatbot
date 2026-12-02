"""Seed paths and storage behavior after moving out of app.models."""

import os
import unittest
from unittest.mock import MagicMock, patch

from pymongo.errors import DuplicateKeyError, OperationFailure

from src.config import config
from src.models.character import Character
from src.paths import CHARACTER_SEED_PATH, LOG_DIR, PROJECT_ROOT
from src.services import characters
from src.services.facts import load_facts, save_facts
from src.services.threads import delete_thread


class StorageTests(unittest.TestCase):
    def test_seed_is_independent_of_working_directory(self):
        previous = os.getcwd()
        try:
            os.chdir("/tmp")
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

    def test_first_seed_is_saved_and_retry_does_not_read_json(self):
        mongo = MagicMock()
        db = mongo["test"]
        collection = MagicMock()
        metadata = MagicMock()
        db.__getitem__.side_effect = {"characters": collection, "app_metadata": metadata}.__getitem__
        db.list_collection_names.return_value = []
        pending = characters._load_seed_documents()
        metadata.find_one.side_effect = [None, {"pending": pending}, {"_id": "character_seed"}]
        metadata.find_one_and_update.return_value = {"pending": pending}
        collection.update_one.side_effect = OperationFailure("interrupted")
        with (
            patch.object(characters, "_collection", None),
            patch.object(characters, "_load_seed_documents", return_value=pending) as seed,
        ):
            with self.assertRaises(OperationFailure):
                characters.initialize_character_store(mongo, "test")
            metadata.update_one.assert_not_called()

            collection.update_one.reset_mock(side_effect=True)
            characters.initialize_character_store(mongo, "test")
            characters.initialize_character_store(mongo, "test")

        seed.assert_called_once()
        metadata.update_one.assert_called_once_with({"_id": "character_seed"}, {"$unset": {"pending": ""}})
        self.assertEqual(collection.update_one.call_count, 3)
        for call in collection.update_one.call_args_list:
            self.assertEqual(set(call.args[1]), {"$setOnInsert"})
            self.assertTrue(call.kwargs["upsert"])

    def test_existing_empty_character_collection_is_not_seeded(self):
        mongo = MagicMock()
        db = mongo["test"]
        metadata, collection = MagicMock(), MagicMock()
        db.__getitem__.side_effect = {"characters": collection, "app_metadata": metadata}.__getitem__
        db.list_collection_names.return_value = ["characters"]
        metadata.find_one.return_value = None
        metadata.find_one_and_update.return_value = {"pending": []}
        with (
            patch.object(characters, "_collection", None),
            patch.object(characters, "_load_seed_documents", side_effect=AssertionError("unexpected seed read")),
        ):
            characters.initialize_character_store(mongo, "test")
        collection.update_one.assert_not_called()
        metadata.update_one.assert_called_once()

    def test_slug_collision_retries_with_a_new_code(self):
        collection = MagicMock()
        collection.insert_one.side_effect = [DuplicateKeyError("duplicate"), None]
        character = Character("Name", "Persona", "Background", "Greeting")
        with (
            patch.object(characters, "_collection", collection),
            patch.object(characters.secrets, "choice", side_effect="a" * 7 + "x8te47z"),
        ):
            created = characters.create_character(character)

        self.assertEqual(created.slug, "x8te47z")
        self.assertEqual([call.args[0]["slug"] for call in collection.insert_one.call_args_list], ["aaaaaaa", "x8te47z"])

    def test_new_character_facts_use_slug_and_legacy_facts_use_name(self):
        mongo = MagicMock()
        collection = mongo[config.mongodb_db_name]["user_facts"]
        collection.find_one.return_value = {"facts": ["A fact"]}

        save_facts(mongo, ["A fact"], "Aria", character_slug="x8te47z")
        self.assertEqual(collection.update_one.call_args.args[0], {"user_id": "default", "character_slug": "x8te47z"})
        collection.find_one.assert_called_once_with({"user_id": "default", "character_slug": "x8te47z"})
        load_facts(mongo, "Aria")
        self.assertEqual(collection.find_one.call_args.args[0], {"user_id": "default", "character_name": "aria"})

    def test_shared_delete_clears_metadata_and_checkpoints(self):
        mongo = MagicMock()
        db = mongo["chatbot"]
        collections = {name: MagicMock() for name in ("threads", "checkpoints", "checkpoint_writes", "checkpoint_blobs")}
        db.__getitem__.side_effect = collections.__getitem__
        for collection in collections.values():
            collection.delete_many.return_value.deleted_count = 1
        with patch("src.services.threads.config.mongodb_db_name", "chatbot"):
            result = delete_thread("aria-test", mongo)
        self.assertEqual(result["mongo_records_deleted"], 4)
        for name in ("threads", "checkpoints", "checkpoint_writes", "checkpoint_blobs"):
            db[name].delete_many.assert_called_once_with({"thread_id": "aria-test"})
