import hashlib
import json
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from dotenv import dotenv_values

from research.asset_paths import manifest_audio_path
from scripts.build_mac_transfer import visible_messages
from scripts.prepare_macos import local_path, prepare
from scripts.restore_mac_transfer import restore
from services.f5_worker.device import inference_device


def torch_devices(cuda=False,mps=False):
    return SimpleNamespace(cuda=SimpleNamespace(is_available=lambda:cuda),
                           backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda:mps)))


def test_inference_uses_available_native_accelerator_and_respects_explicit_cpu():
    assert inference_device(torch_devices(cuda=True,mps=True)) == "cuda"
    assert inference_device(torch_devices(mps=True)) == "mps"
    assert inference_device(torch_devices()) == "cpu"
    assert inference_device(torch_devices(cuda=True),"cpu") == "cpu"
    with pytest.raises(RuntimeError,match="MPS"):
        inference_device(torch_devices(),"mps")
    with pytest.raises(RuntimeError,match="CUDA"):
        inference_device(torch_devices(mps=True),"cuda")


def test_rebasing_preserves_existing_media_and_access_keys(tmp_path):
    env = tmp_path/".env"
    key = Fernet.generate_key().decode()
    text = f"MEDIA_KEY={key}\nAPI_KEYS='{{\"private-token\":{{\"role\":\"admin\"}}}}'\nTTS_WORKER_KEY=private-worker\nWHISPER_MODEL_PATH='C:/Bharat Voice Ai/data/models/asr'\nWHISPER_DEVICE=cuda\nDATABASE_URL=sqlite:///./data/bharat.db\n"
    env.write_text(text)
    prepare(env,tmp_path)
    result = dotenv_values(env)
    assert result["MEDIA_KEY"] == key
    assert result["TTS_WORKER_KEY"] == "private-worker"
    assert result["API_KEYS"] == dotenv_values(tmp_path/".env.before-mac-migration")["API_KEYS"]
    assert result["WHISPER_MODEL_PATH"] == (tmp_path/"data/models/asr").as_posix()
    assert result["WHISPER_DEVICE"] == "cpu"
    assert result["TTS_WORKER_DEVICE"] == "auto"
    assert (tmp_path/".env.before-mac-migration").read_text() == text
    with pytest.raises(ValueError,match="escapes"):
        local_path("C:/project/data/../../outside",tmp_path)


def test_training_asset_relocation_does_not_rewrite_source_manifest(tmp_path):
    manifest = tmp_path/"data/training/manifests/train.jsonl"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"audio_path":"C:/Bharat Voice Ai/data/training/sample.wav"}\n')
    before = manifest.read_bytes()
    result = manifest_audio_path("C:/Bharat Voice Ai/data/training/sample.wav",manifest,root=tmp_path,windows_host=False)
    assert result == str(tmp_path/"data/training/sample.wav")
    assert manifest.read_bytes() == before
    with pytest.raises(ValueError,match="outside"):
        manifest_audio_path("C:/elsewhere/sample.wav",manifest,root=tmp_path,windows_host=False)


def test_readable_chat_export_excludes_internal_messages_and_reasoning(tmp_path):
    source = tmp_path/"session.jsonl"
    events = [
        {"type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":"Move my project"}]}},
        {"type":"response_item","payload":{"type":"reasoning","summary":[{"text":"INTERNAL"}]}},
        {"type":"response_item","payload":{"type":"message","role":"developer","content":[{"type":"input_text","text":"INTERNAL"}]}},
        {"type":"response_item","payload":{"type":"message","role":"assistant","channel":"analysis","content":[{"type":"output_text","text":"INTERNAL"}]}},
        {"type":"response_item","payload":{"type":"message","role":"assistant","phase":"final_answer","content":[{"type":"output_text","text":"Transfer prepared"}]}}
    ]
    source.write_text("\n".join(json.dumps(event) for event in events))
    assert [message["text"] for message in visible_messages(source)] == ["Move my project","Transfer prepared"]


def test_restore_verifies_bytes_and_refuses_overwriting_existing_assets(tmp_path):
    source,project = tmp_path/"transfer",tmp_path/"project"
    (source/"payload/data").mkdir(parents=True)
    (source/"chat").mkdir()
    (source/"snapshot.json").write_text("{}")
    project.mkdir()
    (project/"pyproject.toml").write_text("# fixture")
    content = b"TEST_ENCRYPTED_MEDIA_PLACEHOLDER"
    (source/"payload/data/sample").write_bytes(content)
    (source/"transfer-manifest.json").write_text(json.dumps({"files":[{"path":"payload/data/sample","bytes":len(content),"sha256":hashlib.sha256(content).hexdigest()}]}))
    restore(source,project)
    assert (project/"data/sample").read_bytes() == content
    with pytest.raises(ValueError,match="already contains"):
        restore(source,project)
