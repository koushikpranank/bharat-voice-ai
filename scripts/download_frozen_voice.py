"""Provision only the checksummed voice assets from the pinned public revision."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=Path("configs/bilingual-voice-lock.json"))
    parser.add_argument("--output", type=Path, default=Path("data/models/hima-bilingual"))
    args = parser.parse_args()
    profile = json.loads(args.lock.read_text())
    for relative, expected in profile["assets"].items():
        path = args.output / relative
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{profile['repository']}/resolve/{profile['revision']}/{relative}"
        temporary = path.with_suffix(path.suffix + ".download")
        digest = hashlib.sha256()
        with urlopen(url, timeout=120) as response, temporary.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != expected:
            temporary.unlink()
            raise SystemExit(f"Checksum failed: {relative}")
        temporary.replace(path)
    print("Frozen voice assets verified")


if __name__ == "__main__":
    main()
