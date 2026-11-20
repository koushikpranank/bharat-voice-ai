"""Attach measured proxy results to the built artifact without granting voice-quality approval."""
import argparse
import hashlib
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--artifact",type=Path,required=True)
parser.add_argument("--report",type=Path,required=True)
parser.add_argument("--run-name")
args = parser.parse_args()
path = args.artifact/"manifest.json"
manifest = json.loads(path.read_text())
if args.run_name:
    if manifest.get("training_run_name",args.run_name) != args.run_name:
        raise SystemExit("Artifact belongs to a different training run")
    manifest["training_run_name"] = args.run_name
with (args.artifact/"model.pt").open("rb") as handle:
    actual = hashlib.file_digest(handle,"sha256").hexdigest()
if actual != manifest["model_sha256"]:
    raise SystemExit("Model checksum differs from the exported manifest")
report = json.loads(args.report.read_text())
generated = [row for row in report["cases"] if row["name"].endswith("_model")]
if not generated:
    raise SystemExit("No generated-speech diagnostic cases in this report")
status = "requested_text_mismatch" if any(row["character_error_rate"] > 1 for row in generated) else "unvalidated_proxy_only"
manifest.update(asr_diagnostic_status=status,asr_diagnostic_cases=len(generated),
                human_quality_validated=False,identity_validated=False,emotional_speech_validated=False,deployment_ready=False)
temporary = path.with_suffix(".tmp")
temporary.write_text(json.dumps(manifest,indent=2)+"\n")
temporary.replace(path)
(args.artifact/"asr-diagnostic.json").write_text(json.dumps(report,indent=2)+"\n")
card = args.artifact/"MODEL_CARD.md"
if card.is_file():
    text = card.read_text(encoding="utf-8").split("\n## Recorded speech diagnostic\n")[0]
    card.write_text(text+"\n## Recorded speech diagnostic\n\n"+status+
                    ". The current requested-text ASR diagnostic does not grant human voice-quality, identity "
                    "or emotional-speech approval. See asr-diagnostic.json.\n",encoding="utf-8")
print(json.dumps({"asr_diagnostic_status":status,"deployment_ready":False}))
