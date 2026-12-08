"""Reproducibility records for small research computations.

A record stores: sha256 of input data files, sha256 of code files, parameters,
random seed, the command, Python version / platform, and the sha256 (plus a short
preview) of stdout and of any output files. ``verify`` re-hashes inputs, re-runs the
command with the same seed and compares outputs.

The command is run without a shell (shlex split). The seed is passed through the
environment as JIB_SEED and PYTHONHASHSEED; the script itself must read JIB_SEED.

CLI:
  python3 -m tools.jib.research_repro record --out rec.json --data in.csv --code calc.py \\
      --params '{"alpha": 0.05}' --seed 42 --output result.json -- python3 calc.py in.csv
  python3 -m tools.jib.research_repro verify rec.json

Python API: record_callable(func, params, seed) / verify_callable(func, record).
"""

import argparse
import tools.jib.zh_cli  # noqa: F401  argparse 提示改为中文
import datetime as dt
import hashlib
import json
import os
import platform
import random
import shlex
import subprocess
import sys
from typing import Callable, List, Optional
from tools.jib.zh_cli import zh_json

PREVIEW = 2000


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_entries(paths: List[str]) -> List[dict]:
    out = []
    for p in paths or []:
        out.append({"path": p, "sha256": sha256_file(p), "size": os.path.getsize(p)})
    return out


def env_info() -> dict:
    return {"python": sys.version.split()[0], "implementation": platform.python_implementation(),
            "platform": platform.platform()}


def run_command(cmd: List[str], seed: Optional[int], cwd: Optional[str] = None, timeout: int = 600) -> dict:
    env = dict(os.environ)
    if seed is not None:
        env["JIB_SEED"] = str(seed)
        env["PYTHONHASHSEED"] = str(seed)
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    return {"returncode": p.returncode, "stdout_sha256": sha256_bytes(p.stdout),
            "stdout_preview": p.stdout[:PREVIEW].decode("utf-8", "replace"),
            "stderr_preview": p.stderr[-PREVIEW:].decode("utf-8", "replace")}


def make_record(cmd: Optional[List[str]], data: List[str], code: List[str], params: dict,
                seed: Optional[int], outputs: List[str], cwd: Optional[str] = None, note: str = "") -> dict:
    rec = {
        "schema": "jib.research_repro/1",
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "env": env_info(), "note": note,
        "data": file_entries(data), "code": file_entries(code),
        "params": params, "seed": seed, "command": cmd, "cwd": cwd,
    }
    if cmd:
        rec["run"] = run_command(cmd, seed, cwd)
    rec["outputs"] = file_entries(outputs)
    return rec


def verify_record(rec: dict, rerun: bool = True) -> dict:
    diffs = []

    def cmp_files(kind):
        for e in rec.get(kind, []):
            if not os.path.exists(e["path"]):
                diffs.append({"kind": kind, "path": e["path"], "problem": "missing"})
            elif sha256_file(e["path"]) != e["sha256"]:
                diffs.append({"kind": kind, "path": e["path"], "problem": "hash changed"})
    cmp_files("data")
    cmp_files("code")
    out = {"inputs_ok": not diffs}
    if rerun and rec.get("command"):
        run = run_command(rec["command"], rec.get("seed"), rec.get("cwd"))
        old = rec.get("run", {})
        if run["returncode"] != old.get("returncode"):
            diffs.append({"kind": "run", "problem": "returncode %s -> %s" % (old.get("returncode"), run["returncode"])})
        if run["stdout_sha256"] != old.get("stdout_sha256"):
            diffs.append({"kind": "run", "problem": "stdout differs",
                          "old_preview": old.get("stdout_preview", "")[:300],
                          "new_preview": run["stdout_preview"][:300]})
        cmp_files("outputs")
    py_now = env_info()["python"]
    env_note = None if py_now == rec.get("env", {}).get("python") else \
        "python version differs: recorded %s, now %s" % (rec.get("env", {}).get("python"), py_now)
    out.update({"reproduced": not diffs, "differences": diffs, "env_note": env_note})
    return out


# -- Python callable API --------------------------------------------------

def _canonical(result) -> bytes:
    return json.dumps(result, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")


def record_callable(func: Callable[[dict], object], params: dict, seed: Optional[int] = None,
                    data: Optional[List[str]] = None, code: Optional[List[str]] = None) -> dict:
    if seed is not None:
        random.seed(seed)
    result = func(params)
    return {"schema": "jib.research_repro/1", "env": env_info(), "params": params, "seed": seed,
            "data": file_entries(data or []), "code": file_entries(code or []),
            "callable": getattr(func, "__qualname__", repr(func)),
            "result_sha256": sha256_bytes(_canonical(result)),
            "result_preview": _canonical(result)[:PREVIEW].decode("utf-8", "replace")}


def verify_callable(func: Callable[[dict], object], rec: dict) -> dict:
    if rec.get("seed") is not None:
        random.seed(rec["seed"])
    new = sha256_bytes(_canonical(func(rec["params"])))
    base = verify_record({k: rec[k] for k in ("data", "code") if k in rec}, rerun=False)
    same = new == rec["result_sha256"]
    return {"reproduced": same and base["inputs_ok"], "result_match": same,
            "inputs_ok": base["inputs_ok"], "differences": base["differences"]}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmd = None
    if "--" in argv:
        i = argv.index("--")
        argv, cmd = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description="记录并复核可复现的计算。")
    sub = ap.add_subparsers(dest="action", required=True)
    r = sub.add_parser("record", help="运行命令并记录输入、代码和输出的哈希")
    r.add_argument("--out", required=True, help="输出路径")
    r.add_argument("--data", nargs="*", default=[], help="输入数据文件")
    r.add_argument("--code", nargs="*", default=[], help="代码文件")
    r.add_argument("--params", default="{}", help="JSON 字符串，或 @文件.json")
    r.add_argument("--seed", type=int, help="随机种子")
    r.add_argument("--output", nargs="*", default=[], help="命令产生的输出文件")
    r.add_argument("--cmd", help="命令字符串（也可以用 `-- cmd ...` 传入）")
    r.add_argument("--note", default="", help="备注")
    v = sub.add_parser("verify", help="复核")
    v.add_argument("record", help="记录文件")
    v.add_argument("--no-rerun", action="store_true", help="不重新运行，只核对哈希")
    args = ap.parse_args(argv)
    if args.action == "record":
        if args.cmd:
            cmd = shlex.split(args.cmd)
        p = args.params
        params = json.load(open(p[1:], encoding="utf-8")) if p.startswith("@") else json.loads(p)
        rec = make_record(cmd, args.data, args.code, params, args.seed, args.output, os.getcwd(), args.note)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, ensure_ascii=False, indent=2)
        print(zh_json({"written": args.out, "returncode": rec.get("run", {}).get("returncode"),
                          "stdout_sha256": rec.get("run", {}).get("stdout_sha256")}, ensure_ascii=False, indent=2))
        return 0
    with open(args.record, encoding="utf-8") as fh:
        rec = json.load(fh)
    res = verify_record(rec, rerun=not args.no_rerun)
    print(zh_json(res, ensure_ascii=False, indent=2))
    return 0 if res["reproduced"] else 1


if __name__ == "__main__":
    sys.exit(main())
