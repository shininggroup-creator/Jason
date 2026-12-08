"""Blind A/B/C/D responses and aggregate an independent review offline."""

import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from secrets import SystemRandom, token_hex

from .setup_learning import private_directory, write_private

GROUPS = {"A", "B", "C", "D"}
METRICS = ("correct", "reasoning", "business", "innovation", "execution")


def blind(rows, operator, currency):
    pairs = {(row["qid"], row["group"]) for row in rows}
    questions = {row["qid"] for row in rows}
    if not rows or len(pairs) != len(rows) or pairs != {
        (qid, group) for qid in questions for group in GROUPS
    }:
        raise ValueError("each question must have one response from each group")
    if not operator.strip() or not currency.strip():
        raise ValueError("operator and common billing currency required")
    public, key = [], {}
    for row in rows:
        cost = Decimal(str(row["cost"]))
        if not cost.is_finite() or cost < 0 or type(row["tokens"]) is not int or row["tokens"] < 0:
            raise ValueError("nonnegative measured cost and token count required")
        if not isinstance(row["answer"], str) or not row["answer"].strip():
            raise ValueError("missing answer")
        label = token_hex(12)
        public.append({"id": label, "qid": row["qid"], "answer": row["answer"]})
        key[label] = {"group": row["group"], "tokens": row["tokens"], "cost": str(cost)}
    SystemRandom().shuffle(public)
    return public, {"responses": key, "operator": operator, "currency": currency}


def score(key, review):
    reviewer = review["reviewer"].strip()
    if not reviewer or reviewer.casefold() == key["operator"].strip().casefold():
        raise ValueError("independent reviewer required")
    rows = review["scores"]
    answers = key["responses"]
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows) or ids != answers.keys():
        raise ValueError("one score per blind response is required")
    groups = {group: [] for group in sorted(GROUPS)}
    for row in rows:
        for metric in METRICS:
            maximum = 1 if metric == "correct" else 4
            if type(row[metric]) is not int or not 0 <= row[metric] <= maximum:
                raise ValueError("score outside rubric range")
        answer = answers[row["id"]]
        groups[answer["group"]].append((answer, row))
    report = {}
    for group, items in groups.items():
        count = len(items)
        report[group] = {
            "questions": count,
            **{metric: sum(row[metric] for _, row in items) / count for metric in METRICS},
            "total_tokens": sum(answer["tokens"] for answer, _ in items),
            "total_cost": str(sum(Decimal(answer["cost"]) for answer, _ in items)),
        }
    return {"currency": key["currency"], "groups": report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("blind")
    prepare.add_argument("responses", type=Path)
    prepare.add_argument("--operator", required=True)
    prepare.add_argument("--currency", required=True)
    aggregate = commands.add_parser("score")
    aggregate.add_argument("review", type=Path)
    args = parser.parse_args()
    try:
        directory = private_directory(args.private_dir)
        if args.command == "blind":
            rows = json.loads(args.responses.read_text(encoding="utf-8"))
            public, key = blind(rows, args.operator, args.currency)
            write_private(directory / "operator-key.json", key)
            write_private(directory / "blind-answers.json", public)
        else:
            key = json.loads((directory / "operator-key.json").read_text(encoding="utf-8"))
            report = score(key, json.loads(args.review.read_text(encoding="utf-8")))
            write_private(directory / "results.json", report)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, InvalidOperation):
        parser.exit(1, "Invalid input, incomplete rubric, or existing output. Inspect private files locally.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
