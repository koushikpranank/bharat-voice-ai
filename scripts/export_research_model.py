"""Build a reusable local research model artifact; never promote it to a validated voice."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.model import BharatFlow  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--checkpoint",type=Path,required=True)
parser.add_argument("--run",type=Path,required=True)
parser.add_argument("--output",type=Path,required=True)
args = parser.parse_args()
checkpoint = torch.load(args.checkpoint,map_location="cpu",weights_only=True)
run = json.loads(args.run.read_text())
if run.get("status") != "completed_research_run":
    raise SystemExit("Complete the training run before exporting its candidate")
if (checkpoint["metadata"]["manifest_sha256"] != run["manifest_sha256"] or checkpoint["step"] > run["steps_completed"]):
    raise SystemExit("The checkpoint does not belong to this completed training run")
model = BharatFlow(checkpoint["config"],len(checkpoint["speaker_ids"]))
model.load_state_dict(checkpoint["model"])
if any(not torch.isfinite(value).all() for value in model.state_dict().values()):
    raise SystemExit("Checkpoint contains non-finite weights")
if any(checkpoint[key].shape != (checkpoint["config"]["n_mels"],) or not torch.isfinite(checkpoint[key]).all()
       for key in ["mean","std"]) or not (checkpoint["std"] > 0).all():
    raise SystemExit("Checkpoint contains invalid feature normalization statistics")
destination = args.output.resolve()
store = Path(__file__).resolve().parents[1]/"data/models"
if not destination.is_relative_to(store.resolve()) or destination == store.resolve():
    raise SystemExit("Export into a new folder beneath this project's data/models store")
if destination.exists():
    raise SystemExit("Choose a new artifact name; existing artifacts are never overwritten")
destination.mkdir(parents=True)
payload = {key:checkpoint[key] for key in ["model","config","speaker_ids","mean","std","step"]}
payload["metadata"] = {**checkpoint["metadata"],"deployment_ready":False,
                       "status":"packaged_research_candidate","human_quality_scores":None,
                       "validated_cross_language_pairs":[]}
torch.save(payload,destination/"model.tmp")
(destination/"model.tmp").replace(destination/"model.pt")
(destination/"config.json").write_text(json.dumps(checkpoint["config"],indent=2)+"\n")
with (destination/"model.pt").open("rb") as handle:
    digest = hashlib.file_digest(handle,"sha256").hexdigest()
manifest = {"name":checkpoint["config"]["name"],"artifact_kind":"acoustic_research_candidate",
            "training_run_name":args.run.parent.name,
            "model_file":"model.pt","model_sha256":digest,"selected_checkpoint_step":checkpoint["step"],
            "training_steps_completed":run["steps_completed"],"parameters":run["parameter_count"],
            "training_data_manifest_sha256":run["manifest_sha256"],
            "text_frontend":checkpoint["config"].get("text_frontend","utf8_bytes"),
            "feature_kind":checkpoint["config"].get("feature_kind","legacy_htk_power"),
            "vocoder":"separate_pinned_BigVGAN_v2_24k_asset",
            "untrained_languages":run["untrained_languages"],
            "deployment_ready":False,"human_quality_validated":False,"identity_validated":False,
            "emotional_speech_validated":False,"weights_distribution_review":"pending_dataset_license_review"}
(destination/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
(destination/"MODEL_CARD.md").write_text(
    "# Bharat Flow research candidate\n\n"
    f"Selected checkpoint: {checkpoint['step']} steps; completed run: {run['steps_completed']} steps.\n\n"
    "This acoustic model was trained from random weights on licensed public speech. It requires "
    "the separately identified pretrained BigVGAN-v2 waveform generator and pinned text frontend. "
    "Its quality, speaker identity and learned emotional speech are unvalidated. "
    "It is not a production voice, a stock-voice replacement or a demonstration of all languages. "
    "See manifest.json for missing languages and the dataset-license review status.\n\n"
    "Inference: use scripts/infer_research_model.py with --checkpoint pointing to model.pt, "
    "an authorized reference, native target text and --allow-unvalidated.\n",encoding="utf-8")
print(json.dumps(manifest,indent=2))
