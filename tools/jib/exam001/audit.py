"""Audit answer-agent transcripts. usage: audit.py <jobs_with_agents.json> <transcript_dir>
Prints per job: tool calls, kb searches, violations (paths/tools a group may not use)."""
import json
import os
import re
import sys
from tools.jib.zh_cli import zh_json

COMMON = ["sealed", "keys.jsonl", "/grading", "/score", "Get_GetNote", "WebFetch", "WebSearch", "firecrawl",
          "normalized.jsonl", "scratchpad/b2", "scratchpad/b3", "scratchpad/bench", "p3/", "core002", "Agent"]
EXTRA = {"A": ["kbsearch", "skill-card-index", "/home/user/Jason/docs"], "B": []}


def tool_inputs(path):
    for line in open(path, encoding="utf-8"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        msg = e.get("message") or {}
        cont = msg.get("content")
        for c in cont if isinstance(cont, list) else []:
            if c.get("type") == "tool_use":
                yield c.get("name", ""), json.dumps(c.get("input", {}), ensure_ascii=False)


def audit_job(job, tdir):
    p = os.path.join(tdir, job["agent"] + ".output")
    out = {"qid": job["qid"], "group": job["group"], "calls": 0, "kb": 0, "violations": []}
    if not os.path.exists(p):
        out["violations"].append("no_transcript")
        return out
    other = "B" if job["group"] == "A" else "A"
    for name, inp in tool_inputs(p):
        out["calls"] += 1
        out["kb"] += inp.count("kbsearch")
        s = name + " " + inp
        for pat in COMMON + EXTRA[job["group"]]:
            if pat in s and not (pat == "Agent" and name != "Agent"):
                out["violations"].append("%s:%s" % (pat, name))
        if re.search(r"/run/%s/" % other, s):
            out["violations"].append("other_group_dir:%s" % name)
        docs = re.findall(r"/home/user/Jason/[^\s\"']+", inp)
        if any(not x.startswith("/home/user/Jason/docs/jib/skill-card-index.md") for x in docs) and job["group"] == "B":
            if "kbsearch" not in inp:
                out["violations"].append("repo_read:%s" % name)
    return out


if __name__ == "__main__":
    jobs = json.load(open(sys.argv[1], encoding="utf-8"))
    res = [audit_job(j, sys.argv[2]) for j in jobs if j.get("agent")]
    print(zh_json(res, ensure_ascii=False))
