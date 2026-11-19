"""Fetch public candidate metadata; never downloads weights or approves rights."""
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml

root = Path(__file__).resolve().parents[1]
registry = yaml.safe_load((root / "configs/models.yaml").read_text())
results = []
for name, model in registry["models"].items():
    try:
        response = httpx.get(f"https://huggingface.co/api/models/{model['repository']}", timeout=30)
        response.raise_for_status()
        info = response.json()
        results.append({"name": name, "repository": model["repository"], "revision": info.get("sha"),
                        "gated": info.get("gated"), "license_reported": info.get("cardData", {}).get("license"),
                        "rights_review": "pending", "benchmarked": False})
    except httpx.HTTPError as exc:
        results.append({"name": name, "status": "metadata_unavailable", "error": type(exc).__name__})
output = {"checked_at": datetime.now(timezone.utc).isoformat(), "models": results}
(root / "evaluations/model-inventory.json").write_text(json.dumps(output, indent=2) + "\n")
print(json.dumps(output, indent=2))
