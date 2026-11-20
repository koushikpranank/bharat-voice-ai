"""Generate an explicitly unvalidated diagnostic from a local scratch checkpoint."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.inference import synthesize  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--checkpoint", required=True, type=Path)
parser.add_argument("--reference", required=True, type=Path)
parser.add_argument("--text", required=True)
parser.add_argument("--language", required=True)
parser.add_argument("--output", required=True, type=Path)
parser.add_argument("--allow-unvalidated", action="store_true")
parser.add_argument("--vocoder-root", type=Path)
parser.add_argument("--device", default="cpu", choices=["cpu","cuda"])
parser.add_argument("--seed", default=1729, type=int)
args = parser.parse_args()
result = synthesize(args.checkpoint, args.reference, args.text, args.language, args.output, args.allow_unvalidated,
                    args.vocoder_root,args.device,args.seed)
args.output.with_suffix(".json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
print(json.dumps(result, indent=2))
