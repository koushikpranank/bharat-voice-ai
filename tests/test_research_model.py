from pathlib import Path

import pytest

torch = pytest.importorskip("torch",reason="Run the optional research CI job for scratch-model tests")

from research.model import BharatFlow, MelFeatures, encode_text  # noqa: E402
from research.training import train  # noqa: E402


@pytest.mark.parametrize("text",["నమస్కారం","ನಮಸ್ಕಾರ","നമസ്കാരം","नमस्ते","வணக்கம்"])
def test_byte_tokenization_preserves_each_script_without_unknown_characters(text):
    tokens = encode_text(text)
    assert bytes(token-3 for token in tokens[1:-1]).decode("utf-8") == text
    assert max(tokens) < 259


def test_real_optimizer_path_updates_text_and_reference_conditioning():
    torch.set_num_threads(2)
    config={"hidden":16,"heads":2,"layers":1,"n_mels":8,"max_text_tokens":64,"max_frames":32}
    model=BharatFlow(config,2)
    batch={"target":torch.randn(2,20,8),"target_lengths":torch.tensor([20,15]),
           "reference":torch.randn(2,12,8),"reference_lengths":torch.tensor([12,9]),
           "text":torch.tensor([encode_text("hello"),encode_text("world")]),
           "language":torch.tensor([0,1]),"speaker":torch.tensor([0,1])}
    loss,_=model.loss(batch)
    loss.backward()
    assert torch.isfinite(loss)
    assert model.text_embedding.weight.grad.abs().sum()>0
    assert model.reference_encoder.output.weight.grad.abs().sum()>0
    assert model.duration[-1].weight.grad.abs().sum()>0
    old=model.output.weight.detach().clone()
    torch.optim.AdamW(model.parameters(),lr=.001).step()
    assert not torch.equal(old,model.output.weight)


def test_feature_extraction_is_finite_for_real_waveform_values():
    waveform=.1*torch.sin(2*torch.pi*130*torch.arange(16000)/16000)
    features=MelFeatures()(waveform)
    assert features.shape[1] == 80
    assert torch.isfinite(features).all()


@pytest.mark.parametrize("steps", [0, -5])
def test_invalid_step_count_cannot_create_or_modify_a_run(tmp_path, steps):
    config = Path(__file__).resolve().parents[1]/"research/configs/local_smoke.yaml"
    destination = tmp_path/"new-run"
    with pytest.raises(ValueError, match="positive"):
        train(config, tmp_path/"missing-manifests", destination, steps_override=steps)
    assert not destination.exists()


def test_existing_checkpoint_is_preserved_when_resume_was_not_requested(tmp_path):
    config = Path(__file__).resolve().parents[1]/"research/configs/local_smoke.yaml"
    checkpoint = tmp_path/"checkpoint.pt"
    checkpoint.write_bytes(b"existing-checkpoint")
    with pytest.raises(ValueError, match="explicitly resume"):
        train(config, tmp_path/"missing-manifests", tmp_path)
    assert checkpoint.read_bytes() == b"existing-checkpoint"
