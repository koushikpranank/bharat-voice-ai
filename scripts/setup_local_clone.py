"""Install/verify pinned public Telugu cloning weights; never downloads a gated mirror."""
import argparse
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from services.f5_worker.model import MODEL, REVISION, VOCODER_REVISION

MODEL_SHA = "c2176326dddb15b1331a2f1478f7c78c8fb5cc2e8a93229795a85611c43bf5ab"
VOCODER_SHA = "97ec976ad1fd67a33ab2682d29c0ac7df85234fae875aefcc5fb215681a91b2a"
MODEL_SIZE = 5374060773
ROOT = Path(__file__).resolve().parents[1]


def download_checkpoint(destination):
    import httpx
    partial = destination.with_suffix(".download")
    chunk = 32*1024**2
    offset = partial.stat().st_size if partial.exists() else 0
    if offset % chunk or offset > MODEL_SIZE:
        raise ValueError("Incomplete chunk in local download; move that .download file aside before retrying")
    url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/model_last.pt?download=true"

    def fetch(start):
        end = min(MODEL_SIZE-1, start+chunk-1)
        for attempt in range(3):
            try:
                with httpx.stream("GET", url, headers={"Range": f"bytes={start}-{end}"},
                                  timeout=60, follow_redirects=True) as response:
                    response.raise_for_status()
                    if response.status_code != 206 or response.headers.get("Content-Range") != f"bytes {start}-{end}/{MODEL_SIZE}":
                        raise ValueError("Checkpoint server did not honor the bounded range")
                    content = bytearray()
                    for block in response.iter_bytes(1024**2):
                        content.extend(block)
                        if len(content) > end-start+1:
                            raise ValueError("Checkpoint response exceeded the requested range")
                    if len(content) != end-start+1:
                        raise ValueError("Checkpoint range was truncated")
                    return content
            except (httpx.HTTPError, ValueError):
                if attempt == 2:
                    raise
                time.sleep(1)

    # At most four response buffers at once. Append committed ranges rather than
    # preallocating 5.4 GB, which was slow on the Windows workspace filesystem.
    with partial.open("ab") as output, ThreadPoolExecutor(max_workers=4) as pool:
        while offset < MODEL_SIZE:
            starts = list(range(offset, min(MODEL_SIZE, offset+4*chunk), chunk))
            for content in pool.map(fetch, starts):
                output.write(content)
                output.flush()
                offset += len(content)
            print(f"Checkpoint: {offset/MODEL_SIZE:.0%}", flush=True)
    partial.replace(destination)


def verify(path, expected):
    with path.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"Checkpoint checksum mismatch: {path.name}")
    print(f"Verified {path.name}: {actual}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Download missing public weights (5.4 GB + vocoder)")
    args = parser.parse_args()
    model = ROOT/"data/models/f5-openbible-telugu"
    vocoder = ROOT/"data/models/vocos-mel-24khz"
    if args.download:
        os.environ["HF_HUB_DISABLE_XET"] = "1"
        from huggingface_hub import snapshot_download
        snapshot_download(MODEL, revision=REVISION, local_dir=model,
                          allow_patterns=["README.md", "vocab.txt", "F5-TTS_OpenBible_Telugu.yaml"])
        if not (model/"model_last.pt").exists():
            download_checkpoint(model/"model_last.pt")
        snapshot_download("charactr/vocos-mel-24khz", revision=VOCODER_REVISION, local_dir=vocoder,
                          allow_patterns=["README.md", "config.yaml", "pytorch_model.bin"])
    verify(model/"model_last.pt", MODEL_SHA)
    verify(vocoder/"pytorch_model.bin", VOCODER_SHA)
    receipt = {"repository":MODEL,"revision":REVISION,"sha256":MODEL_SHA,
               "vocoder_revision":VOCODER_REVISION,"vocoder_sha256":VOCODER_SHA,
               "pretrained":True,"our_scratch_model":False,"languages":["te-IN"],
               "model_card_license":"cc-by-sa-4.0","identity_quality_validated":False}
    (model/"bharat-source.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
    print("Pinned public Telugu reference model verified. Voice similarity still requires listening.")


if __name__ == "__main__":
    main()
