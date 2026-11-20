"""Install one public CPU Telugu voice, test it locally, and configure this project."""
import argparse
import hashlib
import importlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
import numpy as np
import soundfile as sf
import yaml
from dotenv import set_key

root = Path(__file__).resolve().parents[1]


def download(client, url, target):
    if target.exists():
        print(f"Already downloaded: {target.name}", flush=True)
        return
    head = client.head(url, follow_redirects=False)
    if head.status_code >= 400:
        head.raise_for_status()
    expected_hash = head.headers.get("x-linked-etag", "").strip('"')
    digest, total = hashlib.sha256(), 0
    temporary = target.with_suffix(target.suffix + ".part")
    with client.stream("GET", url) as response:
        response.raise_for_status()
        with temporary.open("wb") as output:
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > 128 * 1024 * 1024:
                    raise RuntimeError("Unexpectedly large voice file")
                digest.update(chunk)
                output.write(chunk)
    if re.fullmatch(r"[a-f0-9]{64}", expected_hash) and digest.hexdigest() != expected_hash:
        raise RuntimeError("Voice download checksum mismatch; the incomplete file was not installed")
    temporary.replace(target)
    print(f"Downloaded {target.name}: {total / 1024 / 1024:.1f} MB", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restart-api", action="store_true", help="Restart only this project's local API after setup")
    parser.add_argument("--add-only", action="store_true", help="Add this option without changing the default voice")
    parser.add_argument("--voice", choices=["padmavathi", "venkatesh"], default="padmavathi",
                        help="Choose the original or lower-register standard Telugu voice")
    args = parser.parse_args()
    if not (root / ".env").exists():
        raise SystemExit("Run scripts/bootstrap.py first")
    if importlib.util.find_spec("piper") is None:
        bundled_uv = root / ".tools/uv-bootstrap/bin/uv.exe"
        uv = str(bundled_uv) if bundled_uv.exists() else shutil.which("uv")
        if not uv:
            raise SystemExit("Install uv, then rerun setup; no global Python environment will be modified")
        subprocess.run([uv, "pip", "install", "--python", sys.executable, "-r",
                        str(root / "services/standard_voice/requirements.txt")], check=True)
        importlib.invalidate_caches()
    key = "standard_telugu_lower" if args.voice == "venkatesh" else "standard_telugu"
    model = yaml.safe_load((root / "configs/models.yaml").read_text(encoding="utf-8"))["models"][key]
    target = root / "data/models/piper-te"
    target.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=120) as client:
        for filename in (model["filename"], model["filename"] + ".json", "MODEL_CARD"):
            url = f'https://huggingface.co/{model["repository"]}/resolve/{model["revision"]}/{model["directory"]}/{filename}'
            destination = f"MODEL_CARD.{args.voice}.md" if filename == "MODEL_CARD" else filename
            download(client, url, target / destination)
    path = target / model["filename"]
    config = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
    if config.get("espeak", {}).get("voice") != "te":
        raise SystemExit("Downloaded voice configuration is not Telugu")
    import wave

    from piper import PiperVoice
    smoke = root / ".local/standard-telugu-smoke.wav"
    smoke.parent.mkdir(exist_ok=True)
    voice = PiperVoice.load(str(path), use_cuda=False)
    with wave.open(str(smoke), "wb") as output:
        voice.synthesize_wav("నమస్కారం, ఇది తెలుగు స్వరం.", output)
    samples, rate = sf.read(smoke)
    if not len(samples) or not np.isfinite(samples).all() or abs(samples).max() < 0.00001:
        raise SystemExit("Speech smoke check failed; configuration was not enabled")
    field = "STANDARD_MALE_VOICE_MODEL_PATH" if args.voice == "venkatesh" else "STANDARD_FEMALE_VOICE_MODEL_PATH"
    set_key(str(root / ".env"), field, str(path))
    if not args.add_only:
        set_key(str(root / ".env"), "STANDARD_VOICE_MODEL_PATH", str(path))
    print(f"Standard Telugu voice installed. Local audio check: {len(samples) / rate:.1f} seconds at {rate} Hz.")
    print(f"Voice: {args.voice.title()} (standard voice, not your recorded voice). Audio and text stay local.")
    if args.restart_api:
        if sys.platform != "win32":
            raise SystemExit("Setup completed. Restart the API with your platform's service manager.")
        subprocess.run(["powershell.exe", "-NoProfile", "-File", str(root / "scripts/restart_api.ps1")], check=True)
    else:
        print("Restart the API, refresh Settings, then use Playground > Standard Telugu voice.")


if __name__ == "__main__":
    main()
