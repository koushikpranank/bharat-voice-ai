"""Serve only the local pinned reference model; keep keys off process arguments."""
import json
import os
from pathlib import Path

from apps.api.settings import Settings
from services.f5_worker.model import REVISION

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    receipt = json.loads((root/"data/models/f5-openbible-telugu/bharat-source.json").read_text(encoding="utf-8"))
    if receipt.get("revision") != REVISION:
        raise SystemExit("Verify the pinned model with scripts/setup_local_clone.py first")
    settings = Settings()
    os.environ["WORKER_API_KEY"] = settings.tts_worker_key
    os.environ["BHARAT_CLONE_DEVICE"] = settings.tts_worker_device
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["WANDB_MODE"] = "disabled"
    import uvicorn
    uvicorn.run("services.f5_worker.main:app",host="127.0.0.1",port=8001,access_log=False)
