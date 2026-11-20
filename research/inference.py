"""Experimental acoustic sampling and non-neural phase reconstruction."""
import math
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from scipy.signal import resample_poly

from research.model import LANGUAGES, BharatFlow, feature_extractor
from research.text import tokenize


def invert_mel(log_mel, features, iterations=24):
    """Griffin-Lim is a diagnostic DSP baseline, not a trained high-fidelity vocoder."""
    magnitude = (torch.linalg.pinv(features.filters) @ log_mel.T.exp()).clamp(min=1e-8).sqrt()
    phase = torch.rand_like(magnitude)*2*math.pi
    spectrum = torch.polar(magnitude, phase)
    length = (log_mel.size(0)-1)*features.hop_length
    for _ in range(iterations):
        waveform = torch.istft(spectrum, features.n_fft, features.hop_length, window=features.window, length=length)
        rebuilt = torch.stft(waveform, features.n_fft, features.hop_length, window=features.window, return_complex=True)
        spectrum = magnitude*rebuilt/(rebuilt.abs().clamp(min=1e-8))
    return waveform


def synthesize(checkpoint_path, reference_path, text, language, output, allow_unvalidated=False, vocoder_root=None,
               device_name="cpu", seed=1729, checkpoint_data=None):
    if not allow_unvalidated:
        raise ValueError("This checkpoint is unvalidated research. Explicitly allow diagnostic output; it is not a production voice.")
    checkpoint = checkpoint_data if checkpoint_data is not None else torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    config = checkpoint["config"]
    device = torch.device(device_name)
    if device.type == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA inference requested but unavailable")
    torch.manual_seed(seed)
    languages = config.get("languages", LANGUAGES)
    if language not in languages or language in checkpoint["metadata"]["untrained_languages"]:
        raise ValueError("The selected target language has no training examples in this checkpoint")
    tokens = tokenize(text, language, config)
    if len(tokens) > config["max_text_tokens"]:
        raise ValueError("Text exceeds this research checkpoint's context")
    waveform, rate = sf.read(reference_path, dtype="float32", always_2d=True)
    if not .5 <= len(waveform)/rate <= 30 or not np.isfinite(waveform).all():
        raise ValueError("Reference must be finite 0.5–30 second speech")
    divisor = math.gcd(rate, config["sample_rate"])
    mono = resample_poly(waveform.mean(1), config["sample_rate"]//divisor, rate//divisor)
    torch.set_num_threads(4)
    features = feature_extractor(config)
    model = BharatFlow(config, len(checkpoint["speaker_ids"]))
    model.load_state_dict(checkpoint["model"])
    model.to(device)
    mean, std = checkpoint["mean"], checkpoint["std"]
    with torch.no_grad():
        reference = (features(torch.from_numpy(mono))[:240]-mean)/std
        mel, lengths = model.sample(torch.tensor([tokens],device=device), torch.tensor([languages.index(language)],device=device),
                                    reference[None].to(device), torch.tensor([len(reference)],device=device))
        log_mel = (mel[0,:lengths[0]].cpu()*std+mean).clamp(min=-11.5, max=12)
        if config.get("feature_kind") == "bigvgan_v2_24k_100":
            from research.vocoder import NeuralVocoder
            root = vocoder_root or Path(__file__).resolve().parents[1]/"data/models/bigvgan-v2-24k"
            audio = NeuralVocoder(root, config, device=str(device))(log_mel)
            vocoder = "pretrained_BigVGAN_v2_24k"
        else:
            audio = invert_mel(log_mel, features)
            vocoder = "untrained_DSP_Griffin_Lim"
        audio = audio/audio.abs().max().clamp(min=1e-6)*.7
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    sf.write(output, audio.numpy(), config["sample_rate"], subtype="PCM_16")
    return {"output_seconds": len(audio)/config["sample_rate"], "target_language": language,
            "trained_steps": checkpoint["step"], "diagnostic_only": True, "vocoder": vocoder,
            "device":str(device),"seed":seed,"text_frontend":config.get("text_frontend","utf8_bytes"),
            "intelligibility_validated": False, "speaker_identity_validated": False}
