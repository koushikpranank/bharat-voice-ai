"""Reconstruct known speech to check the real neural vocoder, separately from text generation."""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.vocoder import FEATURE_KIND, MODEL_ID, MODEL_REVISION, BigVGANMel, NeuralVocoder  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--reference", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--vocoder-root", type=Path, default=Path(__file__).resolve().parents[1]/"data/models/bigvgan-v2-24k")
parser.add_argument("--device",choices=["cpu","cuda"],default="cpu")
args = parser.parse_args()
audio, rate = sf.read(args.reference, dtype="float32", always_2d=True)
if not .5 <= len(audio)/rate <= 10 or not np.isfinite(audio).all():
    raise SystemExit("Choose finite speech lasting 0.5–10 seconds")
divisor = math.gcd(rate, 24000)
mono = resample_poly(audio.mean(1), 24000//divisor, rate//divisor)
torch.set_num_threads(4)
features = BigVGANMel()
config = {"feature_kind":FEATURE_KIND,"sample_rate":24000,"n_fft":1024,"hop_length":256,"n_mels":100}
model = NeuralVocoder(args.vocoder_root, config,device=args.device)
started = time.perf_counter()
with torch.inference_mode():
    mel = features(torch.from_numpy(mono))
    reconstructed = model(mel)
    recovered_mel = features(reconstructed)
    frames = min(len(mel), len(recovered_mel))
    difference = float((recovered_mel[:frames]-mel[:frames]).abs().mean())
args.output.parent.mkdir(parents=True, exist_ok=True)
sf.write(args.output, reconstructed.numpy(), 24000, subtype="PCM_16")
report = {"kind":"known_speech_reconstruction_not_text_or_voice_cloning", "model":MODEL_ID,"device":args.device,
          "revision":MODEL_REVISION,"sample_rate":24000,"input_seconds":len(mono)/24000,
          "output_seconds":len(reconstructed)/24000,"inference_seconds":round(time.perf_counter()-started,3),
          "log_mel_absolute_error":difference,"finite_audio":True,"human_quality_validated":False}
args.output.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps(report,indent=2))
