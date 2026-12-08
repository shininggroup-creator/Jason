"""Command line for the recon tools.

python3 -m tools.jib.recon.cli check  case.json [--write]   # register ids, run every check, print JSON
python3 -m tools.jib.recon.cli report case.json [--out r.md]
python3 -m tools.jib.recon.cli resolve case.json CX-xxxxxx "resolution text"
python3 -m tools.jib.recon.cli sources case.json            # source map: channels per sub-question, S01-S04
python3 -m tools.jib.recon.cli req case.json [--out plan.md]   # requirement decomposition check + collection order
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.jib.recon import contradictions, report, requirements, review, source_map


def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _save(p, case):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(case, f, ensure_ascii=False, indent=1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="recon")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("case")
    c.add_argument("--write", action="store_true", help="save assigned ids / ledger back to the case file")
    r = sub.add_parser("report")
    r.add_argument("case")
    r.add_argument("--out")
    s = sub.add_parser("resolve")
    s.add_argument("case")
    s.add_argument("cx")
    s.add_argument("text")
    q = sub.add_parser("req")
    q.add_argument("case")
    q.add_argument("--out")
    m = sub.add_parser("sources")
    m.add_argument("case")
    a = ap.parse_args(argv)
    case = _load(a.case)
    if a.cmd == "check":
        res = review.run_all(case)
        if a.write:
            _save(a.case, case)
        json.dump({k: res[k] for k in ("summary", "corrections", "stop", "duplicate_sources")},
                  sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 1 if res["corrections"] else 0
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
    print(f"{a.cx} resolved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
