import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cards_fixture import V2_GOOD
from tools.jib.setup_blind_bench import GROUPS, METRICS, blind, score
from tools.jib.setup_learning import LIBRARIES, configure, review, share, stage


class SetupTests(unittest.TestCase):
    def test_stage_dedupe_and_independent_review(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            index = root / "index.md"
            index.write_text("SK-045 SK-020", encoding="utf-8")
            queue = root / "queue.json"
            queue.write_text(json.dumps({"items": [{"url": "https://example.org/cost-accounting"}]}))
            bundle = dict.fromkeys(("source_check", "model", "counterexample", "test_result"), "fixture")
            bundle.update(card=V2_GOOD, author="writer",
                          source="https://example.org/cost-accounting?utm_source=test")
            with self.assertRaisesRegex(ValueError, "learning queue"):
                stage(root, bundle, index, queue)
            queue.write_text('{"items":[]}')
            stage(root, bundle, index, queue)
            pending = root / "SK-201.json"
            original = pending.read_bytes()
            with self.assertRaisesRegex(ValueError, "already pending"):
                stage(root, bundle, index, queue)
            decision = {"reviewer": "WRITER", "decision": "approve", "evidence": "fixture"}
            with self.assertRaisesRegex(ValueError, "independent"):
                review(root, "SK-201", decision)
            destination = root / "shared"
            with self.assertRaises(FileNotFoundError):
                share(root, "SK-201", destination)
            review(root, "SK-201", dict(decision, reviewer="reviewer"))
            share(root, "SK-201", destination)
            self.assertEqual(json.loads((destination / "SK-201.json").read_text())["status"],
                             "approved_for_team")
            self.assertEqual(pending.read_bytes(), original)

    def test_configuration_is_idempotent_and_incomplete_listing_fails(self):
        present = {LIBRARIES[0]}

        def fake_cli(_, command, *args):
            if command == "kb":
                self.assertNotIn(args[1], present)
                present.add(args[1])
                return None
            return {"topics": [{"name": name} for name in present], "has_more": False}

        with patch("tools.jib.setup_learning.cli", side_effect=fake_cli):
            plan = configure("getnote", False)
            self.assertEqual(len(present), 1)
            self.assertEqual(list(plan.values()).count("missing"), 4)
            self.assertEqual(list(configure("getnote", True).values()).count("created"), 4)
            self.assertEqual(set(configure("getnote", True).values()), {"exists"})
        with patch("tools.jib.setup_learning.cli", return_value={"topics": [], "has_more": True}):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                configure("getnote", True)

    def test_blinding_and_scoring(self):
        rows = [{"qid": "synthetic", "group": g, "answer": "fixture answer",
                 "tokens": 10, "cost": "0.001"} for g in GROUPS]
        with self.assertRaisesRegex(ValueError, "each group"):
            blind(rows[:-1], "operator", "AUD")
        answers, key = blind(rows, "operator", "AUD")
        self.assertTrue(all(set(row) == {"id", "qid", "answer"} for row in answers))
        scores = [dict.fromkeys(METRICS, 1) | {"id": row["id"]} for row in answers]
        with self.assertRaisesRegex(ValueError, "independent"):
            score(key, {"reviewer": "operator", "scores": scores})
        with self.assertRaisesRegex(ValueError, "one score"):
            score(key, {"reviewer": "reviewer", "scores": scores[:-1]})
        report = score(key, {"reviewer": "reviewer", "scores": scores})
        self.assertEqual(set(report["groups"]), GROUPS)
        self.assertEqual(report["groups"]["A"]["total_cost"], "0.001")


if __name__ == "__main__":
    unittest.main()
