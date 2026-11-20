"""Download the pinned optional pretrained comparison model; never starts a cloud instance."""
import argparse
import json
import shutil
from pathlib import Path

MODEL = "maya-research/maya2-native"
REVISION = "87a83efdd6551e038246b6b37836a6264713eec3"
SOURCE_REVISION = "c6b376868e268551d065c4206193e96257bef4a1"

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--destination", type=Path, default=Path("data/research/comparison-models/maya2-native"))
parser.add_argument("--download", action="store_true", help="Actually download weights; default only prints the reviewed setup")
args = parser.parse_args()
if not args.download:
    print(json.dumps({"model":MODEL,"revision":REVISION,"source_revision":SOURCE_REVISION,
                      "runtime":"Linux CUDA; at least 12 GB GPU memory recommended by this wrapper",
                      "is_our_scratch_model":False,"downloaded":False},indent=2))
else:
    from huggingface_hub import HfApi, snapshot_download
    info = HfApi().model_info(MODEL, revision=REVISION, files_metadata=True)
    size = sum(file.size or 0 for file in info.siblings)
    args.destination.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(args.destination).free < size+10*1024**3:
        raise SystemExit("Not enough free disk space for the pinned comparison model plus working margin")
    snapshot_download(MODEL, revision=REVISION, local_dir=args.destination)
    (args.destination/"bharat-source.json").write_text(json.dumps({"repository":MODEL,"revision":REVISION,
            "inference_source_revision":SOURCE_REVISION},indent=2)+"\n",encoding="utf-8")
    print("Pinned pretrained comparison model downloaded; configure the separate private GPU worker.")
