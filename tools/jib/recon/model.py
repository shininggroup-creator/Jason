"""Source registry, evidence unique ids, duplicate-source detection, independence groups.

A case is a plain dict (JSON file):
{
  "question": str, "decision": str, "as_of": "YYYY-MM-DD",
  "budget": {"max_steps": int, "max_sources": int, "saturation_steps": int},
  "sources":   [{"id"?, "title", "publisher", "url", "published", "type", "reliability", "cites": [...], "text"}],
  "evidence":  [{"id"?, "source", "claim", "kind"?, "date"?, "subject"?, "value"?, "unit"?,
                 "volatility"?, "credibility"?, "supports": [H..], "contradicts": [H..]}],
  "hypotheses": [{"id", "text"}],
  "conclusions": [{"id", "text", "confidence", "evidence": [EV..]}],
  "contradictions": [{"id", "evidence": [EV..], "status": "open|resolved", "resolution"}],
  "log": [{"step", "action", "new_evidence": [EV..], "conclusion_changed": bool}],
  "predictions": [{"id", "text", "p", "outcome"?}]
}
"""
from __future__ import annotations

import hashlib
import re
from typing import Dict, List
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from tools.jib.core.dedup import jaccard, ngrams, normalize_text

TRACKING = re.compile(r"^(utm_|fbclid|gclid|mc_|ref$|spm$|from$|share)", re.I)
RELIABILITY = "ABCDEF"     # Admiralty source reliability, A best, F cannot judge
CREDIBILITY = "123456"     # Admiralty information credibility, 1 confirmed, 6 cannot judge


def canonical_url(url: str) -> str:
    if not url:
        return ""
    p = urlsplit(url.strip())
    host = (p.hostname or "").lower()
    host = re.sub(r"^(www\.|m\.|amp\.)", "", host)
    path = re.sub(r"/(amp|index\.html?)?/?$", "", p.path) or "/"
    q = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not TRACKING.match(k)))
    return urlunsplit(("https", host, path, q, ""))


def _h(*parts: str, n: int = 8) -> str:
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:n]


def source_uid(src: dict) -> str:
    cu = canonical_url(src.get("url", ""))
    if cu:
        return "SRC-" + _h(cu)
    return "SRC-" + _h(normalize_text(src.get("publisher", "")), normalize_text(src.get("title", "")),
                       src.get("published", ""))


def evidence_uid(ev: dict) -> str:
    return "EV-" + _h(ev.get("source", ""), normalize_text(ev.get("claim", "")))


def register(case: dict) -> Dict[str, str]:
    """Assign stable ids; returns {old_or_index: new_id} for sources. Idempotent.
    Source references in evidence/cites are rewritten when they used a pre-registration id."""
    remap: Dict[str, str] = {}
    for i, s in enumerate(case.get("sources", [])):
        old = s.get("id") or f"#{i}"
        if not s.get("id", "").startswith("SRC-"):
            s["local_id"] = s.get("id")
            s["id"] = source_uid(s)
        remap[old] = s["id"]
    for s in case.get("sources", []):
        s["cites"] = [remap.get(c, c) for c in s.get("cites", [])]
    seen = set()
    ev_map: Dict[str, str] = {}
    for e in case.get("evidence", []):
        e["source"] = remap.get(e.get("source"), e.get("source"))
        if not str(e.get("id", "")).startswith("EV-"):
            if e.get("id"):
                e["local_id"] = e["id"]
            e["id"] = evidence_uid(e)
        if e.get("local_id"):
            ev_map.setdefault(e["local_id"], e["id"])
        if e["id"] in seen:
            e["duplicate_of"] = e["id"]
        seen.add(e["id"])
    # rewrite references made with pre-registration evidence ids
    for c in case.get("conclusions", []):
        c["evidence"] = [ev_map.get(x, x) for x in c.get("evidence", [])]
    for st in case.get("log", []):
        st["new_evidence"] = [ev_map.get(x, x) for x in st.get("new_evidence", [])]
    for cx in case.get("contradictions", []):
        for k in ("evidence", "for", "against"):
            if k in cx:
                cx[k] = sorted(ev_map.get(x, x) for x in cx[k])
    return remap


RELAY = re.compile(r"据(该)?公司(称|介绍|表示)|公司(声明|表示|宣布|称)|新闻稿|通稿|官方介绍|press release|the company said|"
                   r"according to the company|said in a statement|company announced", re.I)
SUBJECT_FAMILY = ("subject", "subject_relay")


def source_origin(src: dict, case: dict) -> str:
    """'subject' = published by the entity under investigation; 'subject_relay' = another outlet relaying the
    subject's own statement; 'interested' = party with a stake (explicit only); '' = no origin signal.
    Explicit src['origin'] wins. Subject names come from case['subject_names']."""
    if src.get("origin"):
        return src["origin"]
    names = [n.lower() for n in case.get("subject_names", []) if n]
    pub = (src.get("publisher", "") + " " + src.get("title", "")).lower()
    if names and any(n in pub for n in names):
        return "subject"
    text = src.get("text", "")
    if RELAY.search(text) and (not names or any(n in text.lower() for n in names)):
        return "subject_relay"
    return ""


class _UF:
    def __init__(self, items):
        self.p = {x: x for x in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def duplicate_sources(case: dict, text_threshold: float = 0.6) -> List[dict]:
    """Pairs of sources that are not independent: same canonical url, near-identical text
    (syndication / copy), or an explicit citation link."""
    srcs = case.get("sources", [])
    out = []
    cu = {s["id"]: canonical_url(s.get("url", "")) for s in srcs}
    grams = {s["id"]: ngrams(normalize_text(s.get("text", ""))) for s in srcs if len(s.get("text", "")) >= 40}
    for i, a in enumerate(srcs):
        for b in srcs[i + 1:]:
            ia, ib = a["id"], b["id"]
            if cu[ia] and cu[ia] == cu[ib]:
                out.append({"a": ia, "b": ib, "reason": "同一网址"})
                continue
            if ia in grams and ib in grams:
                j = jaccard(grams[ia], grams[ib])
                if j >= text_threshold:
                    out.append({"a": ia, "b": ib, "reason": f"正文高度相似({j:.2f})"})
                    continue
            if ib in a.get("cites", []) or ia in b.get("cites", []):
                out.append({"a": ia, "b": ib, "reason": "引用关系"})
    fam = [s["id"] for s in srcs if source_origin(s, case) in SUBJECT_FAMILY]
    paired = {(d["a"], d["b"]) for d in out}
    for x in fam[1:]:
        if (fam[0], x) not in paired:
            out.append({"a": fam[0], "b": x, "reason": "同出自调查对象（自述或转述其声明）"})
    return out


def subject_family(case: dict) -> List[str]:
    return [s["id"] for s in case.get("sources", []) if source_origin(s, case) in SUBJECT_FAMILY]


def independence_groups(case: dict, text_threshold: float = 0.6) -> Dict[str, str]:
    """Map source id -> origin group id. Sources in one group count as ONE independent source."""
    ids = [s["id"] for s in case.get("sources", [])]
    uf = _UF(ids)
    for d in duplicate_sources(case, text_threshold):
        uf.union(d["a"], d["b"])
    for s in case.get("sources", []):
        for c in s.get("cites", []):
            if c in uf.p:
                uf.union(s["id"], c)
    roots = {}
    out = {}
    for i in ids:
        r = uf.find(i)
        roots.setdefault(r, f"G{len(roots) + 1}")
        out[i] = roots[r]
    return out


def independent_support(case: dict, evidence_ids: List[str], groups: Dict[str, str] = None) -> int:
    groups = groups or independence_groups(case)
    by = {e["id"]: e for e in case.get("evidence", [])}
    return len({groups.get(by[e]["source"], by[e]["source"]) for e in evidence_ids if e in by})
