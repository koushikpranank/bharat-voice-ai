"""Train the new acoustic model from random weights, or explicitly resume its checkpoint."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from filelock import FileLock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.training import train  # noqa: E402

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, default=root/"research/configs/local_smoke.yaml")
parser.add_argument("--manifests", type=Path, default=root/"data/research/manifests")
parser.add_argument("--output", type=Path, default=None)
parser.add_argument("--steps", type=int)
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--resume", type=Path)
mode.add_argument("--finetune", type=Path)
args = parser.parse_args()
destination = args.output or root/"data/research/runs"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
destination.parent.mkdir(parents=True,exist_ok=True)
with FileLock(str(destination.parent/(destination.name+".lock")),timeout=0):
    status_file = destination/"run.json"
    previous_status = status_file.read_bytes() if status_file.exists() else None
    try:
        print(json.dumps(train(args.config, args.manifests, destination, args.steps, args.resume, args.finetune), indent=2))
    except BaseException as error:
        if status_file.exists() and status_file.read_bytes() != previous_status:
            status = json.loads(status_file.read_text(encoding="utf-8"))
            if status.get("status") == "running":
                status.update(status="interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                              failure_type=type(error).__name__)
                status_file.write_text(json.dumps(status,indent=2)+"\n",encoding="utf-8")
        raise
