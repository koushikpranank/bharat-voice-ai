"""Create local secrets once. Never prints bearer tokens or encryption material."""
import json
import secrets
from pathlib import Path

from cryptography.fernet import Fernet

root = Path(__file__).resolve().parents[1]
target = root / ".env"
if target.exists():
    raise SystemExit(".env already exists; credentials were not overwritten.")
keys = {
    secrets.token_urlsafe(32): {"tenant_id": "local", "actor_id": "local-owner", "role": "admin"},
    secrets.token_urlsafe(32): {"tenant_id": "local", "actor_id": "local-reviewer", "role": "reviewer"},
}
target.write_text("ENVIRONMENT=development\nWORKFLOW_MODE=internal\nDATABASE_URL=sqlite:///./data/bharat.db\n"
                  + f"MEDIA_KEY={Fernet.generate_key().decode()}\n"
                  + "API_KEYS='" + json.dumps(keys) + "'\n"
                  + "STT_BACKEND=unavailable\nOLLAMA_MODEL=\nTTS_WORKER_URL=\n"
                  + f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}\n"
                  + f"MINIO_ROOT_PASSWORD={secrets.token_urlsafe(32)}\n", encoding="utf-8")
(root / "data").mkdir(exist_ok=True)
print("Created ignored .env. Use its admin credential in Settings; the reviewer key is optional for reviewed APIs.")
