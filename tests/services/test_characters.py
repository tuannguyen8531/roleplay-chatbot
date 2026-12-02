"""Seed paths and storage behavior after moving out of app.models."""

import os
import unittest
from unittest.mock import MagicMock, patch

from src.paths import CHARACTER_SEED_PATH, LOG_DIR, PROJECT_ROOT
from src.services import characters
from src.services.threads import delete_thread


class StorageTests(unittest.TestCase):
    def test_seed_is_independent_of_working_directory(self):
        previous = os.getcwd()
        try:
            os.chdir("/tmp")
            defaults = characters.load_json_characters()
            prompt = defaults["aria"].build_system_prompt()
        finally:
            os.chdir(previous)
        self.assertEqual(set(defaults), {"aria", "kai", "elizabeth"})
        self.assertEqual(CHARACTER_SEED_PATH, PROJECT_ROOT / "src/configs/characters.json")
        self.assertEqual(LOG_DIR, PROJECT_ROOT / "runtime/logs")
        self.assertIn("You are roleplaying as Aria.", prompt)

    def test_seeding_does_not_overwrite_existing_characters(self):
        mongo = MagicMock()
        collection = mongo["test"]["characters"]
        collection.find.return_value.sort.return_value = []
        with patch.object(characters, "CHARACTERS", dict(characters.CHARACTERS)):
            count = characters.initialize_character_store(mongo, "test")
        self.assertEqual(count, 3)
        self.assertEqual(collection.update_one.call_count, 3)
        for call in collection.update_one.call_args_list:
            self.assertEqual(set(call.args[1]), {"$setOnInsert"})
            self.assertTrue(call.kwargs["upsert"])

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
