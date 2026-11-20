"""Collect a bounded public multilingual seed into the central research store."""
import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.corpus import ROOT, fetch_openslr, registry, split_records  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data/research")
    parser.add_argument("--datasets", nargs="+", default=["openslr66", "openslr79", "openslr63", "openslr65"])
    parser.add_argument("--speakers-per-archive", type=int, default=3)
    parser.add_argument("--clips-per-speaker", type=int, default=5)
    parser.add_argument("--budget-mb-per-dataset", type=int, default=48)
    parser.add_argument("--sample-rate", type=int, choices=[16000,24000], default=16000)
    parser.add_argument("--max-seconds", type=float, default=6)
    parser.add_argument("--workers", type=int, choices=[1,2,3,4], default=1)
    args = parser.parse_args()
    entries = {e["id"]: e for e in registry()["datasets"]}
    if not 2 <= args.speakers_per_archive <= 20 or not 2 <= args.clips_per_speaker <= 100:
        raise SystemExit("Use 2–20 speaker groups per archive and 2–100 clips per speaker")
    if not 1 <= args.max_seconds <= 30 or not 8 <= args.budget_mb_per_dataset <= 4096:
        raise SystemExit("Use 1–30 second clips and an explicit 8–4096 MB per-dataset transfer budget")
    args.output.mkdir(parents=True, exist_ok=True)
    rows, transferred = [], 0
    selected = []
    for name in args.datasets:
        entry = entries.get(name)
        if not entry or entry["role"] != "primary_tts_seed" or entry["access"] != "public":
            raise SystemExit(f"{name} is not an available public seed adapter; no access conditions are bypassed")
        selected.append(entry)
    if len(set(args.datasets)) != len(args.datasets):
        raise SystemExit("Select each dataset only once")
    def fetch(entry):
        return fetch_openslr(entry, args.output, args.speakers_per_archive, args.clips_per_speaker,
                              args.budget_mb_per_dataset,args.sample_rate,args.max_seconds)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for subset, size in pool.map(fetch, selected):
            rows.extend(subset)
            transferred += size
    splits = split_records(rows)
    manifests = args.output / "manifests"
    manifests.mkdir(exist_ok=True)
    for name, values in splits.items():
        portable = [{**r, "audio_path": Path(r["audio_path"]).resolve().relative_to(args.output.resolve()).as_posix()} for r in values]
        (manifests / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in portable), encoding="utf-8")
    summary = {"kind": "bounded_real_speech_research_seed", "downloaded_archive_bytes": transferred,
               "dataset_ids": args.datasets, "language_counts": dict(Counter(r["language_code"] for r in rows)),
               "audio_seconds": round(sum(r["duration_s"] for r in rows), 2),
               "speaker_groups": len({r["speaker_id"] for r in rows}),
               "splits": {k: len(v) for k, v in splits.items()},
               "excluded_for_leakage_or_duplicates": len(rows)-sum(map(len,splits.values())),
               "untrained_target_languages": [language for language in registry()["languages"] if language not in {r["language_code"] for r in rows}],
               "quality_validated": False, "cross_corpus_person_linkage_verified": False}
    (args.output / "data-summary.json").write_text(json.dumps(summary, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
