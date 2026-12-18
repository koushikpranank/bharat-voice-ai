"""Load an explicitly provisioned local reference profile; never accept paths from requests."""
import hashlib
import json
from pathlib import Path

import numpy as np


def reference_profile(root):
    root = Path(root)
    manifest = root / "custom/promotion-reference.json"
    if not manifest.is_file():
        return None
    profile = json.loads(manifest.read_text())
    if profile.get("voice_file") != "custom/promotion-reference.safetensors":
        raise ValueError("Unexpected reference voice path")
    voice = root / profile["voice_file"]
    if not voice.is_file() or voice.stat().st_size > 32768:
        raise ValueError("Missing or oversized reference voice")
    if hashlib.sha256(voice.read_bytes()).hexdigest() != profile.get("voice_sha256"):
        raise ValueError("Reference voice checksum mismatch")
    from safetensors.numpy import load_file
    tensors = load_file(str(voice))
    if (set(tensors) != {"vec", "ref"} or tensors["vec"].shape != (192,) or
            tensors["ref"].ndim != 2 or not 1 <= tensors["ref"].shape[0] <= 62 or
            tensors["ref"].shape[1] != 32 or any(not np.isfinite(value).all() for value in tensors.values())):
        raise ValueError("Invalid reference voice tensors")
    expected = {"onnx/base/frame_int8.onnx", "onnx/base/step_int8.onnx"}
    if set(profile.get("base_assets", {})) != expected:
        raise ValueError("Incomplete base voice graph manifest")
    for name, digest in profile["base_assets"].items():
        if not (root / name).is_file() or hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Reference base graph checksum mismatch")
    return profile
