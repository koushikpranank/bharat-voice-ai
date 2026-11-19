"""Download public development baselines into ignored workspace storage."""
import argparse
import json
import os
from pathlib import Path

import httpx
import yaml

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--asr", action="store_true")
parser.add_argument("--llm", action="store_true")
args = parser.parse_args()
if args.asr:
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from huggingface_hub import snapshot_download
    model = yaml.safe_load((root / "configs/models.yaml").read_text(encoding="utf-8"))["models"]["faster_whisper"]
    target = root / "data/models" / model["local_directory"]
    snapshot_download(model["repository"], revision=model["revision"], local_dir=target,
                      allow_patterns=["model.bin", "config.json", "preprocessor_config.json", "tokenizer.json", "vocabulary.*"])
    print(f"ASR snapshot saved: {target}", flush=True)
if args.llm:
    with httpx.Client(timeout=900) as client:
        last = -1
        with client.stream("POST", "http://127.0.0.1:11434/api/pull", json={"model": "qwen3:1.7b"}) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                event = json.loads(line)
                if event.get("error"):
                    raise RuntimeError(event["error"])
                if event.get("total"):
                    pct = int(100 * event.get("completed", 0) / event["total"]) // 10 * 10
                    if pct != last:
                        print(f"LLM download: {pct}%", flush=True)
                        last = pct
        models = client.get("http://127.0.0.1:11434/api/tags").json()["models"]
        model = next(x for x in models if x["name"] == "qwen3:1.7b")
        result = {"model": model["name"], "digest": model["digest"], "size": model["size"],
                  "quality_validated": False, "commercial_review": "pending"}
        (root / "evaluations/local-llm.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
