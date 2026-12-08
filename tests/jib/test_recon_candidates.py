"""Guard: candidate cards and channel tables stay marked uncertified and are never auto-deployed."""
import glob
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class CandidateGuard(unittest.TestCase):
    def test_cards_marked(self):
        cards = glob.glob(os.path.join(ROOT, "docs/jib/recon-brain/candidates/C-*.md"))
        self.assertTrue(cards)
        for p in cards:
            self.assertIn("未经认证的候选材料，不得自动部署", open(p, encoding="utf-8").read(), p)

    def test_configs_not_deployable(self):
        for name in ("recon_source_map.json", "recon_domain_checklists.json"):
            d = json.load(open(os.path.join(ROOT, "config", name), encoding="utf-8"))
            self.assertIs(d["certified"], False)
            self.assertIs(d["auto_deploy"], False)

    def test_activation_does_not_read_candidates(self):
        src = open(os.path.join(ROOT, "tools/jib/recon/activation.py"), encoding="utf-8").read()
        for bad in ("candidates", "recon_source_map", "recon_domain_checklists"):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main()
