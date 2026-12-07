import json
import tempfile
import unittest
from pathlib import Path

from campaignagent.store import AuditLog, JsonStore


class TestStore(unittest.TestCase):
    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonStore(Path(tmp) / "book.json")
            self.assertIsNone(store.load(None))
            store.save({"a": [1, 2, 3]})
            self.assertEqual(store.load(), {"a": [1, 2, 3]})

    def test_atomic_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = JsonStore(Path(tmp) / "book.json")
            store.save({"v": 1})
            store.save({"v": 2})
            self.assertEqual(store.load()["v"], 2)
            leftovers = [p for p in Path(tmp).iterdir() if p.suffix == ".tmp"]
            self.assertEqual(leftovers, [])

    def test_corrupt_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "book.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                JsonStore(path).load()

    def test_audit_append_and_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = AuditLog(Path(tmp) / "audit.jsonl")
            self.assertEqual(log.count(), 0)
            record = log.append({"action": "approve", "campaign_id": "CMP-1"})
            self.assertEqual(record["seq"], 1)
            self.assertIn("at", record)
            log.append({"action": "launch", "campaign_id": "CMP-1"})
            self.assertEqual(log.count(), 2)
            entries = log.read_all()
            self.assertEqual(entries[1]["action"], "launch")

    def test_audit_lines_are_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = AuditLog(Path(tmp) / "audit.jsonl")
            log.append({"action": "x"})
            line = (Path(tmp) / "audit.jsonl").read_text(encoding="utf-8")
            json.loads(line.strip())


if __name__ == "__main__":
    unittest.main()
