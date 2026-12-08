"""Duplicate detection: exact (normalised sha256) and near (char n-gram Jaccard).

Normalisation (each step configurable via ``NormalizeOptions``):
  * nfkc         Unicode NFKC: full-width letters/digits/punctuation -> half-width
  * casefold     lower-case
  * punctuation  unify CJK/ASCII punctuation (``unify``) or drop it (``remove``) or keep
  * whitespace   remove all whitespace

Near duplicates: Jaccard similarity of character n-gram sets (default n=3) over the
normalised text, threshold configurable (default 0.8). Candidate pairs are pre-filtered
with an inverted index on rare n-grams so large corpora stay tractable.
"""

import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

_PUNCT_MAP = str.maketrans({
    "，": ",", "。": ".", "；": ";", "：": ":", "！": "!", "？": "?", "、": ",",
    "“": '"', "”": '"', "‘": "'", "’": "'", "（": "(", "）": ")", "【": "[", "】": "]",
    "《": '"', "》": '"', "「": '"', "」": '"', "—": "-", "–": "-", "－": "-", "…": "...",
    "｜": "|", "·": ".",
})
_WS = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^\w]", re.UNICODE)


@dataclass(frozen=True)
class NormalizeOptions:
    nfkc: bool = True
    casefold: bool = True
    punctuation: str = "unify"   # unify | remove | keep
    whitespace: bool = True


DEFAULT_NORM = NormalizeOptions()


def normalize_text(text: str, opts: NormalizeOptions = DEFAULT_NORM) -> str:
    t = text or ""
    if opts.nfkc:
        t = unicodedata.normalize("NFKC", t)
    if opts.casefold:
        t = t.casefold()
    if opts.punctuation == "unify":
        t = t.translate(_PUNCT_MAP)
    elif opts.punctuation == "remove":
        t = t.translate(_PUNCT_MAP)
        t = _PUNCT_RE.sub(" " if not opts.whitespace else "", t)
    elif opts.punctuation != "keep":
        raise ValueError("punctuation must be unify|remove|keep")
    if opts.whitespace:
        t = _WS.sub("", t)
    return t


def content_hash(text: str, opts: NormalizeOptions = DEFAULT_NORM) -> str:
    return hashlib.sha256(normalize_text(text, opts).encode("utf-8")).hexdigest()


def ngrams(text: str, n: int = 3) -> Set[str]:
    if len(text) < n:
        return {text} if text else set()
    return {text[i:i + n] for i in range(len(text) - n + 1)}


def jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def exact_duplicates(items: Sequence[Tuple[str, str]],
                     opts: NormalizeOptions = DEFAULT_NORM) -> List[dict]:
    """items: [(key, text)] -> [{"hash", "keys"}] for groups of size > 1. Empty texts ignored."""
    groups: Dict[str, List[str]] = defaultdict(list)
    for key, text in items:
        norm = normalize_text(text, opts)
        if norm:
            groups[hashlib.sha256(norm.encode("utf-8")).hexdigest()].append(key)
    return [{"hash": h, "keys": ks} for h, ks in sorted(groups.items()) if len(ks) > 1]


def near_duplicates(items: Sequence[Tuple[str, str]], threshold: float = 0.8, n: int = 3,
                    opts: NormalizeOptions = DEFAULT_NORM, exclude_exact: bool = True,
                    max_df: float = 0.5) -> List[dict]:
    """Pairs with n-gram Jaccard >= threshold. Exact duplicates are skipped by default."""
    if not 0 < threshold <= 1:
        raise ValueError("threshold must be in (0, 1]")
    keys = [k for k, _ in items]
    norms = [normalize_text(t, opts) for _, t in items]
    sets = [ngrams(x, n) for x in norms]
    index: Dict[str, List[int]] = defaultdict(list)
    for i, s in enumerate(sets):
        for g in s:
            index[g].append(i)
    limit = max(2, int(max_df * len(items)))
    cand: Set[Tuple[int, int]] = set()
    for g, ids in index.items():
        if len(ids) > limit:
            continue  # too common to be informative
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                cand.add((ids[a], ids[b]))
    if len(items) <= 50:  # small inputs: compare all pairs (no index blind spots)
        cand = {(i, j) for i in range(len(items)) for j in range(i + 1, len(items))}
    out = []
    for i, j in sorted(cand):
        if not norms[i] or not norms[j]:
            continue
        if exclude_exact and norms[i] == norms[j]:
            continue
        s = jaccard(sets[i], sets[j])
        if s >= threshold:
            out.append({"a": keys[i], "b": keys[j], "jaccard": round(s, 4)})
    return out
