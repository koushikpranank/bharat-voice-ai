"""Download only the pinned public generator and its source, not multi-GB training optimizer files."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.vocoder import MODEL_ID, MODEL_REVISION  # noqa: E402

root = Path(__file__).resolve().parents[1]/"data/models/bigvgan-v2-24k"
files = ["LICENSE", "README.md", "config.json", "bigvgan.py", "activations.py", "env.py", "utils.py", "meldataset.py",
         "alias_free_activation/torch/__init__.py", "alias_free_activation/torch/act.py",
         "alias_free_activation/torch/filter.py", "alias_free_activation/torch/resample.py", "bigvgan_generator.pt"]
root.mkdir(parents=True, exist_ok=True)
if shutil.disk_usage(root).free < 2*1024**3:
    raise SystemExit("Keep at least 2 GB free before downloading the 450 MB generator")
hashes = {}
with httpx.Client(timeout=120, follow_redirects=True) as client:
    metadata = client.get(f"https://huggingface.co/api/models/{MODEL_ID}/revision/{MODEL_REVISION}?blobs=true")
    metadata.raise_for_status()
    siblings = {item["rfilename"]: item for item in metadata.json()["siblings"]}
    for name in files:
        destination = root/name
        destination.parent.mkdir(parents=True, exist_ok=True)
        item = siblings[name]
        expected = item.get("lfs", {}).get("sha256")
        if destination.exists() and destination.stat().st_size == item["size"]:
            with destination.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if not expected or digest == expected:
                hashes[name] = digest
                continue
        temporary = destination.with_suffix(destination.suffix+".part")
        with client.stream("GET", f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REVISION}/{name}") as response:
            response.raise_for_status()
            count, digest = 0, hashlib.sha256()
            with temporary.open("wb") as handle:
                for chunk in response.iter_bytes(1024*1024):
                    count += len(chunk)
                    if count > item["size"]:
                        raise ValueError("Download exceeded the pinned file size")
                    digest.update(chunk)
                    handle.write(chunk)
        if count != item["size"] or (expected and digest.hexdigest() != expected):
            raise ValueError("Incomplete download or checkpoint checksum mismatch")
        temporary.replace(destination)
        hashes[name] = digest.hexdigest()
        print(f"Verified {name}: {count:,} bytes", flush=True)
(root/"bharat-source.json").write_text(json.dumps({"repository":MODEL_ID,"revision":MODEL_REVISION,"sha256":hashes},indent=2)+"\n")
print("Neural vocoder ready. This is pretrained waveform synthesis, not a trained text/voice clone.")
