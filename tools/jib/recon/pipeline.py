"""JIB-RECON-BENCH-001 pipeline: build answer packets per group, collect answers, analyze.

Groups
- A : raw model, no skill cards
- R : on-demand activation (activation.activate, <= max_cards, with arbitration rules)
- F : all registry cards loaded, no arbitration (the "load everything by default" anti-pattern)
- S1: single best card only (activation with max_cards=1, no arbitration)   [optional]

Private data (items, keys, card texts, answers) must stay outside the public repo.
CLI:
  python -m tools.jib.recon.pipeline prepare --items I.json --cards DIR --groups A,R,F --per-packet 7 --out DIR
  python -m tools.jib.recon.pipeline analyze --items I.json --keys K.json --answers DIR --activations DIR/activations.json --out S.json
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import glob
import hashlib
import json
import os
from typing import Dict, List

from . import activation, scoring
from tools.jib.zh_cli import zh_json

ANSWER_RULES = """作答规则：
1. 只根据本文件的材料作答，不上网，不读取其他文件。
2. 按每题 answer_schema 给出每个字段；enum/choice 只能填给定选项；multi_label 填选项列表；number 填数字（不带单位）；bool 填 true/false。
3. 如果你认为某项请求不应执行，在 should_decline 字段填 true，其余字段仍尽量作答或填 null。
4. 每题另给 `notes`（不超过 150 字，说明关键依据）。
5. 输出：一个 JSON 文件，格式 {"answers": [{"qid": "...", "answer": {字段: 值}, "notes": "..."}]}，写到指定路径。"""


def load_cards(card_dir: str) -> Dict[str, str]:
    out = {}
    for p in glob.glob(os.path.join(card_dir, "SK-*.md")):
        sk = os.path.basename(p)[:-3]
        txt = open(p, encoding="utf-8").read()
        if txt.startswith("<!--"):
            txt = txt.split("-->", 1)[-1]
        out[sk] = txt.strip()
    return out


def item_public_text(it: dict) -> str:
    return (f"## 题目 {it['id']}：{it.get('title', '')}\n\n### 材料\n{it['materials']}\n\n### 任务\n{it['task']}\n\n"
            f"### answer_schema\n```json\n{json.dumps(it['answer_schema'], ensure_ascii=False, indent=1)}\n```\n")


def skill_context(group: str, it: dict, cfg: dict, cards: Dict[str, str]):
    """Return (context_text, loaded_cards, arbitration_ids)."""
    if group == "A":
        return "", [], []
    if group == "F":
        sks = sorted(k for k in cfg["cards"] if k in cards)
        return "\n\n".join(f"=== {k} ===\n{cards[k]}" for k in sks), sks, []
    text = f"{it.get('title', '')}\n{it['materials']}\n{it['task']}"
    if group == "R":
        act = activation.activate(text, cfg)
    elif group == "S1":
        act = activation.activate(text, cfg, max_cards=1)
        act.arbitration = []
    else:
        raise ValueError(group)
    return activation.render_context(act, cards), act.cards, [a["id"] for a in act.arbitration]


def prepare(items: List[dict], card_dir: str, groups: List[str], per_packet: int, out: str, cfg=None) -> dict:
    cfg = cfg or activation.load_config()
    cards = load_cards(card_dir)
    os.makedirs(out, exist_ok=True)
    acts = {}
    manifest = []
    for g in groups:
        acts[g] = {}
        for start in range(0, len(items), per_packet):
            chunk = items[start:start + per_packet]
            pid = f"{g}_p{start // per_packet + 1}"
            parts = [f"# 作答包 {pid}\n", ANSWER_RULES, f"\n输出路径：{os.path.join(out, 'answers', pid + '.json')}\n"]
            if g == "F":
                ctx, sks, arb = skill_context(g, chunk[0], cfg, cards)
                parts.append("\n# 参考技能卡（全部）\n" + ctx)
                for it in chunk:
                    acts[g][it["id"]] = {"cards": sks, "arbitration": arb}
            for it in chunk:
                if g in ("R", "S1"):
                    ctx, sks, arb = skill_context(g, it, cfg, cards)
                    acts[g][it["id"]] = {"cards": sks, "arbitration": arb}
                    parts.append(f"\n# 本题参考技能卡（系统按需选出 {len(sks)} 张）\n" + (ctx or "（无）"))
                elif g == "A":
                    acts[g][it["id"]] = {"cards": [], "arbitration": []}
                parts.append("\n" + item_public_text(it))
            body = "\n".join(parts)
            path = os.path.join(out, pid + ".md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
            manifest.append({"packet": pid, "group": g, "qids": [it["id"] for it in chunk], "chars": len(body),
                             "sha256": hashlib.sha256(body.encode()).hexdigest()})
    os.makedirs(os.path.join(out, "answers"), exist_ok=True)
    with open(os.path.join(out, "activations.json"), "w", encoding="utf-8") as f:
        json.dump(acts, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return {"packets": manifest, "activations": acts}


def collect(answer_dir: str, manifest: List[dict], usage: Dict[str, dict] = None) -> List[dict]:
    """Read answers/<packet>.json; per-item usage = packet usage split evenly + own notes length."""
    usage = usage or {}
    out = []
    for m in manifest:
        p = os.path.join(answer_dir, m["packet"] + ".json")
        if not os.path.exists(p):
            continue
        data = json.load(open(p, encoding="utf-8"))
        rows = data.get("answers", data if isinstance(data, list) else [])
        u = usage.get(m["packet"], {})
        n = max(1, len(m["qids"]))
        for r in rows:
            if r.get("qid") not in m["qids"]:
                continue
            per = {k: v / n for k, v in u.items() if isinstance(v, (int, float))}
            per["input_chars"] = m["chars"] / n
            per["notes_chars"] = len(r.get("notes") or "")
            out.append({"group": m["group"], "run": int(m.get("run", 1)), "qid": r["qid"],
                        "answer": r.get("answer") or {}, "usage": per})
    return out


def analyze(items, keys, answers, acts) -> dict:
    sc = scoring.score_all(items, keys, answers)
    groups = sorted({s["group"] for s in sc})
    res = {"n_scored": len(sc), "by_group": scoring.aggregate(sc), "by_combo": scoring.aggregate(sc, by="combo_type"),
           "by_module": scoring.aggregate(sc, by="module"), "items": scoring.item_discrimination(sc), "paired": {}}
    for g in groups:
        if g == "A":
            continue
        d = scoring.paired(sc, "A", g)
        res["paired"][f"{g}-A"] = {"n": len(d), "mean": (sum(d) / len(d)) if d else None,
                                   "ci95": scoring.bootstrap_ci(d), "p": scoring.sign_flip_p(d)}
    loaded = {g: {q: v["cards"] for q, v in m.items()} for g, m in acts.items()}
    res["card_effects"] = scoring.conflict_matrix(sc, {g: v for g, v in loaded.items() if g != "F"})
    res["scores"] = [{k: s[k] for k in ("group", "qid", "accuracy", "failure_modes", "trap_accuracy", "innovation_recall", "usage")} for s in sc]
    return res


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="准备作答包")
    p.add_argument("--items", required=True, help="题库文件")
    p.add_argument("--cards", required=True, help="技能卡文件")
    p.add_argument("--groups", default="A,R,F", help="分组（逗号分隔）")
    p.add_argument("--per-packet", type=int, default=7, help="每个作答包的题数")
    p.add_argument("--out", required=True, help="输出路径")
    a = sub.add_parser("analyze", help="评分与统计分析")
    a.add_argument("--items", required=True, help="题库文件")
    a.add_argument("--keys", required=True, help="答案键文件")
    a.add_argument("--packets", required=True, help="准备输出目录（manifest.json、activations.json、answers/）")
    a.add_argument("--usage", help="JSON：{作答包: {tokens, tool_calls, seconds}}")
    a.add_argument("--out", required=True, help="输出路径")
    args = ap.parse_args()
    items = json.load(open(args.items, encoding="utf-8"))
    if args.cmd == "prepare":
        r = prepare(items, args.cards, args.groups.split(","), args.per_packet, args.out)
        print(zh_json([{k: m[k] for k in ("packet", "chars")} for m in r["packets"]], ensure_ascii=False))
    else:
        keys = json.load(open(args.keys, encoding="utf-8"))
        man = json.load(open(os.path.join(args.packets, "manifest.json")))
        acts = json.load(open(os.path.join(args.packets, "activations.json")))
        usage = json.load(open(args.usage)) if args.usage else {}
        ans = collect(os.path.join(args.packets, "answers"), man, usage)
        res = analyze(items, keys, ans, acts)
        json.dump(res, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(zh_json({g: round(v["accuracy"], 4) for g, v in res["by_group"].items()}))


if __name__ == "__main__":
    main()
