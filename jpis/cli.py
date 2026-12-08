"""命令行：python3 -m jpis.cli <命令>

  init                         建库并登记来源
  collect                      运行官方数据适配器（各来源独立）
  import-historical FILE SRC   导入历史价格 CSV/Excel
  import-sold FILE SRC         导入成交记录
  import-listings FILE PLATFORM SRC [--complete] [--day D]
  import-vg FILE               导入 VG 郊区文件（手动下载）
  growth REGION [--type house] [--series median] [--freq Q]
  report [--day D]             生成日报（私密目录）
  tick                         调度入口：运行所有到期任务
  status                       最近运行记录与来源状态
  discover [--agency X] [--max-pages N] [--recheck-days D] [--no-import]
                               中介官网房源发现 → private/jpis/cache/discover-<日期>.tsv，再导入（不完整扫描）
"""
from __future__ import annotations

import argparse
import json
import sys

from . import config, db, growth, pipeline, report, sources
from .adapters import files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="jpis")
    ap.add_argument("--private-dir")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init"); sp.add_parser("collect"); sp.add_parser("tick"); sp.add_parser("status")
    a = sp.add_parser("import-historical"); a.add_argument("file"); a.add_argument("source")
    a = sp.add_parser("import-sold"); a.add_argument("file"); a.add_argument("source")
    a = sp.add_parser("import-listings"); a.add_argument("file"); a.add_argument("platform"); a.add_argument("source")
    a.add_argument("--complete", action="store_true"); a.add_argument("--day")
    a = sp.add_parser("import-vg"); a.add_argument("file")
    a = sp.add_parser("growth"); a.add_argument("region"); a.add_argument("--type", default="house")
    a.add_argument("--series", default="median"); a.add_argument("--freq", default="Q"); a.add_argument("--until")
    a = sp.add_parser("report"); a.add_argument("--day")
    a = sp.add_parser("enrich"); a.add_argument("--only", help="只处理地址包含此文字的房源")
    a = sp.add_parser("import-soi"); a.add_argument("file"); a.add_argument("address"); a.add_argument("--url")
    a = sp.add_parser("discover"); a.add_argument("--agency", action="append", choices=["jellis", "barryplant", "fletchers", "buxton"])
    a.add_argument("--max-pages", type=int, default=300); a.add_argument("--recheck-days", type=int, default=3)
    a.add_argument("--no-import", action="store_true", help="只写 TSV，不导入数据库")
    a.add_argument("--all-suburbs", action="store_true", help="不按 114 个目标郊区筛选（覆盖四家中介站点地图的全部房源，需多天建缓存）")
    args = ap.parse_args(argv)
    cfg = config.load(args.private_dir)
    c = db.connect(cfg.db_path)
    sources.seed(c)
    if args.cmd == "init":
        print(f"数据库：{cfg.db_path}；来源 {c.execute('SELECT COUNT(*) FROM source_registry').fetchone()[0]} 个")
    elif args.cmd == "collect":
        print(json.dumps(pipeline.collect(c), ensure_ascii=False, indent=1))
    elif args.cmd == "import-historical":
        print(files.import_historical(c, args.file, args.source))
    elif args.cmd == "import-sold":
        print(files.import_sold(c, args.file, args.source))
    elif args.cmd == "import-listings":
        from datetime import date
        print(json.dumps(files.import_listings(c, args.file, platform=args.platform, source_id=args.source,
                                               day=args.day or date.today().isoformat(), complete=args.complete), ensure_ascii=False))
    elif args.cmd == "import-vg":
        print(files.import_vg_file(c, args.file))
    elif args.cmd == "growth":
        print(json.dumps(growth.analyze(c, args.region, args.type, args.series, args.freq, exclude_after=args.until),
                         ensure_ascii=False, indent=1, default=str))
    elif args.cmd == "report":
        print(report.write_daily(c, cfg, args.day))
    elif args.cmd == "enrich":
        from . import enrich, listings as L
        from .adapters import schools
        zp = schools.download(cfg.private_dir / "cache")
        zones = schools.SchoolZones(zp)
        c.execute("INSERT INTO job_runs(job, started_at, status) VALUES('enrich', ?, 'running')", (db.now_utc(),))
        n = {"ok": 0, "other": 0}
        for p in L.active_properties(c):
            if args.only and args.only.lower() not in p["address"].lower():
                continue
            r = enrich.enrich_property(c, p["property_id"], p["address"], p.get("land_sqm"), zones)
            n["ok" if r["status"] == "ok" else "other"] += 1
            print(p["address"], r["status"], (r.get("planning") or {}).get("overlays"), (r.get("schools") or {}).get("primary"))
        print(n)
    elif args.cmd == "import-soi":
        from . import enrich
        from .listings import property_id
        pid = property_id(args.address)
        row = c.execute("SELECT land_sqm FROM properties WHERE property_id=?", (pid,)).fetchone()
        if not row:
            print("找不到该房源（先导入房源）"); return 1
        d = enrich.import_soi(c, pid, args.file, args.url, row["land_sqm"])
        print(json.dumps({"comparables": d["comparables"], "estimate": d["estimate"]}, ensure_ascii=False, indent=1))
    elif args.cmd == "discover":
        from datetime import date
        from .adapters import agency
        day = date.today().isoformat()
        subs = None if args.all_suburbs else agency.load_target_suburbs(config.REPO_ROOT / "private" / "mel_property" / "suburbs.json")
        cache_dir = cfg.private_dir / "cache"
        res = agency.discover(args.agency, subs, max_pages=args.max_pages, recheck_days=args.recheck_days,
                              cache_path=cache_dir / "agency_cache.json")
        out = agency.write_tsv(res["records"], cache_dir / f"discover-{day}.tsv")
        summary = {"tsv": str(out), "records": len(res["records"]), "target_suburbs": len(subs) if subs else None,
                   "stats": {k: {kk: vv for kk, vv in v.items() if kk != "errors"} | {"errors": v["errors"][:5]}
                             for k, v in res["stats"].items()}}
        if not args.no_import:
            summary["import"] = files.import_listings(c, out, platform="agency", source_id="agency_pages", day=day, complete=False)
        print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    elif args.cmd == "tick":
        print(json.dumps(pipeline.tick(c, cfg), ensure_ascii=False, indent=1, default=str))
    elif args.cmd == "status":
        for r in c.execute("SELECT job, run_key, status, started_at, records, error FROM job_runs ORDER BY run_id DESC LIMIT 15"):
            print(dict(r))
        for r in c.execute("SELECT source_id, access, enabled, last_success, last_failure FROM source_registry"):
            print(dict(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
