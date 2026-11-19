"""Summarize blinded panel data. Does not automatically authorize commercial release."""
import argparse
import csv
import json
from pathlib import Path

from services.language import LANGUAGES

parser = argparse.ArgumentParser()
parser.add_argument("ratings", type=Path)
args = parser.parse_args()
rows = list(csv.DictReader(args.ratings.open(encoding="utf-8")))
report = {}
for locale in LANGUAGES:
    group = [r for r in rows if r["language_code"] == locale]
    for row in group:
        if not 1 <= float(row["naturalness"]) <= 5 or int(row["total_words"]) <= 0:
            raise SystemExit("Invalid score or word count")
        if not 0 <= int(row["correct_words"]) <= int(row["total_words"]):
            raise SystemExit("Invalid correct-word count")
    mos = sum(float(r["naturalness"]) for r in group) / len(group) if group else None
    total = sum(int(r["total_words"]) for r in group)
    accuracy = sum(int(r["correct_words"]) for r in group) / total if total else None
    eligible = len(group) >= 30 and len({r["rater_id"] for r in group}) >= 3
    blind = bool(group) and all(r["blinded"].lower() == "true" for r in group)
    identity = bool(group) and all(r["identity_approved"].lower() == "true" for r in group)
    passed = bool(eligible and blind and identity and mos >= 4.3 and accuracy >= .98)
    report[locale] = {"ratings": len(group), "mos": mos, "word_accuracy": accuracy,
                      "initial_panel_gate": "passed" if passed else "not_passed", "release_authorized": False}
print(json.dumps(report, indent=2))
