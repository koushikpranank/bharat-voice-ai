"""Install the pinned bilingual CPU preview into ignored model storage."""
import os
from pathlib import Path

from services.bilingual_voice.model import REQUIRED, REVISION

if __name__ == "__main__":
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from huggingface_hub import snapshot_download

    root = Path(__file__).resolve().parents[1]
    target = root / "data/models/hima-bilingual"
    snapshot_download(
        "Prahaladha/hima-tts-nano-te-ONNX", revision=REVISION, local_dir=target,
        allow_patterns=[*REQUIRED, "README.md"],
    )
    print("Install services/bilingual_voice/requirements.txt in the API environment.")
    print(f"Set BILINGUAL_VOICE_MODEL_PATH to {target} and restart the API.")
