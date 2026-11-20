"""Read-only model research status; no browser endpoint starts an expensive training job."""
import json
from pathlib import Path

import yaml
from fastapi import APIRouter, Depends, HTTPException, Request

from apps.api.security import authenticate, require_role

router = APIRouter(prefix="/v1/research")
ROOT = Path(__file__).resolve().parents[2]
LANGUAGES = ["te-IN", "kn-IN", "ml-IN", "hi-IN", "ta-IN"]


def read_json(path):
    try:
        if path.stat().st_size > 1024*1024:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@router.get("/status")
def research_status(request: Request, principal=Depends(authenticate)):
    require_role(principal, "admin")
    settings = request.app.state.settings
    if principal.tenant_id != settings.research_tenant_id:
        raise HTTPException(403, "Model lab belongs to a different research workspace")
    datasets = yaml.safe_load((ROOT/"research/datasets.yaml").read_text(encoding="utf-8"))["datasets"]
    root = settings.research_root
    data = read_json(root/"data-summary.json")
    runs = []
    if (root/"runs").is_dir():
        for path in sorted((root/"runs").glob("*/run.json"), key=lambda p:p.stat().st_mtime, reverse=True)[:10]:
            record = read_json(path)
            if record:
                allowed = {k:record.get(k) for k in ["name", "initialization", "parameter_count", "device", "status",
                    "steps_completed", "last_train_loss", "initial_train_loss", "validation_flow_loss", "language_counts",
                    "untrained_languages", "quality_status", "elapsed_seconds", "total_elapsed_seconds"]}
                allowed["feature_kind"] = record.get("feature_kind", "legacy_htk_power")
                allowed["sampling"] = record.get("sampling", "uniform_utterance")
                runs.append({"id": path.parent.name, **allowed})
    vocoder_check = read_json(root/"neural-vocoder-check.json")
    return {"datasets": datasets, "data": data, "runs": runs,
            "vocoder_check": {key:vocoder_check.get(key) for key in ["kind","model","sample_rate","finite_audio","human_quality_validated"]} if vocoder_check else None,
            "cross_language_pairs": [{"reference": a, "output": b, "status": "unvalidated"}
                                      for a in LANGUAGES for b in LANGUAGES if a != b],
            "scratch_deployment_ready": False,
            "comparison_worker": {"backend": settings.tts_worker_backend,
                "configured": bool(settings.tts_worker_url and settings.tts_worker_key),
                "cross_language_experiment_enabled": settings.enable_experimental_cross_language}}
