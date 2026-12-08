"""Offline retrieval over a normalized GetNote backup (simulates scoped knowledge-base search).

Usage: python3 -m tools.jib.bench002.local_search <normalized.jsonl> <topic_id> "<query>" [top_k]
Only records whose topic_id equals the allowed topic are searchable (default deny for the rest).
Scoring: BM25 over CJK character bigrams + lowercase latin words. Prints title + snippet.
"""
import json
import math
import re
import sys
from collections import Counter
from typing import List, Tuple

_LATIN = re.compile(r"[a-z0-9][a-z0-9\-\.]*")
_CJK = re.compile(r"[一-鿿]+")


def tokens(text: str) -> List[str]:
    t = text.lower()
    out = _LATIN.findall(t)
    for run in _CJK.findall(t):
        out += [run[i:i + 2] for i in range(len(run) - 1)] or [run]
    return out


class Index:
    def __init__(self, docs: List[Tuple[str, str]], k1: float = 1.4, b: float = 0.75):
        self.docs = docs
        self.tf = [Counter(tokens(t + "\n" + c)) for t, c in docs]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 1.0
        df = Counter()
        for c in self.tf:
            df.update(c.keys())
        n = len(docs)
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}
        self.k1, self.b = k1, b

    def search(self, query: str, top_k: int = 5) -> List[Tuple[float, int]]:
        q = set(tokens(query))
        scores = []
        for i, c in enumerate(self.tf):
            s = 0.0
            for w in q:
                f = c.get(w)
                if f:
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            if s > 0:
                scores.append((s, i))
        scores.sort(reverse=True)
        return scores[:top_k]


def load(path: str, topic_id: str) -> List[Tuple[str, str]]:
    docs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("topic_id") == topic_id and r.get("content_complete", True):
                docs.append((r.get("title") or "", r.get("content") or ""))
    return docs


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) < 3:
        print(__doc__)
        return 2
    path, topic, query = argv[0], argv[1], argv[2]
    k = int(argv[3]) if len(argv) > 3 else 5
    k = max(1, min(k, 10))
    idx = Index(load(path, topic))
    for rank, (s, i) in enumerate(idx.search(query, k), 1):
        t, c = idx.docs[i]
        print("#%d %s\n%s\n" % (rank, t.strip()[:120], c.strip()[:1500]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
