"""JIB-RECON-DEPLOY-001：侦察大脑 V1.0 试运行部署状态（只读，虚构数据）。"""
import json
import os
import subprocess
import sys
import unittest

import _helpers  # noqa: F401
from tools.jib.recon import deploy_status as D

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATE = os.path.join(ROOT, "docs", "jib", "recon-brain", "trial", "case-template.json")


class DeployStatus(unittest.TestCase):
    def test_trial_not_certified_and_candidates_locked(self):
        dep = json.load(open(D.DEPLOY, encoding="utf-8"))
        self.assertEqual(dep["version"], "1.0-trial")
        self.assertFalse(dep["certified"])
        self.assertFalse(dep["candidates"]["auto_load"])
        self.assertFalse(dep["candidates"]["auto_promote"])
        self.assertFalse(dep["model_changed"])
        self.assertFalse(dep["paid_calls"])
        self.assertEqual(dep["knowledge_interface"]["default"], "closed")

    def test_every_capability_has_a_real_cli_command(self):
        st = D.status(config_path="/nonexistent.json")
        self.assertEqual([c["zh"] for c in st["capabilities"] if not c["enabled"]], [])
        self.assertEqual(st["blockers"], [])

    def test_knowledge_interface_closed_without_security_acceptance(self):
        st = D.status(config_path="/nonexistent.json")
        self.assertFalse(st["knowledge_interface_open"])
        self.assertIn("独立工具模式", D.render(st))

    def test_template_runs_through_every_command(self):
        for cmd in ("depth", "req", "sources", "check", "ach", "judge", "update", "report"):
            r = subprocess.run([sys.executable, "-m", "tools.jib.recon.cli", cmd, TEMPLATE], cwd=ROOT,
                               capture_output=True, text=True, timeout=60)
            self.assertIn(r.returncode, (0, 1), (cmd, r.stderr))  # 1 = 发现待修正事项
            self.assertEqual(r.stderr.strip(), "", cmd)


if __name__ == "__main__":
    unittest.main()
