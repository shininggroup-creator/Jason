import io
import json
import os
import random
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
from tools.jib import research_repro as rr

SCRIPT = """import os, random, sys
random.seed(int(os.environ.get("JIB_SEED", "0")))
data = open(sys.argv[1]).read().split()
print(sum(float(x) for x in data), random.random())
"""


class TestRepro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.data = os.path.join(d, "data.txt")
        self.code = os.path.join(d, "calc.py")
        with open(self.data, "w") as fh:
            fh.write("1 2 3\n")
        with open(self.code, "w") as fh:
            fh.write(SCRIPT)

    def tearDown(self):
        self.tmp.cleanup()

    def test_hash(self):
        self.assertEqual(rr.sha256_bytes(b"abc"),
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(rr.file_entries([self.data])[0]["size"], 6)

    def test_record_and_verify(self):
        cmd = [sys.executable, self.code, self.data]
        rec = rr.make_record(cmd, [self.data], [self.code], {"x": 1}, 42, [])
        self.assertEqual(rec["run"]["returncode"], 0)
        self.assertTrue(rec["run"]["stdout_preview"].startswith("6.0"))
        self.assertEqual(rec["seed"], 42)
        self.assertIn("python", rec["env"])
        self.assertTrue(rr.verify_record(rec)["reproduced"])
        with open(self.data, "w") as fh:
            fh.write("1 2 4\n")
        res = rr.verify_record(rec)
        self.assertFalse(res["reproduced"])
        kinds = {d["kind"] for d in res["differences"]}
        self.assertEqual(kinds, {"data", "run"})

    def test_seed_matters(self):
        cmd = [sys.executable, self.code, self.data]
        rec = rr.make_record(cmd, [], [], {}, 1, [])
        rec["seed"] = 2
        self.assertFalse(rr.verify_record(rec)["reproduced"])

    def test_missing_input(self):
        rec = rr.make_record(None, [self.data], [], {}, None, [])
        os.unlink(self.data)
        res = rr.verify_record(rec)
        self.assertEqual(res["differences"][0]["problem"], "missing")

    def test_callable(self):
        def calc(p):
            return {"v": p["a"] * 2, "r": random.random()}
        rec = rr.record_callable(calc, {"a": 3}, seed=7, data=[self.data])
        self.assertTrue(rr.verify_callable(calc, rec)["reproduced"])
        rec["params"] = {"a": 4}
        self.assertFalse(rr.verify_callable(calc, rec)["result_match"])

    def test_cli(self):
        out = os.path.join(self.tmp.name, "rec.json")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = rr.main(["record", "--out", out, "--data", self.data, "--code", self.code,
                          "--params", '{"alpha": 0.05}', "--seed", "42", "--",
                          sys.executable, self.code, self.data])
        self.assertEqual(rc, 0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = rr.main(["verify", out])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertTrue(json.loads(buf.getvalue())["reproduced"])


if __name__ == "__main__":
    unittest.main()
