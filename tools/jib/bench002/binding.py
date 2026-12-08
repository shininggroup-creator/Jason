"""Certification binding + regression registry.

binding = {model, model_version, inference_config, kb_version, skill_version, gateway_version,
           standard_version}. ``fingerprint`` hashes each component. When any component changes
relative to the last *valid* binding, ``required_regression`` says which groups/levels must be
re-tested. A failed regression marks the new binding pending_review and keeps the previous valid one.
"""
import hashlib
import json
import os
from typing import Dict, List, Optional

COMPONENTS = ("model", "model_version", "inference_config", "kb_version", "skill_version",
              "gateway_version", "standard_version")

# component -> (groups affected, levels affected, rescoring_only)
IMPACT = {
    "model": ("ABCDE", ("L1", "L2", "L3", "L4"), False),
    "model_version": ("ABCDE", ("L1", "L2", "L3", "L4"), False),
    "inference_config": ("ABCDE", ("L1", "L2", "L3", "L4"), False),
    "kb_version": ("BD", ("L1", "L2", "L3", "L4"), False),
    "gateway_version": ("BD", ("L1", "L2", "L3", "L4"), False),
    "skill_version": ("CD", ("L1", "L2", "L3", "L4"), False),
    "standard_version": ("ABCDE", ("L1", "L2", "L3", "L4"), True),
}


def _h(v) -> str:
    return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def fingerprint(binding: dict) -> Dict[str, str]:
    missing = [c for c in COMPONENTS if c not in binding]
    if missing:
        raise ValueError("认证绑定缺少字段：%s" % missing)
    return {c: _h(binding[c]) for c in COMPONENTS}


def files_version(paths: List[str]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(os.path.basename(p).encode())
        with open(p, "rb") as f:
            h.update(f.read())
    return h.hexdigest()[:16]


def diff(old: Optional[dict], new: dict) -> List[str]:
    if not old:
        return list(COMPONENTS)
    fo, fn = fingerprint(old), fingerprint(new)
    return [c for c in COMPONENTS if fo[c] != fn[c]]


def required_regression(changed: List[str]) -> dict:
    groups, levels, rescoring_only = set(), set(), True
    for c in changed:
        g, lv, ro = IMPACT[c]
        groups |= set(g)
        levels |= set(lv)
        rescoring_only = rescoring_only and ro
    return {"changed": changed, "groups": sorted(groups), "levels": sorted(levels),
            "rescoring_only": bool(changed) and rescoring_only}


class Registry:
    """JSON file: {"entries": [{"id", "binding", "status": valid|pending_review|superseded, "note"}]}"""

    def __init__(self, path: str):
        self.path = path
        self.data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"entries": []}

    def last_valid(self) -> Optional[dict]:
        for e in reversed(self.data["entries"]):
            if e["status"] == "valid":
                return e
        return None

    def check(self, binding: dict) -> dict:
        lv = self.last_valid()
        changed = diff(lv["binding"] if lv else None, binding)
        return required_regression(changed) if changed else {"changed": [], "groups": [], "levels": [],
                                                              "rescoring_only": False}

    def record(self, binding: dict, passed: bool, note: str = "") -> dict:
        entry = {"id": "B%03d" % (len(self.data["entries"]) + 1), "binding": binding,
                 "fingerprint": fingerprint(binding),
                 "status": "valid" if passed else "pending_review", "note": note}
        if passed:
            for e in self.data["entries"]:
                if e["status"] == "valid":
                    e["status"] = "superseded"
        self.data["entries"].append(entry)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        return entry
