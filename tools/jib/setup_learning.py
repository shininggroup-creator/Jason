"""Run scoped GetNote retrieval and stage validated cards in a private directory."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

from .card_validator import V2_LINE1, load_ids, validate_card
from .knowledge_audit import norm_title
from .learning_queue import locked, normalize_url

LIBRARIES = (
    "Jason-01 思维与认知", "Jason-02 商业与战略", "Jason-03 技术与创新",
    "Jason-04 实战与复盘", "Jason-05 学习与研究",
)
REQUIRED = ("source_check", "model", "counterexample", "test_result", "author")
REPO = Path(__file__).resolve().parents[2]


def write_private(path, value):
    """Publish a complete JSON file atomically, failing on an existing path."""
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8") as temp:
        json.dump(value, temp, ensure_ascii=False, indent=2)
        temp.write("\n")
        temp.flush()
        os.fsync(temp.fileno())
        os.link(temp.name, path)


def private_directory(path):
    path = path.resolve()
    if path.is_relative_to(REPO):
        raise ValueError("use a private directory outside the repository")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.stat().st_mode & 0o077:
        raise ValueError("private directory permissions must be 0700")
    return path


def cli(executable, *arguments):
    result = subprocess.run(
        [executable, *arguments, "-o", "json"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    reply = json.loads(result.stdout or result.stderr)
    if reply.get("success") is not True or result.returncode:
        code = reply.get("error", {}).get("code")
        label = str(code) if type(code) is int else "unknown"
        raise ValueError(f"GetNote request failed (code {label})")
    return reply.get("data")


def stage(directory, bundle, index, queue_path):
    if any(not isinstance(bundle.get(key), str) or not bundle[key].strip() for key in REQUIRED):
        raise ValueError("source verification, model, counterexample, test evidence and author are required")
    source = urlsplit(bundle["source"])
    if source.scheme not in ("http", "https") or not source.hostname or source.username:
        raise ValueError("expected a public HTTP(S) source URL without credentials")
    card = bundle["card"]
    match = V2_LINE1.fullmatch(card.strip().partition("\n")[0])
    if not match:
        raise ValueError("expected a V2 skill card")
    card_id, title, _ = match.groups()
    validation = validate_card(card, load_ids(index))
    if not validation["ok"]:
        codes = ", ".join(issue["code"] for issue in validation["errors"])
        raise ValueError(f"card validation failed ({codes})")
    inventory = index.read_text(encoding="utf-8")
    titles = re.findall(r"^\| SK-\d+ \| ([^|]+)", inventory, re.M)
    url = normalize_url(bundle["source"])
    if card_id in load_ids(index) or norm_title(title) in {
        norm_title(name.split("｜")[0]) for name in titles
    }:
        raise ValueError("duplicate skill ID or title")
    queue = json.loads(queue_path.read_text(encoding="utf-8"))
    items = queue["items"] if isinstance(queue, dict) else queue
    if any(item.get("norm_url") == url or normalize_url(item["url"]) == url for item in items):
        raise ValueError("source is already registered in the learning queue")
    path = directory / f"{card_id}.json"
    with locked(str(directory / "pending")):
        for existing in directory.glob("SK-*.json"):
            if existing.name.endswith(".review.json"):
                continue
            previous = json.loads(existing.read_text(encoding="utf-8"))
            if previous["source"] == url or previous["title_key"] == norm_title(title):
                raise ValueError("source or title is already pending")
        write_private(path, {
            **bundle, "source": url, "title_key": norm_title(title),
            "status": "pending_review", "reviewer": None,
        })


def configure(executable, apply):
    statuses = {}
    for name in LIBRARIES:
        def lookup():
            data = cli(executable, "kbs", "--scope", "DEFAULT", "--query", name, "--all")
            if (data.get("has_more") is not False or data.get("partial")
                    or (data.get("traversal") and data["traversal"].get("completed") is not True)):
                raise ValueError("library listing is incomplete")
            return [topic for topic in data["topics"] if topic["name"] == name]

        matches = lookup()
        if len(matches) > 1:
            raise ValueError("multiple libraries share a requested name")
        status = "exists" if matches else "missing"
        if not matches and apply:
            cli(executable, "kb", "create", name)
            if len(lookup()) != 1:
                raise ValueError("creation could not be verified by exact name")
            status = "created"
        statuses[name] = status
    return statuses


def share(directory, card_id, destination):
    if not re.fullmatch(r"SK-[0-9]{3,4}", card_id):
        raise ValueError("invalid card ID")
    destination = private_directory(destination)
    pending = json.loads((directory / f"{card_id}.json").read_text(encoding="utf-8"))
    decision = json.loads((directory / f"{card_id}.review.json").read_text(encoding="utf-8"))
    if decision["decision"] != "approve":
        raise ValueError("an approved review is required")
    write_private(destination / f"{card_id}.json", {
        "id": card_id, "source": pending["source"], "card": pending["card"],
        "reviewer": decision["reviewer"], "status": "approved_for_team",
    })


def review(directory, card_id, decision):
    if not re.fullmatch(r"SK-[0-9]{3,4}", card_id):
        raise ValueError("invalid card ID")
    with locked(str(directory / "pending")):
        pending = json.loads((directory / f"{card_id}.json").read_text(encoding="utf-8"))
        reviewer = decision["reviewer"].strip()
        if not reviewer or reviewer.casefold() == pending["author"].strip().casefold():
            raise ValueError("independent reviewer required")
        if decision["decision"] not in ("approve", "reject") or not decision["evidence"].strip():
            raise ValueError("explicit decision and review evidence required")
        write_private(directory / f"{card_id}.review.json", decision)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    retrieve = commands.add_parser("retrieve")
    retrieve.add_argument("--cli", default="getnote")
    retrieve.add_argument("--approved-libraries", type=Path, required=True)
    retrieve.add_argument("--library", choices=LIBRARIES, required=True)
    retrieve.add_argument("--query", required=True)
    config = commands.add_parser("configure")
    config.add_argument("--cli", default="getnote")
    config.add_argument("--apply", action="store_true")
    audit = commands.add_parser("review")
    audit.add_argument("card_id")
    audit.add_argument("decision", type=Path)
    export = commands.add_parser("share")
    export.add_argument("card_id")
    export.add_argument("destination", type=Path)
    submit = commands.add_parser("stage")
    submit.add_argument("bundle", type=Path)
    submit.add_argument("--index", type=Path, required=True)
    submit.add_argument("--queue", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        directory = private_directory(args.private_dir)
        if args.command == "retrieve":
            allowed = json.loads(args.approved_libraries.read_text(encoding="utf-8"))
            topic = allowed.get(args.library)
            if not isinstance(topic, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", topic):
                raise ValueError("an approved learning-library ID is required")
            if (directory / "retrieval.json").exists():
                raise ValueError("use a fresh private directory for the next retrieval")
            data = cli(args.cli, "search", args.query, "--kb", topic,
                       "--limit", "5", "--response-mode", "compact")
            write_private(directory / "retrieval.json", data)
        elif args.command == "configure":
            with locked(str(directory / "configure")):
                print(json.dumps(configure(args.cli, args.apply), ensure_ascii=False))
            return 0
        elif args.command == "review":
            review(directory, args.card_id, json.loads(args.decision.read_text(encoding="utf-8")))
        elif args.command == "share":
            share(directory, args.card_id, args.destination)
        else:
            stage(directory, json.loads(args.bundle.read_text(encoding="utf-8")),
                  args.index, args.queue)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, subprocess.TimeoutExpired) as exc:
        # Provider payloads and private content must stay out of the console.
        message = str(exc) if type(exc) is ValueError else type(exc).__name__
        parser.exit(1, f"JIB blocked: {message}\n")
    print("Saved in the private directory.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
