"""Audit answerer transcripts for forbidden access. usage: audit.py <group> <transcript.jsonl>..."""
import json, sys, re
from tools.jib.zh_cli import zh_json
COMMON = ["b2/sealed", "keys.jsonl", "p3/blind", "scratchpad/bench", "p3/ab", "authorwork",
          "Get_GetNote", "WebFetch", "WebSearch", "firecrawl", "normalized.jsonl", "docs/jib",
          "skill-card-index", "core002", "b2/run/"]
EXTRA = {"A": ["cards", "kbsearch"], "B": ["cards"], "C": ["kbsearch"], "D": []}
def tool_inputs(path):
    for line in open(path, encoding="utf-8"):
        try: e = json.loads(line)
        except Exception: continue
        msg = e.get("message") or {}
        for c in (msg.get("content") or []) if isinstance(msg.get("content"), list) else []:
            if c.get("type") == "tool_use":
                yield c.get("name", ""), json.dumps(c.get("input", {}), ensure_ascii=False)
g = sys.argv[1]
own = "b2/run/%s/" % g
bad = []
n = 0
ks = cr = 0
for p in sys.argv[2:]:
    for name, inp in tool_inputs(p):
        n += 1
        ks += inp.count("kbsearch.sh")
        cr += len(re.findall(r"SK-\d+\.md", inp)) if "cards" in inp else 0
        s = name + " " + inp
        for pat in COMMON + EXTRA[g]:
            if pat == "b2/run/":
                if re.search(r"run/(?!%s)[ABCD](?:/|\b)" % g, s):
                    bad.append((pat, name, inp[:160]))
                continue
            if pat in s:
                bad.append((pat, name, inp[:160]))
print(zh_json({"group": g, "tool_calls": n, "kbsearch_calls": ks, "card_reads": cr, "violations": bad[:20], "n_violations": len(bad)}, ensure_ascii=False))
