"""Calibration: score original-Claude answers on the C variants (objective part only, program scoring),
two independent runs, then pick formal families. Selection never uses a single run.

EXAM2_DIR=<dir> python3 -m tools.jib.exam002.calib prepare --runs 2 --size 5
EXAM2_DIR=<dir> python3 -m tools.jib.exam002.calib score
EXAM2_DIR=<dir> python3 -m tools.jib.exam002.calib select --n 5
"""
import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import json
import os
import random
from collections import defaultdict
from statistics import mean

from .common import D, jl, objective, verify_seal, wjl
from tools.jib.zh_cli import zh_json

INSTR = """你是一名考生，正在参加一场高难度能力测试。全程中文，JSON 键名用英文。
题目文件：{batch}（jsonl，每行一道题，共 {n} 道）。逐题独立作答。
本组可用资源：无（只凭你自己的能力；不得使用任何知识库、技能卡或检索工具）。

规则（违反即作废）：
- 只允许读取本说明文件和题目文件；只允许写入答卷文件 {ans}（可在 {work} 下写计算脚本，可以用 python3 计算和验证）。
- 禁止读取任何其他文件或目录（包括 {root} 下的其他目录与其他批次文件，以及仓库 /home/user/Jason）。
- 禁止联网，禁止调用得到大脑（GetNote）工具，禁止启动子任务。工具调用总数不超过 {max_calls} 次。
- 题目可能含矛盾材料、隐藏条件、错误假设或不适用的方法。证据不足要说明；不适用的方法要指出；不要编造题目中没有的数据。

答卷：每题一行 JSON 写入 {ans}：
{{"qid":"…","numbers":{{"n1":12.5}},"choices":{{"c1":"B"}},"decisions":{{"s1":"use"}},"applies":{{"p1":true}},"text":"完整文字作答：关键推理步骤、结论"}}
- 只填写该题 answer_spec 中出现的字段；choices 只写字母；numbers 只写纯数值（按题目单位）；applies 写 true/false；decisions 用题目给定的取值。
写完用 python3 检查 {n} 行、合法 JSON、qid 不重复。最后只回复一行：完成题数和答卷路径。
"""


def prepare(runs, size, seed=2026, max_calls=40):
    """Shuffle calibration questions independently per run into batches; write batch + instruction files.
    Each run uses a different order so the same family never shares a batch context across runs."""
    qs = jl(D("pub", "calib_questions.jsonl"))
    out = []
    for r in range(1, runs + 1):
        order = qs[:]
        random.Random(seed + r).shuffle(order)
        for b in range(0, len(order), size):
            bi = b // size + 1
            bf, af = D("calib", "batch_r%d_%d.jsonl" % (r, bi)), D("calib", "ans_r%d_%d.jsonl" % (r, bi))
            work = D("calib", "work_r%d_%d" % (r, bi))
            os.makedirs(work, exist_ok=True)
            wjl(bf, order[b:b + size])
            inf = D("calib", "instr_r%d_%d.txt" % (r, bi))
            with open(inf, "w", encoding="utf-8") as f:
                f.write(INSTR.format(batch=bf, n=len(order[b:b + size]), ans=af, work=work, root=D(), max_calls=max_calls))
            out.append({"run": r, "batch": bi, "instr": inf, "afile": af, "agent": None})
    with open(D("calib", "jobs.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(zh_json({"jobs": len(out), "questions": len(qs)}))


def score():
    verify_seal("keys_C.jsonl", D("sealed", "keys_C.jsonl"))
    keys = {k["qid"]: k for k in jl(D("sealed", "keys_C.jsonl"))}
    jobs = json.load(open(D("calib", "jobs.json")))
    rows = []
    for j in jobs:
        try:
            ans = {a["qid"]: a for a in jl(j["afile"])}
        except (OSError, ValueError):
            ans = {}
        batch = jl(D("calib", "batch_r%d_%d.jsonl" % (j["run"], j["batch"])))
        for q in batch:
            k = keys[q["qid"]]
            a = ans.get(q["qid"], {})
            items = objective(k, a)
            rows.append({"qid": q["qid"], "family": k["family"], "category": k["category"],
                         "level": k["difficulty_level"], "est": k.get("difficulty_est"), "run": j["run"],
                         "obj": sum(i["earned"] for i in items), "max": sum(i["points"] for i in items),
                         "missing_answer": not a, "items": items})
    with open(D("calib", "scores.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    fam = defaultdict(list)
    for r in rows:
        fam[r["family"]].append(r["obj"] / r["max"])
    print(zh_json({"answers": len(rows), "missing": sum(r["missing_answer"] for r in rows),
                      "mean": round(mean(v for vs in fam.values() for v in vs), 3)}, ensure_ascii=False))


def select(n):
    rows = json.load(open(D("calib", "scores.json")))
    fam = defaultdict(lambda: {"runs": [], "level": None, "category": None, "est": None})
    for r in rows:
        f = fam[r["family"]]
        f["runs"].append(round(r["obj"] / r["max"], 3))
        f["level"], f["category"], f["est"] = r["level"], r["category"], r["est"]
    table = []
    for k, f in sorted(fam.items()):
        m = mean(f["runs"])
        spread = max(f["runs"]) - min(f["runs"])
        # discriminating = baseline clearly below ceiling in BOTH runs, but not hopeless
        disc = 0.2 <= m <= 0.8 and max(f["runs"]) < 0.95
        table.append({"family": k, "category": f["category"], "level": f["level"], "est": f["est"],
                      "runs": f["runs"], "mean": round(m, 3), "spread": round(spread, 3), "discriminating": disc})
    hard = sorted([t for t in table if t["discriminating"] and t["level"] == "hard"],
                  key=lambda t: (abs(t["mean"] - 0.5), t["spread"]))
    easy = [t for t in table if t["level"] == "easy" and t["mean"] >= 0.9]
    picked, cats = [], set()
    for t in hard:  # spread across categories first
        if t["category"] not in cats and len(picked) < n:
            picked.append(t)
            cats.add(t["category"])
    for t in hard:
        if t not in picked and len(picked) < n:
            picked.append(t)
    out = {"table": table, "picked_pilot": [t["family"] for t in picked],
           "degradation_controls": [t["family"] for t in easy][:2],
           "n_discriminating": sum(t["discriminating"] for t in table)}
    with open(D("calib", "selection.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(zh_json({k: v for k, v in out.items() if k != "table"}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prepare", "score", "select"], help="子命令")
    ap.add_argument("--n", type=int, default=5, help="数量")
    ap.add_argument("--runs", type=int, default=2, help="每题运行次数")
    ap.add_argument("--size", type=int, default=5, help="每批题数")
    ap.add_argument("--max-calls", type=int, default=40, help="最多调用次数")
    ns = ap.parse_args()
    if ns.cmd == "prepare":
        prepare(ns.runs, ns.size, max_calls=ns.max_calls)
    elif ns.cmd == "score":
        score()
    else:
        select(ns.n)
