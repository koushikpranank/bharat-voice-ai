"""Generate held-out public-corpus checks and a clearly labelled studio preview."""
import argparse
import json
import shutil
import sys
from pathlib import Path

import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.inference import synthesize  # noqa: E402
from research.training import read_manifest  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--model",type=Path,required=True)
parser.add_argument("--corpus",type=Path,required=True)
parser.add_argument("--device",choices=["cpu","cuda"],default="cuda")
parser.add_argument("--split",choices=["test","validation"],default="test")
parser.add_argument("--output",type=Path)
args = parser.parse_args()
checkpoint = torch.load(args.model,map_location="cpu",weights_only=True)
rows = read_manifest(args.corpus/f"manifests/{args.split}.jsonl")
def choose(locale):
    candidates = [row for row in rows if row["language_code"] == locale and 1 <= row["duration_s"] <= 5
                  and len(row["text"]) > 8 and not any(char.isdigit() for char in row["text"])]
    if not candidates:
        raise ValueError("Need held-out native test text without numeric-expansion ambiguity")
    return sorted(candidates,key=lambda row:abs(row["duration_s"]-3.))[0]
telugu, kannada = choose("te-IN"), choose("kn-IN")
references = [row for row in rows if row["speaker_id"] == telugu["speaker_id"]
              and row["audio_sha256"] != telugu["audio_sha256"]]
if not references:
    raise ValueError("Need a different utterance for the Telugu reference")
reference = references[0]
folder = args.output or args.corpus/"evaluation"
folder.mkdir(parents=True,exist_ok=True)
cases, diagnostics = [], []
for name,target in [("same_language_te",telugu),("cross_language_te_kn",kannada)]:
    output = folder/f"{name}.wav"
    report = synthesize(args.model,reference["audio_path"],target["text"],target["language_code"],output,
                        allow_unvalidated=True,device_name=args.device,seed=1729,checkpoint_data=checkpoint)
    diagnostics.append({"name":name,**report})
    cases.extend([{"name":name+"_original_baseline","audio":target["audio_path"],
                   "expected_text":target["text"],"language_code":target["language_code"]},
                  {"name":name+"_model","audio":str(output.resolve()),
                   "expected_text":target["text"],"language_code":target["language_code"]}])
    print(json.dumps(diagnostics[-1]),flush=True)
shutil.copyfile(folder/"cross_language_te_kn.wav",folder/"preview.wav")
(folder/"preview.json").write_text(json.dumps({"target_text":kannada["text"],"target_language":"kn-IN",
    "reference_language":"te-IN","quality_status":"unvalidated_research"},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
(folder/"asr-cases.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
(folder/"generation-checks.json").write_text(json.dumps(diagnostics,indent=2)+"\n")
