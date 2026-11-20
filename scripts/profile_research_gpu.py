"""Measure worst-context GPU compute with synthetic tensors; never a speech-quality test."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import torch
import yaml

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.model import BharatFlow  # noqa: E402
from research.training import compute_settings  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config",type=Path,default=Path("research/configs/laptop_gpu_v4.yaml"))
parser.add_argument("--output",type=Path,default=Path(".local/gpu-profile.json"))
args = parser.parse_args()
config = yaml.safe_load(args.config.read_text())
if not torch.cuda.is_available():
    raise SystemExit("CUDA unavailable: install the official CUDA build in the separate training environment")
device = torch.device(config["device"])
precision, dtype, accumulation = compute_settings(config,device)
torch.set_num_threads(4)
torch.cuda.set_per_process_memory_fraction(config.get("gpu_memory_fraction",1.),device.index if device.index is not None else torch.cuda.current_device())
torch.manual_seed(config["seed"])
batch, frames, text_length = config["batch_size"], config["max_frames"], config["max_text_tokens"]
model = BharatFlow(config,160).to(device)
optimizer = torch.optim.AdamW(model.parameters(),lr=config["learning_rate"])
data = {"target":torch.randn(batch,frames,config["n_mels"],device=device),
        "target_lengths":torch.full((batch,),frames,device=device),
        "reference":torch.randn(batch,240,config["n_mels"],device=device),
        "reference_lengths":torch.full((batch,),240,device=device),
        "text":torch.randint(3,259,(batch,text_length),device=device),
        "language":torch.arange(batch,device=device)%4,"speaker":torch.arange(batch,device=device)}
torch.cuda.reset_peak_memory_stats(device)
durations = []
for step in range(6):
    torch.cuda.synchronize(device)
    started = time.perf_counter()
    optimizer.zero_grad(set_to_none=True)
    for _ in range(accumulation):
        with torch.autocast("cuda",dtype=dtype,enabled=precision != "float32"):
            loss,_ = model.loss(data)
        (loss/accumulation).backward()
    assert torch.isfinite(loss)
    optimizer.step()
    torch.cuda.synchronize(device)
    durations.append(time.perf_counter()-started)
report = {"kind":"synthetic_worst_context_compute_profile_not_voice_quality",
          "gpu":torch.cuda.get_device_name(device),"torch":torch.__version__,"precision":precision,
          "batch_size":batch,"accumulation":accumulation,"frames":frames,"text_tokens":text_length,
          "parameters":sum(p.numel() for p in model.parameters()),
          "warm_step_seconds":sum(durations[2:])/len(durations[2:]),
          "peak_allocated_bytes":torch.cuda.max_memory_allocated(device),
          "peak_reserved_bytes":torch.cuda.max_memory_reserved(device),
          "config_sha256":hashlib.sha256(args.config.read_bytes()).hexdigest(),"quality_validated":False}
args.output.parent.mkdir(parents=True,exist_ok=True)
args.output.write_text(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
