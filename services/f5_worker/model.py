"""Pinned, pretrained Telugu reference-conditioned inference; no remote model code."""
import gc
import io
import os
from pathlib import Path

import numpy as np
import soundfile as sf

from services.f5_worker.device import inference_device

MODEL = "multilingual-tts/F5-TTS-OpenBible-Telugu"
REVISION = "5b28eaae844fd6d1ac5fa79ff88e490172a2d226"
VOCODER_REVISION = "0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21"


def reference_audio(raw):
    audio, rate = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
    if not 8000 <= rate <= 48000 or not 3 <= len(audio)/rate <= 10:
        raise ValueError("Use a complete, clean 3–10 second Telugu reference and its exact transcript")
    mono = audio.mean(1)
    if not np.isfinite(mono).all() or np.sqrt(np.mean(mono**2)) < .001:
        raise ValueError("Reference is silent or invalid")
    # Follow F5's edge-silence preprocessing before estimating text duration.
    # A long quiet tail otherwise conditions silence over the first target word.
    frame = max(1, round(.01*rate))
    threshold = max(.0001, float(np.max(np.abs(mono))) * .0158)
    active = [start for start in range(0, len(mono), frame)
              if np.sqrt(np.mean(mono[start:start+frame]**2)) > threshold]
    if not active:
        raise ValueError("Reference contains no audible speech")
    guard = round(.08*rate)
    cleaned = mono[max(0, active[0]-guard):min(len(mono), active[-1]+frame+guard)]
    if len(cleaned)/rate < 2:
        raise ValueError("Reference needs at least two seconds of audible speech")
    return cleaned, rate


class TeluguReferenceVoice:
    def __init__(self, root=Path("data/models/f5-openbible-telugu"), vocoder_root=Path("data/models/vocos-mel-24khz")):
        import torch
        from f5_tts.model import CFM, DiT
        from vocos import Vocos

        torch.set_num_threads(4)
        self.device = inference_device(torch, os.environ.get("BHARAT_CLONE_DEVICE", "auto"))
        self.vocabulary = {char: index for index, char in enumerate((root/"vocab.txt").read_text(encoding="utf-8").splitlines())}
        self.model = CFM(transformer=DiT(dim=1024, depth=22, heads=16, ff_mult=2, text_dim=512,
                          text_mask_padding=True, conv_layers=4, attn_backend="torch", attn_mask_enabled=False,
                          checkpoint_activations=False, qk_norm=None, pe_attn_head=None,
                          text_num_embeds=len(self.vocabulary), mel_dim=100),
                         mel_spec_kwargs={"n_fft":1024,"hop_length":256,"win_length":1024,
                                          "n_mel_channels":100,"target_sample_rate":24000,"mel_spec_type":"vocos"},
                         vocab_char_map=self.vocabulary, odeint_kwargs={"method":"euler"})
        # The 5.4 GB training archive also contains optimizer state. Memory-map on
        # CPU and copy only EMA weights; never load that archive into 4 GB VRAM.
        checkpoint = torch.load(root/"model_last.pt", map_location="cpu", weights_only=True, mmap=True)
        ema = checkpoint["ema_model_state_dict"]
        weights = {key.removeprefix("ema_model."): value for key, value in ema.items()
                   if key.startswith("ema_model.") and key not in {
                       "ema_model.mel_spec.mel_stft.mel_scale.fb", "ema_model.mel_spec.mel_stft.spectrogram.window"}}
        self.model.load_state_dict(weights, strict=True)
        del checkpoint, ema, weights
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.model = self.model.to(dtype=dtype).eval().to(self.device)
        gc.collect()
        self.vocoder = Vocos.from_hparams(str(vocoder_root/"config.yaml"))
        self.vocoder.load_state_dict(torch.load(vocoder_root/"pytorch_model.bin", map_location="cpu", weights_only=True))
        self.vocoder = self.vocoder.eval().to(self.device)

    def synthesize(self, raw, transcript, text, pace=1.35, seed=1729, *, steps=32, guidance=2.):
        import torch
        import torchaudio

        audio, rate = reference_audio(raw)
        if not transcript.strip() or not text.strip():
            raise ValueError("The exact reference transcript and target text are required")
        combined = transcript.strip() + ". " + text.strip()
        if any(character not in self.vocabulary for character in combined):
            raise ValueError("This local clone supports Telugu script and its trained punctuation; remove unsupported characters")
        if not .8 <= pace <= 1.5:
            raise ValueError("Pace must be between 0.8 and 1.5")
        cond = torch.from_numpy(audio).unsqueeze(0)
        if rate != 24000:
            cond = torchaudio.functional.resample(cond, rate, 24000)
        rms = cond.square().mean().sqrt()
        if rms < .1:
            cond = cond * (.1/rms)
        reference_frames = cond.shape[-1]//256
        output_frames = round(reference_frames * len(text.encode("utf-8"))/len((transcript.strip()+". ").encode("utf-8"))/pace)
        if output_frames < 24 or output_frames > 1125 or reference_frames + output_frames > 2000:
            raise ValueError("Use a shorter complete target sentence for the laptop cloning worker")
        with torch.inference_mode():
            generated, trajectory = self.model.sample(cond=cond.to(self.device), text=[combined],
                            duration=reference_frames+output_frames, steps=steps, cfg_strength=guidance,
                            sway_sampling_coef=-1., seed=seed, use_epss=False)
            del trajectory
            mel = generated[:, reference_frames:, :].float().permute(0,2,1)
            output = self.vocoder.decode(mel).squeeze().cpu().numpy()
        # Only the new continuation is decoded; the reference waveform is never
        # spliced into the output. No stock voice is used as a fallback.
        if not output.size or not np.isfinite(output).all():
            raise RuntimeError("Reference model returned invalid audio")
        peak = float(np.max(np.abs(output)))
        if peak > .95:
            output *= .95/peak
        buffer = io.BytesIO()
        sf.write(buffer, output, 24000, format="WAV", subtype="PCM_16")
        return buffer.getvalue()
