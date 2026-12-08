"""Real-business feedback interface of the recon brain (JIB-RECON-APPLICATION-001).

Specialist projects (JPIS etc.) record what went wrong or wasted effort in real use. Records stay OUTSIDE the
public repository (default ~/.jib/feedback/<project>.jsonl); a path inside the repo is refused, because business
data is private. Records feed the continuous-learning loop (docs/jib/recon-brain/13-业务反馈与持续进化.md):
they are evidence for a candidate fix, never an automatic upgrade.

    python3 -m tools.jib.recon.feedback template
    python3 -m tools.jib.recon.feedback add record.json [--store DIR]
    python3 -m tools.jib.recon.feedback summary --project jpis [--store DIR]
"""
from __future__ import annotations

import argparse
import tools.jib.zh_cli  # noqa: F401
import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import List, Optional

from tools.jib.recon import api

REPO = Path(__file__).resolve().parents[3]
DEFAULT_STORE = Path(os.path.expanduser("~/.jib/feedback"))
SCHEMA_VERSION = "1.0"
CATEGORIES = {
    "intel_error": "情报错误", "omission": "遗漏", "wrong_inference": "错误推断", "bad_source": "错误来源",
    "forecast_miss": "预测偏差", "over_analysis": "过度分析", "duplicate_work": "重复调查",
    "needless_warning": "不必要风险警告", "tool_failure": "工具调用失败", "skill_gap": "知识或技能缺口",
    "token_cost": "Token 消耗", "time_cost": "耗时", "business_outcome": "实际业务结果",
}
GAP_TYPES = ("capability", "data", "unknown")
REQUIRED = ("project", "task_type", "date", "category", "problem", "evidence", "impact", "reproduce",
            "fix_direction", "gap_type")
# crude guards: business records must not carry secrets; reject obvious key / card / account patterns
SECRET = re.compile(r"(sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|\b\d{13,19}\b|password\s*[:=]|api[_-]?key\s*[:=])", re.I)


def template() -> dict:
    return {"schema_version": SCHEMA_VERSION, "project": "jpis", "task_type": "suburb_screening",
            "date": "2026-12-08", "category": "omission", "capability": "gaps",
            "problem": "一句话：哪里错了 / 漏了 / 多做了", "evidence": "能证明问题的事实或案件编号（不贴私人数据原文）",
            "impact": "对决策、时间或成本的影响", "reproduce": "复现条件：什么输入、什么能力、什么参数",
            "fix_direction": "建议修复方向（补检查项 / 修工具 / 补数据）", "gap_type": "capability",
            "tokens": 0, "minutes": 0, "business_outcome": ""}


def validate(rec: dict) -> List[str]:
    errs = []
    if not isinstance(rec, dict):
        return ["记录必须是 JSON 对象"]
    for k in REQUIRED:
        if rec.get(k) in (None, ""):
            errs.append("缺少字段：%s" % k)
    if rec.get("category") and rec["category"] not in CATEGORIES:
        errs.append("category 不在允许范围：%s" % "、".join(CATEGORIES))
    if rec.get("gap_type") and rec["gap_type"] not in GAP_TYPES:
        errs.append("gap_type 只能是 capability / data / unknown")
    cap = rec.get("capability")
    if cap and cap not in api.CAPS and cap != "none":
        errs.append("capability 不是已登记能力（不涉及能力时填 none）")
    if rec.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(rec["date"])):
        errs.append("date 格式应为 YYYY-MM-DD")
    for k in ("tokens", "minutes"):
        v = rec.get(k, 0)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
            errs.append("%s 必须是非负数" % k)
    if rec.get("project") and not re.fullmatch(r"[a-z0-9_-]{1,40}", str(rec["project"])):
        errs.append("project 只能用小写字母、数字、- 和 _")
    if SECRET.search(json.dumps(rec, ensure_ascii=False)):
        errs.append("记录里疑似有密钥、卡号或密码，拒绝写入")
    return errs


def _store(store: Optional[str]) -> Path:
    p = Path(os.path.expanduser(store)).resolve() if store else DEFAULT_STORE.resolve()
    if p == REPO or REPO in p.parents:
        raise ValueError("反馈存储目录不能在仓库内（仓库公开，业务数据属私人数据）：%s" % p)
    return p


def add(rec: dict, store: Optional[str] = None) -> Path:
    errs = validate(rec)
    if errs:
        raise ValueError("；".join(errs))
    d = _store(store)
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    f = d / ("%s.jsonl" % rec["project"])
    out = dict(rec, schema_version=SCHEMA_VERSION)
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(out, ensure_ascii=False) + "\n")
    os.chmod(f, 0o600)
    return f


def load(project: str, store: Optional[str] = None) -> List[dict]:
    f = _store(store) / ("%s.jsonl" % project)
    if not f.exists():
        return []
    return [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]


def summary(project: str, store: Optional[str] = None) -> dict:
    recs = load(project, store)
    return {"project": project, "records": len(recs),
            "by_category": dict(Counter(CATEGORIES.get(r["category"], r["category"]) for r in recs)),
            "by_capability": dict(Counter(r.get("capability") or "none" for r in recs)),
            "by_gap_type": dict(Counter(r.get("gap_type") for r in recs)),
            "tokens": sum(r.get("tokens", 0) for r in recs), "minutes": sum(r.get("minutes", 0) for r in recs),
            "repeated": [k for k, n in Counter((r.get("capability"), r["category"]) for r in recs).items() if n >= 2]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="recon-feedback", description="侦察大脑业务反馈（存仓库外，不进公开仓库）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("template", help="打印一条空白记录")
    a = sub.add_parser("add", help="校验并追加一条记录")
    a.add_argument("record")
    a.add_argument("--store")
    s = sub.add_parser("summary", help="按类别、能力汇总")
    s.add_argument("--project", required=True)
    s.add_argument("--store")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "template":
            print(json.dumps(template(), ensure_ascii=False, indent=1))
        elif args.cmd == "add":
            print("已写入：%s" % add(json.load(open(args.record, encoding="utf-8")), args.store))
        else:
            print(json.dumps(summary(args.project, args.store), ensure_ascii=False, indent=1, default=str))
    except (ValueError, OSError) as e:
        print("错误：%s" % e)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
