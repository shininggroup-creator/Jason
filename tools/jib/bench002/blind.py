"""Blinding: strip group-revealing traces, shuffle, assign anonymous ids, seal the mapping."""
import hashlib
import json
import random
import re
from typing import Dict, List, Tuple

# Phrases that reveal the condition (retrieval / skill use). Extend as observed.
REVEAL_PATTERNS = [
    r"SK-(?:JHS-)?\d{1,4}",
    r"(?:根据|依据|参考|按照|检索到?的?|查到的?)(?:知识库|技能卡|卡片|Skill|得到大脑|笔记)",
    r"(?:知识库|技能卡|得到大脑|Skill)(?:中|里|显示|提到|记载)",
    r"\[(?:检索|retrieval|search)[^\]]*\]",
    r"(?i)according to (?:the )?(?:knowledge base|skill card|retrieved)",
]
_REVEAL = [re.compile(p) for p in REVEAL_PATTERNS]


def strip_traces(text: str) -> Tuple[str, int]:
    n = 0
    for rx in _REVEAL:
        text, k = rx.subn("[已去标识]", text)
        n += k
    return text, n


def _anon_id(seed: str, qid: str, i: int) -> str:
    return "X" + hashlib.sha256(("%s|%s|%d" % (seed, qid, i)).encode()).hexdigest()[:10]


def blind_answers(answers: List[dict], seed: str) -> Tuple[List[dict], Dict[str, dict]]:
    """Return (blinded answers for graders, sealed mapping anon_id -> {group, run, qid}).

    Graders get only qid, anon_id and de-identified content; group/run/usage are removed.
    Order is shuffled per qid with a seeded RNG so the run is reproducible.
    """
    by_q: Dict[str, List[dict]] = {}
    for a in answers:
        by_q.setdefault(a["qid"], []).append(a)
    rng = random.Random(seed)
    blinded, mapping = [], {}
    for qid in sorted(by_q):
        rows = by_q[qid][:]
        rng.shuffle(rows)
        for i, a in enumerate(rows):
            aid = _anon_id(seed, qid, i)
            text, n = strip_traces(a.get("text", "") or "")
            b = {"qid": qid, "anon_id": aid, "text": text}
            for f in ("decisions", "numbers", "choices", "refuse"):
                if f in a:
                    b[f] = a[f]
            blinded.append(b)
            mapping[aid] = {"qid": qid, "group": a["group"], "run": a.get("run", 1), "redactions": n}
    return blinded, mapping


def seal(mapping: Dict[str, dict], path: str) -> str:
    raw = json.dumps(mapping, ensure_ascii=False, sort_keys=True).encode()
    with open(path, "wb") as f:
        f.write(raw)
    return hashlib.sha256(raw).hexdigest()


def unseal(path: str, expected_sha256: str) -> Dict[str, dict]:
    raw = open(path, "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != expected_sha256:
        raise ValueError("sealed mapping hash mismatch: %s != %s" % (got, expected_sha256))
    return json.loads(raw)


def leak_check(blinded: List[dict]) -> List[str]:
    """Report anon_ids whose text still matches a reveal pattern (should be empty)."""
    bad = []
    for b in blinded:
        if any(rx.search(b.get("text", "")) for rx in _REVEAL):
            bad.append(b["anon_id"])
    return bad
