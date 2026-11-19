"""Enable downloaded local baselines without exposing or replacing secrets."""
import json
from pathlib import Path

import yaml
from dotenv import set_key

root = Path(__file__).resolve().parents[1]
env = root / ".env"
if not env.exists():
    raise SystemExit("Run scripts/bootstrap.py first")
asr = yaml.safe_load((root / "configs/models.yaml").read_text(encoding="utf-8"))["models"]["faster_whisper"]
snapshot = root / "data/models" / asr["local_directory"]
if not (snapshot / "model.bin").exists():
    raise SystemExit("Run scripts/setup_models.py --asr first")
manifest = root / "evaluations/local-llm.json"
if not manifest.exists():
    raise SystemExit("Run scripts/setup_models.py --llm first")
model = json.loads(manifest.read_text())
for name, value in {"STT_BACKEND": "faster-whisper", "WHISPER_MODEL_PATH": str(snapshot),
                    "OLLAMA_MODEL": model["model"], "OLLAMA_EXPECTED_DIGEST": model["digest"]}.items():
    set_key(str(env), name, value)
print("Enabled pinned local ASR and LLM. Restart the API. TTS remains explicitly unconfigured.")
