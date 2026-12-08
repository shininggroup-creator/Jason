"""Command line for the recon tools.

python3 -m tools.jib.recon.cli check  case.json [--write]   # register ids, run every check, print JSON
python3 -m tools.jib.recon.cli report case.json [--out r.md]
python3 -m tools.jib.recon.cli resolve case.json CX-xxxxxx "resolution text"
python3 -m tools.jib.recon.cli sources case.json            # source map: channels per sub-question, S01-S04
python3 -m tools.jib.recon.cli req case.json [--out plan.md]   # requirement decomposition check + collection order
"""
from __future__ import annotations

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import sys

from tools.jib.zh_cli import zh_json
from tools.jib.recon import ach, contradictions, depth, judgment, report, requirements, review, source_map, update


def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _save(p, case):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(case, f, ensure_ascii=False, indent=1)


def _check_text(res: dict) -> str:
    L = [f"待修正事项：{len(res['corrections'])} 条"]
    for t, n in res["summary"].items():
        L.append(f"  - {t}：{n}")
    for c in res["corrections"]:
        L.append(f"[{c['type']}] {c['target']}：{c['fix']}" + (f"（{c['detail']}）" if c.get("detail") else ""))
    st = res.get("stop") or {}
    if st:
        L.append(f"过程回放：共 {st.get('steps', 0)} 步，应停在第 {st.get('stop_at') or '—'} 步，原因：{st.get('reason') or '—'}")
    if res["duplicate_sources"]:
        L.append(f"不独立的来源对：{len(res['duplicate_sources'])} 对")
        for d in res["duplicate_sources"]:
            L.append(f"  - {d['a']} 与 {d['b']}：{d['reason']}")
    return "\n".join(L) + "\n"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="recon")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="登记编号并运行全部检查")
    c.add_argument("case", help="案件文件（JSON）")
    c.add_argument("--write", action="store_true", help="把分配的编号和矛盾台账写回案件文件")
    c.add_argument("--json", action="store_true", help="以 JSON 输出（供程序读取）")
    r = sub.add_parser("report", help="生成中文情报报告")
    r.add_argument("case", help="案件文件（JSON）")
    r.add_argument("--out", help="输出路径")
    s = sub.add_parser("resolve", help="解决一条矛盾并写明依据")
    s.add_argument("case", help="案件文件（JSON）")
    s.add_argument("cx", help="矛盾编号（CX-xxxxxx）")
    s.add_argument("text", help="解决依据")
    q = sub.add_parser("req", help="检查情报需求计划并给出收集顺序")
    q.add_argument("case", help="案件文件（JSON）")
    q.add_argument("--out", help="输出路径")
    m = sub.add_parser("sources", help="来源地图：为每个子问题推荐渠道并检查")
    m.add_argument("case", help="案件文件（JSON）")
    h = sub.add_parser("ach", help="竞争性假设分析：矩阵、不符得分、关键证据、是否可停止")
    h.add_argument("case", help="案件文件（JSON）")
    g = sub.add_parser("judge", help="综合研判检查：结论是否落到决策、概率用语、风险与机会、关键假设")
    g.add_argument("case", help="案件文件（JSON）")
    g.add_argument("--depth", choices=["轻量", "专业", "深度"], default="专业", help="分析深度（由 cli depth 给出）")
    d = sub.add_parser("depth", help="分析深度调度：按决策风险、可逆性、证据和成本选轻量、专业或深度")
    d.add_argument("case", help="案件文件（JSON，含 triage 段）")
    u = sub.add_parser("update", help="动态更新与复盘：撤回证据、观察指标触发、修改纪律、预测记分")
    u.add_argument("case", help="案件文件（JSON）")
    u.add_argument("--before", help="更新前的案件文件，用来比较领先假设是否改变")
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    case = _load(a.case)
    if a.cmd == "check":
        res = review.run_all(case)
        if a.write:
            _save(a.case, case)
        if a.json:
            print(zh_json({k: res[k] for k in ("summary", "corrections", "stop", "duplicate_sources")}, indent=1))
        else:
            sys.stdout.write(_check_text(res))
        return 1 if res["corrections"] else 0
    if a.cmd == "update":
        before = _load(a.before) if a.before else None
        sys.stdout.write(update.render(case, before))
        return 1 if update.check(case, before) else 0
    if a.cmd == "depth":
        sys.stdout.write(depth.render(case))
        return 0
    if a.cmd == "judge":
        sys.stdout.write(judgment.render(case, a.depth))
        return 1 if judgment.check(case, a.depth) else 0
    if a.cmd == "ach":
        res = ach.analyse(case)
        sys.stdout.write(ach.render(res))
        return 1 if any(f["code"] in ("A01", "A02", "A03") for f in res["flags"]) else 0
    if a.cmd == "sources":
        req = case.get("requirement", case)
        sys.stdout.write(source_map.render(req))
        return 1 if source_map.check(req) else 0
    if a.cmd == "req":
        req = case.get("requirement", case)
        md = requirements.render(req)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(md)
        else:
            sys.stdout.write(md)
        return 1 if requirements.check(req) else 0
    if a.cmd == "report":
        md = report.render(case)
        if a.out:
            open(a.out, "w", encoding="utf-8").write(md)
        else:
            sys.stdout.write(md)
        return 0
    review.run_all(case)
    contradictions.resolve(case, a.cx, a.text)
    _save(a.case, case)
    print(f"矛盾 {a.cx} 已标记为已解决")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
