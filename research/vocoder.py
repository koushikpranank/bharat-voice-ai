"""Pinned, pretrained BigVGAN-v2 waveform generator with a matching mel frontend."""
import hashlib
import importlib
import json
import sys
from pathlib import Path

import torch
from torch import nn

MODEL_ID = "nvidia/bigvgan_v2_24khz_100band_256x"
MODEL_REVISION = "c329ede9e9bbc100ddf5c91e2330a61921262370"
FEATURE_KIND = "bigvgan_v2_24k_100"


class BigVGANMel(nn.Module):
    def __init__(self):
        super().__init__()
        from librosa.filters import mel
        self.register_buffer("filters", torch.from_numpy(mel(sr=24000, n_fft=1024, n_mels=100, fmin=0, fmax=None)))
        self.register_buffer("window", torch.hann_window(1024))
        self.hop_length, self.n_fft = 256, 1024

    def forward(self, waveform):
        padded = nn.functional.pad(waveform[None, None], (384, 384), mode="reflect").squeeze(1)
        spec = torch.stft(padded, 1024, 256, 1024, self.window, center=False, return_complex=True)
        magnitude = (spec.real.square()+spec.imag.square()+1e-9).sqrt()
        return (self.filters@magnitude).clamp(min=1e-5).log().squeeze(0).T


def validate_frontend(config):
    expected = {"feature_kind": FEATURE_KIND, "sample_rate": 24000, "n_fft": 1024, "hop_length": 256, "n_mels": 100}
    if any(config.get(key) != value for key, value in expected.items()):
        raise ValueError("BigVGAN requires its exact 24 kHz Slaney log-magnitude frontend; legacy HTK power mels are incompatible")


class NeuralVocoder:
    def __init__(self, root, config, device="cpu"):
        validate_frontend(config)
        root = Path(root).resolve()
        receipt = json.loads((root/"bharat-source.json").read_text(encoding="utf-8"))
        if receipt.get("revision") != MODEL_REVISION or receipt.get("repository") != MODEL_ID:
            raise ValueError("Vocoder receipt does not match the reviewed public checkpoint")
        for filename, digest in receipt["sha256"].items():
            path = (root/filename).resolve()
            if not path.is_relative_to(root):
                raise ValueError("Vocoder receipt contains an invalid path")
            with path.open("rb") as handle:
                actual = hashlib.file_digest(handle, "sha256").hexdigest()
            if actual != digest:
                raise ValueError("Vocoder source/checkpoint checksum mismatch")
        # This research CLI loads only locally downloaded, pinned MIT-licensed source.
        sys.path.insert(0, str(root))
        module = importlib.import_module("bigvgan")
        h = importlib.import_module("env").AttrDict(json.loads((root/"config.json").read_text()))
        self.device = device
        self.model = module.BigVGAN(h, use_cuda_kernel=False)
        weights = torch.load(root/"bigvgan_generator.pt", map_location="cpu", weights_only=True)
        self.model.load_state_dict(weights["generator"])
        self.model.remove_weight_norm()
        self.model.eval().to(device)

    @torch.inference_mode()
    def __call__(self, log_mel):
        if log_mel.ndim != 2 or log_mel.size(-1) != 100 or not torch.isfinite(log_mel).all():
            raise ValueError("Expected finite [frames,100] BigVGAN features")
        output = self.model(log_mel.T[None].to(self.device)).reshape(-1).cpu()
        if not output.numel() or not torch.isfinite(output).all():
            raise ValueError("Invalid neural-vocoder output")
        return output.clamp(-1, 1)
