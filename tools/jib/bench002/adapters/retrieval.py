"""Retrievers for group B/D and the reference provider for group E."""
import json
import os
from typing import Dict, List, Optional

from .. import isolation
from ..local_search import Index, load
from .common import AdapterError


class GatewayRetriever:
    """retriever(query, limit) via core RetrievalGateway (formal mode, whitelisted topics only)."""

    def __init__(self, gateway, topic_ids, log: Optional[List] = None):
        if not topic_ids:
            raise AdapterError("必须指定知识库 ID（topic_ids_required）")
        self.gw, self.topics, self.log = gateway, topic_ids, log if log is not None else []

    def __call__(self, query: str, limit: int = 5) -> List[dict]:
        res = self.gw.search(query, topic_id=self.topics, limit=limit)
        docs = [{"id": str(it.get("note_id")), "title": it.get("title") or "", "content": it.get("content") or ""}
                for it in res.accepted[:limit]]
        self.log.append({"query": query, "returned": [d["id"] for d in docs], "rejected": len(res.rejected)})
        return docs


class LocalRetriever:
    """Offline BM25 over a normalised backup (jsonl with topic_id/title/content)."""

    def __init__(self, backup_path: str, topic_id: str, log: Optional[List] = None):
        docs = load(backup_path, topic_id)
        if not docs:
            raise AdapterError("备份范围为空（empty_backup_scope）")
        self.docs, self.index, self.log = docs, Index(docs), log if log is not None else []

    def __call__(self, query: str, limit: int = 5) -> List[dict]:
        out = [{"id": "doc%d" % i, "title": self.docs[i][0], "content": self.docs[i][1]}
               for _, i in self.index.search(query, limit)]
        self.log.append({"query": query, "returned": [d["id"] for d in out]})
        return out


class DirReferenceProvider:
    """references(card) -> general material for group E, read from <dir>/<card>/*.md|txt.
    Every document is leak-scanned against the keys first; a hit refuses that document."""

    def __init__(self, ref_dir: str, keys: List[dict], n: int = 6, threshold: float = 0.3):
        self.dir, self.keys, self.n, self.th = ref_dir, keys, n, threshold
        self.refused: List[dict] = []
        self._cache: Dict[str, List[dict]] = {}

    def __call__(self, card: str) -> List[dict]:
        if card in self._cache:
            return self._cache[card]
        d = os.path.join(self.dir, card)
        docs = []
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                if fn.endswith((".md", ".txt")):
                    with open(os.path.join(d, fn), encoding="utf-8") as f:
                        docs.append({"id": "%s/%s" % (card, fn), "title": fn, "content": f.read()})
        hits = isolation.scan_corpus_for_leaks(docs, self.keys, n=self.n, threshold=self.th)
        bad = {h["doc"] for h in hits}
        self.refused += [h for h in hits]
        self._cache[card] = [x for x in docs if x["id"] not in bad]
        return self._cache[card]


def load_skills(skill_dir: str) -> Dict[str, str]:
    """{card_id: text} from <dir>/SK-xxx.md (local copies; formal cards are never modified)."""
    out = {}
    for fn in sorted(os.listdir(skill_dir)):
        if fn.endswith(".md"):
            with open(os.path.join(skill_dir, fn), encoding="utf-8") as f:
                out[fn[:-3]] = f.read()
    return out


def load_jsonl(path: str) -> List[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]
