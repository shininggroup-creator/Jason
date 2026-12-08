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


class CandidateRuntimeIsolation(unittest.TestCase):
    """运行时负向测试：调度代码在运行中不打开候选材料，选出的卡里也没有候选卡。"""

    def test_activation_runtime_never_opens_candidates(self):
        import builtins
        from unittest import mock
        from tools.jib.recon import activation
        real_open, opened = builtins.open, []

        def spy(file, *a, **k):
            opened.append(os.path.abspath(str(file)))
            return real_open(file, *a, **k)

        text = "核实供应商来源独立性，查政府采购中标、ABN、海关记录、信息缺口、竞争性假设、深度调度、C-ACH-001、C-DSP-001"
        with mock.patch("builtins.open", spy):
            cfg = activation.load_config()
            act = activation.activate(text, cfg, max_cards=8)
        bad = [p for p in opened if "candidates" in p or "recon_source_map" in p or "recon_domain_checklists" in p]
        self.assertEqual(bad, [])
        self.assertTrue(opened)                                   # 确实打开过配置，监视有效
        self.assertFalse([c for c in act.cards if str(c).startswith("C-")])

    def test_candidate_ids_absent_from_activation_registry(self):
        from tools.jib.recon import activation
        cfg = json.dumps(activation.load_config(), ensure_ascii=False)
        for p in glob.glob(os.path.join(ROOT, "docs/jib/recon-brain/candidates/C-*.md")):
            self.assertNotIn(os.path.basename(p).split("-")[0] + "-" + os.path.basename(p).split("-")[1], cfg)
