import json, sqlite3, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from jpis import storage


def mkdb(p):
    c = sqlite3.connect(p)
    c.executescript("CREATE TABLE a(id INTEGER PRIMARY KEY, x TEXT); INSERT INTO a(x) VALUES('一'),('二');"
                    "CREATE TABLE b(k TEXT); INSERT INTO b VALUES('z');")
    c.commit(); c.close()


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(); self.d = Path(self.td.name)
        mkdb(self.d / "db.sqlite")

    def tearDown(self):
        self.td.cleanup()

    def test_backup_restore_roundtrip(self):
        m = storage.backup(self.d / "db.sqlite", self.d / "snap")
        self.assertEqual(m["tables"], {"a": 2, "b": 1})
        r = storage.restore(self.d / "snap", self.d / "new.sqlite")
        self.assertEqual(r["tables"], {"a": 2, "b": 1})
        self.assertEqual(sqlite3.connect(self.d / "new.sqlite").execute("SELECT x FROM a ORDER BY id").fetchall(), [("一",), ("二",)])
        self.assertTrue(storage.verify(self.d / "snap")["ok"])

    def test_deterministic_bytes(self):
        storage.backup(self.d / "db.sqlite", self.d / "s1"); storage.backup(self.d / "db.sqlite", self.d / "s2")
        self.assertEqual((self.d / "s1" / storage.SNAP_NAME).read_bytes(), (self.d / "s2" / storage.SNAP_NAME).read_bytes())

    def test_corrupt_snapshot_rejected(self):
        storage.backup(self.d / "db.sqlite", self.d / "snap")
        man = json.loads((self.d / "snap" / storage.MANIFEST).read_text()); man["sql_sha256"] = "0" * 64
        (self.d / "snap" / storage.MANIFEST).write_text(json.dumps(man))
        with self.assertRaises(RuntimeError):
            storage.restore(self.d / "snap", self.d / "x.sqlite")
        self.assertFalse((self.d / "x.sqlite").exists())

    def test_no_overwrite_by_default(self):
        storage.backup(self.d / "db.sqlite", self.d / "snap")
        with self.assertRaises(FileExistsError):
            storage.restore(self.d / "snap", self.d / "db.sqlite")

    def test_writer_lease(self):
        lease = self.d / "state" / "writer.json"
        with storage.writer_lock(lease, "daily"):
            self.assertTrue(json.loads(lease.read_text())["active"])
        self.assertFalse(json.loads(lease.read_text())["active"])
        lease.write_text(json.dumps({"who": "other", "since": datetime.now(timezone.utc).isoformat(), "active": True}))
        with self.assertRaises(RuntimeError):
            with storage.writer_lock(lease, "daily"):
                pass
        old = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
        lease.write_text(json.dumps({"who": "other", "since": old, "active": True}))
        with storage.writer_lock(lease, "daily"):
            pass
