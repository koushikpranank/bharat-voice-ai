import unicodedata

import numpy as np

from services.language import LANGUAGES


def distance(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for i, token in enumerate(reference, 1):
        row = [i]
        for j, other in enumerate(hypothesis, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (token != other)))
        previous = row
    return previous[-1]


def error_counts(expected, actual):
    expected, actual = (unicodedata.normalize("NFC", x).strip() for x in (expected, actual))
    return {"word_errors": distance(expected.split(), actual.split()), "reference_words": len(expected.split()),
            "character_errors": distance(expected, actual), "reference_characters": len(expected)}


def summarize(results):
    report = {}
    for locale in LANGUAGES:
        cases = [r for r in results if r["language_code"] == locale]
        success = [r for r in cases if r["status"] == "ok"]
        elapsed = [r["elapsed_ms"] for r in success]
        counts = {key: sum(r.get(key, 0) for r in success) for key in
                  ["word_errors", "reference_words", "character_errors", "reference_characters"]}
        report[locale] = {"cases": len(cases), "passed": len(success), "failed": len(cases) - len(success),
            "latency_ms": {"p50": float(np.percentile(elapsed, 50)), "p95": float(np.percentile(elapsed, 95))}
                if elapsed else None,
            "wer": counts["word_errors"] / counts["reference_words"] if counts["reference_words"] else None,
            "cer": counts["character_errors"] / counts["reference_characters"] if counts["reference_characters"] else None,
            "release_status": "evidence_pending"}
    return report
