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


class StandaloneRecon(unittest.TestCase):
    """SECURITY-001：正式允许清单为空或网关未配置时，侦察工具仍可独立运行，但不加载未认证技能卡。"""

    def test_recon_runs_without_gateway_and_loads_no_candidates(self):
        from unittest import mock
        from tools.jib.recon import activation, depth
        with mock.patch.dict(os.environ, {"JIB_GATEWAY_CONFIG": "/nonexistent/gateway.json"}):
            d = depth.decide({"triage": {"stake": 100, "reversible": True, "evidence": "充分",
                                         "red_flags": [], "critical_unknowns": [], "compliance_gaps": []}})
            act = activation.activate("核实供应商 竞争性假设 C-ACH-001", activation.load_config(), max_cards=8)
        self.assertEqual(d["level"], "轻量")
        self.assertFalse([c for c in act.cards if str(c).startswith("C-")])

    def test_empty_formal_whitelist_rejected_by_gateway_config(self):
        from tools.jib.core.config import ConfigError, GatewayConfig
        with self.assertRaises(ConfigError):
            GatewayConfig({"formal_whitelist": []})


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
