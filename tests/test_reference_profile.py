import hashlib
import json

import numpy as np
import pytest

from services.bilingual_voice.reference import reference_profile

save_file = pytest.importorskip("safetensors.numpy").save_file


def fixture_profile(tmp_path, vector=None):
    folder = tmp_path / "custom"
    folder.mkdir()
    voice = folder / "promotion-reference.safetensors"
    save_file({"vec": np.ones(192, dtype=np.float32) if vector is None else vector,
               "ref": np.zeros((62, 32), dtype=np.float32)}, str(voice))
    assets = {}
    for name in ("frame_int8.onnx", "step_int8.onnx"):
        graph = tmp_path / "onnx/base" / name
        graph.parent.mkdir(parents=True, exist_ok=True)
        graph.write_bytes(b"fixture graph")
        assets[str(graph.relative_to(tmp_path))] = hashlib.sha256(graph.read_bytes()).hexdigest()
    profile = {"profile": "promotion-reference-v1", "voice": "Promotion Reference",
               "voice_file": "custom/promotion-reference.safetensors",
               "voice_sha256": hashlib.sha256(voice.read_bytes()).hexdigest(), "base_assets": assets}
    manifest = folder / "promotion-reference.json"
    manifest.write_text(json.dumps(profile))
    return manifest, profile


def test_optional_reference_profile_is_not_required(tmp_path):
    assert reference_profile(tmp_path) is None


def test_valid_reference_profile_retains_its_identity(tmp_path):
    _, expected = fixture_profile(tmp_path)
    assert reference_profile(tmp_path) == expected


@pytest.mark.parametrize("path", ["/tmp/arbitrary.safetensors", "../voice.safetensors"])
def test_reference_profile_cannot_redirect_to_another_path(tmp_path, path):
    manifest, profile = fixture_profile(tmp_path)
    profile["voice_file"] = path
    manifest.write_text(json.dumps(profile))
    with pytest.raises(ValueError, match="Unexpected reference voice path"):
        reference_profile(tmp_path)


def test_modified_voice_profile_is_rejected(tmp_path):
    fixture_profile(tmp_path)
    (tmp_path / "custom/promotion-reference.safetensors").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        reference_profile(tmp_path)


@pytest.mark.parametrize("vector", [np.ones(191, dtype=np.float32), np.full(192, np.nan, dtype=np.float32)])
def test_reference_tensor_shape_and_finiteness_are_checked(tmp_path, vector):
    fixture_profile(tmp_path, vector)
    with pytest.raises(ValueError, match="Invalid reference voice tensors"):
        reference_profile(tmp_path)


def test_reference_graph_corruption_is_rejected(tmp_path):
    fixture_profile(tmp_path)
    (tmp_path / "onnx/base/step_int8.onnx").write_bytes(b"changed")
    with pytest.raises(ValueError, match="graph checksum"):
        reference_profile(tmp_path)
