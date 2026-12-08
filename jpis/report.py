"""中文日报生成（Markdown，写入私密目录）。没有合格房源时直说，不强行推荐。"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from . import listings as L
from .adapters.base import latest_series
from .privacy import ensure_private_path

EV_LABEL = {"new": "新上市", "relisted": "重新上市", "price_drop": "降价", "price_rise": "提价", "passed_in": "流拍",
            "sold": "成交", "under_offer": "已有买家报价（Under Offer）", "missing": "本次未出现（不等于成交）",
            "withdrawn_or_unknown": "连续未出现、状态未知", "auction_scheduled": "拍卖日期更新",
            "cross_platform_merge": "跨平台合并", "status_change": "状态变化", "withdrawn": "撤盘"}


def _money(v):
    return f"${v:,.0f}" if v is not None else "—"


def macro_lines(c: sqlite3.Connection) -> list[str]:
    out = []
    for ind, region, freq, label, unit in [("cash_rate", "AU", "M", "RBA 现金利率（月均）", "%"),
                                          ("unemployment_rate", "VIC", "M", "维州失业率", "%"),
                                          ("cpi", "Melbourne", "Q", "墨尔本 CPI 指数", "")]:
        s = latest_series(c, "economic_indicators", {"indicator": ind, "region": region, "freq": freq})
        if len(s) >= 2:
            ks = sorted(s)
            a, b = s[ks[-2]], s[ks[-1]]
            if ind == "cpi" and len(ks) >= 5:
                out.append(f"- {label}：{ks[-1]} 同比 {(s[ks[-1]] / s[ks[-5]] - 1) * 100:.1f}%")
            else:
                out.append(f"- {label}：{ks[-1]} 为 {b:.2f}{unit}（上期 {a:.2f}{unit}）")
    return out or ["- 宏观数据尚未采集"]


def top_properties(c: sqlite3.Connection, cfg, limit: int = 10) -> list[dict]:
    props = L.active_properties(c)
    scores = {r["property_id"]: dict(r) for r in c.execute(
        "SELECT * FROM property_scores s WHERE scored_at=(SELECT MAX(scored_at) FROM property_scores t WHERE t.property_id=s.property_id)")}
    for p in props:
        p["band"] = L.budget_band(p["guide_low"], p["guide_high"], cfg)
        p["band_all_in"] = L.budget_band(p["guide_low"], p["guide_high"], cfg, "all_in")
        p["score"] = scores.get(p["property_id"])
        p["risks"] = [dict(r) for r in c.execute("SELECT risk_type, severity, detail FROM property_risks WHERE property_id=? AND resolved=0",
                                                  (p["property_id"],))]
    keep = [p for p in props if p["band"] in ("in", "stretch", "unknown") and not any(r["severity"] == "veto" for r in p["risks"])]
    keep.sort(key=lambda p: (-(p["score"]["score"] or (sum((p["score"]["low"], p["score"]["high"])) / 2)) if p["score"] else 0,
                             -(p["land_sqm"] or 0)))
    return keep[:limit]


def daily(c: sqlite3.Connection, cfg, day: str | None = None) -> str:
    day = day or date.today().isoformat()
    ev = L.events_on(c, day)
    lines = [f"# JPIS 日报 {day}（私密）", ""]
    if cfg.budget_price is None and cfg.budget_all_in is None:
        lines.append("> 预算未在私密配置中设置：预算筛选未执行。")
    elif cfg.budget_mode is None:
        lines.append("> 预算口径未确认（纯房价 / 含税费），以纯房价口径筛选，含税费口径另列。")
    elif cfg.budget_mode == "either":
        lines.append("> 预算口径：纯房价或含税费都可以，看性价比。按纯房价 125 万筛选，每套另标是否符合含税费口径。")
    lines += ["", "## 一、今日市场及经济", *macro_lines(c), "", "## 二、房源变化"]
    any_ev = False
    for k in ("new", "relisted", "price_drop", "passed_in", "sold", "under_offer", "auction_scheduled", "missing", "withdrawn_or_unknown"):
        if ev.get(k):
            any_ev = True
            lines.append(f"- {EV_LABEL[k]}：{len(ev[k])} 套 — " + "；".join(e["address"] for e in ev[k][:8]) + ("……" if len(ev[k]) > 8 else ""))
    if not any_ev:
        lines.append("- 今日无房源变化记录（可能是采集未运行或来源失败，见第六节）")
    top = top_properties(c, cfg)
    vfile = cfg.reports_dir / f"value-{day}.md"
    if vfile.exists():  # JPIS-PRIORITY-002：价格、性价比、涨幅优先的排名与六问（由 jpis.value 生成）
        lines += ["", "## 三、性价比排名与今日六问", vfile.read_text(encoding="utf-8").split("\n", 1)[1].strip()]
        top = None
    else:
        lines += ["", "## 三、当前排名前 10（预算内或略超）"]
    if top is None:
        pass
    elif not top:
        lines.append("今天没有符合条件、值得关注的房源。")
    else:
        lines += ["| # | 地址 | 指导价 | 土地 m² | 纯房价口径 | 含税费口径 | 评分（区间） | 可信度 | 未解决风险 |", "|---|---|---|---|---|---|---|---|---|"]
        for i, p in enumerate(top, 1):
            s = p["score"]
            sc = f"{s['score'] if s['score'] is not None else '—'}（{s['low']}–{s['high']}）" if s else "未评分"
            lines.append(f"| {i} | {p['address']} | {p['guide_text'] or '—'} | {p['land_sqm'] or '—'} | {p['band']} | {p['band_all_in']} | {sc} | "
                         f"{s['confidence'] if s else '—'} | {'、'.join(r['risk_type'] for r in p['risks']) or '未核查'} |")
    yday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    lines += ["", "## 四、昨日与今日对比"]
    ch = c.execute("""SELECT a.property_id, a.rank AS r1, b.rank AS r0, p.address FROM property_scores a
                      JOIN property_scores b ON b.property_id=a.property_id AND substr(b.scored_at,1,10)=?
                      JOIN properties p ON p.property_id=a.property_id WHERE substr(a.scored_at,1,10)=? AND a.rank<>b.rank""", (yday, day)).fetchall()
    lines += [f"- {r['address']}：第 {r['r0']} → 第 {r['r1']}" for r in ch] or ["- 无排名变化数据"]
    st = L.stale(c, day, cfg.stale_days)
    lines += ["", f"## 五、长期未成交（≥{cfg.stale_days} 天）"] + ([f"- {r['address']}（首次出现 {r['first_seen']}）" for r in st] or ["- 无"])
    fails = c.execute("SELECT job, error FROM job_runs WHERE substr(started_at,1,10)=? AND status IN ('failed','skipped')", (day,)).fetchall()
    lines += ["", "## 六、数据采集状态"] + ([f"- {r['job']}：{r['error']}" for r in fails] or ["- 全部成功或今日未运行采集"])
    alerts = c.execute("SELECT * FROM alerts WHERE substr(created_at,1,10)=?", (day,)).fetchall()
    lines += ["", "## 七、提醒"] + ([f"- {a['title']}（证据：{a['evidence_json']}；来源：{a['sources_json']}）" for a in alerts] or ["- 无"])
    pending = [x for x, ok in (("预算口径（纯房价 / 含印花税及费用）", cfg.budget_mode), ("自住或投资", cfg.purpose),
                                ("贷款比例", cfg.lvr)) if not ok]
    lines += ["", "## 八、需要 Jason 确认"] + ([f"- {'、'.join(pending)}"] if pending else []) + ["- 银行贷款预批（可贷额度、实际利率）",
              "- 是否安排看房、是否联系中介（系统不会自行联系或出价）", "",
              "说明：指导价不是成交价；规划、产权、结构风险未经专业人员核实前不得作为购买依据。"]
    return "\n".join(lines)


def write_daily(c: sqlite3.Connection, cfg, day: str | None = None) -> Path:
    day = day or date.today().isoformat()
    path = ensure_private_path(cfg.reports_dir / f"daily-{day}.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(daily(c, cfg, day), encoding="utf-8")
    return path
