"""Extract a private reusable promotion voice once on CPU; keep PyTorch outside serving."""
import argparse
import hashlib
import importlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import soundfile as sf

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def provision(runtime, workspace, download=False):
    assets = json.loads((REPOSITORY_ROOT / "configs/promotion-reference-assets.json").read_text())["assets"]
    locations = {"runtime": runtime, "extractor": workspace / "extractor", "ecapa": workspace / "ecapa"}
    for asset in assets:
        target = locations[asset["destination"]] / asset["file"]
        if not target.is_file() and download:
            from huggingface_hub import hf_hub_download
            hf_hub_download(asset["repository"], asset["file"], revision=asset["revision"],
                            local_dir=locations[asset["destination"]])
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != asset["sha256"]:
            raise ValueError(f"Missing or modified pinned extraction asset: {asset['file']}; use --download")
    return assets


def decode_passage(path, start, seconds):
    with tempfile.TemporaryDirectory(prefix="promotion-reference-") as temp:
        wav = Path(temp) / "reference.wav"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
                        "-ss", str(start), "-i", str(path), "-t", str(seconds),
                        "-ac", "1", "-ar", "24000", "-y", str(wav)], check=True, timeout=30)
        samples, _ = sf.read(wav, dtype="float32")
    return samples[:len(samples) // 1920 * 1920]


def build(args):
    import torch
    from safetensors.torch import save_file
    from scipy.signal import resample_poly
    from speechbrain.lobes.features import Fbank
    from speechbrain.lobes.models.ECAPA_TDNN import ECAPA_TDNN
    from speechbrain.processing.features import InputNormalization

    if not 0 <= args.start or not 3 <= args.seconds <= 10:
        raise ValueError("Select a complete clean 3–10 second Telugu passage")
    assets = provision(args.runtime, args.workspace, args.download)
    sys.path.insert(0, str((args.workspace / "extractor").resolve()))
    codec_factory = importlib.import_module("hima_tts.tts")._codec
    torch.set_num_threads(4)
    samples = decode_passage(args.reference, args.start, args.seconds)
    if len(samples) < 24000 * 3 or not np.isfinite(samples).all() or np.max(np.abs(samples)) < .01:
        raise ValueError("Reference is short, silent or invalid")
    codec = codec_factory(str(args.workspace / "extractor/codec.safetensors"), torch.device("cpu"))
    features = Fbank(n_mels=80).eval()
    norm = InputNormalization(norm_type="sentence", std_norm=False).eval()
    encoder = ECAPA_TDNN(input_size=80, channels=[1024, 1024, 1024, 1024, 3072],
                        kernel_sizes=[5, 3, 3, 3, 1], dilations=[1, 2, 3, 4, 1],
                        attention_channels=128, lin_neurons=192).eval()
    encoder.load_state_dict(torch.load(args.workspace / "ecapa/embedding_model.ckpt",
                                      map_location="cpu", weights_only=True), strict=True)
    def speaker_vector(audio):
        speech16 = torch.from_numpy(resample_poly(audio, 2, 3).astype(np.float32))[None]
        vector = encoder(norm(features(speech16), torch.ones(1)), torch.ones(1)).squeeze().float()
        return vector / vector.norm().clamp(min=1e-6)

    identity_sources = []
    with torch.inference_mode():
        reference = codec.encode_to_latent(torch.from_numpy(samples)[None, None]).float()[0][:62]
        if args.identity_reference:
            # Average speaker identity only. Keep real reference frames intact;
            # averaging unrelated latent speech would corrupt its phonetic content.
            vectors = []
            for path in [args.reference, *args.identity_reference]:
                starts = []
                for start in (0, 6, 12, 18, 24, 30):
                    audio = decode_passage(path, start, 5)
                    if len(audio) < 24000 * 3 or not np.isfinite(audio).all() or np.max(abs(audio)) < .01:
                        continue
                    vectors.append(speaker_vector(audio))
                    starts.append(start)
                identity_sources.append({"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                         "five_second_window_starts": starts})
            if not vectors:
                raise ValueError("No valid identity passages")
            vector = torch.stack(vectors).mean(0)
            vector = vector / vector.norm().clamp(min=1e-6)
        else:
            vector = speaker_vector(samples)
    folder = args.runtime / "custom"
    folder.mkdir(parents=True, exist_ok=True)
    profile = folder / "promotion-reference.safetensors"
    save_file({"vec": vector.contiguous(), "ref": reference.contiguous()}, str(profile))
    manifest = {"profile": "promotion-reference-v2" if identity_sources else "promotion-reference-v1", "voice": "Promotion Reference",
                "voice_file": "custom/promotion-reference.safetensors",
                "voice_sha256": hashlib.sha256(profile.read_bytes()).hexdigest(),
                "source_sha256": hashlib.sha256(args.reference.read_bytes()).hexdigest(),
                "reference_start_seconds": args.start, "reference_seconds": len(samples) / 24000,
                "identity_sources": identity_sources,
                "base_assets": {asset["file"]: asset["sha256"] for asset in assets
                                if asset["destination"] == "runtime"},
                "english_pronunciation_approved": False, "speaker_similarity_approved": False}
    (folder / "promotion-reference.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Saved private profile: {profile} ({profile.stat().st_size} bytes). Restart the TTS worker and API.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--start", type=float, default=6)
    parser.add_argument("--seconds", type=float, default=5)
    parser.add_argument("--identity-reference", type=Path, action="append", default=[],
                        help="Additional same-speaker recording for multi-window speaker averaging")
    parser.add_argument("--runtime", type=Path, default=REPOSITORY_ROOT / "data/models/hima-bilingual")
    parser.add_argument("--workspace", type=Path, default=REPOSITORY_ROOT / ".local/reference-extractor")
    parser.add_argument("--download", action="store_true", help="Download checksummed public extraction assets only")
    build(parser.parse_args())
