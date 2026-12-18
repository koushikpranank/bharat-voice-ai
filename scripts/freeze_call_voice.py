"""Freeze model assets/settings and save local PCM reference recordings."""
import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from services.bilingual_voice.model import REQUIRED, REVISION, SOURCE_SHA256, BilingualVoice
from services.standard_voice.delivery import DELIVERIES


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=Path("data/models/hima-bilingual"))
    parser.add_argument("--output", type=Path, default=Path(".local/voice-reference"))
    parser.add_argument("--lock", type=Path, default=Path("configs/bilingual-voice-lock.json"))
    parser.add_argument("--voice", choices=["Srinivas", "Bhavana"], default="Srinivas")
    args = parser.parse_args()
    if args.lock.exists():
        raise SystemExit("Voice lock already exists; choose a new --lock to review a new profile")
    args.output.mkdir(parents=True, exist_ok=True)
    voice = BilingualVoice(args.model, args.voice)
    pack = json.loads(Path("evaluations/call-agent-phrases.json").read_text())
    references = []
    for item in pack:
        speech = voice._synthesize(item["text"], item["delivery"], 1.0, None)
        path = args.output / (item["id"] + ".wav")
        path.write_bytes(speech.audio)
        references.append({**item, "pcm_wav_sha256": digest(path)})
    lock = {"profile": args.voice.lower() + "-bilingual-v1", "repository": "Prahaladha/hima-tts-nano-te-ONNX",
            "revision": REVISION, "runtime_sha256": SOURCE_SHA256, "voice": args.voice,
            "seed": 1729, "sample_rate": 24000, "pace": 1.0, "tone": "original", "pause_seconds": .18,
            "assets": {name: digest(args.model / name) for name in REQUIRED},
            "deliveries": {key: asdict(value) for key, value in DELIVERIES.items()},
            "pronunciation_source_sha256": digest(Path("services/standard_voice/pronunciation.py")),
            "references": references}
    args.lock.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n")
    print(f"Saved {len(references)} reference recordings in {args.output}; lock: {args.lock}")


if __name__ == "__main__":
    main()
