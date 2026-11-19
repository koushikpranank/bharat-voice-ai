from types import SimpleNamespace

import pytest

from services.whisper_decoder import FullContextDecoder


class HalfContextEngine:
    """Reproduce the installed CTranslate2 Whisper output-budget calculation."""
    is_multilingual = True

    def generate(self, features, prompts, *, max_length, **options):
        return [SimpleNamespace(tokens=list(range(min(300, max_length // 2, max_length - len(prompt)))))
                for prompt in prompts]


def test_regional_sentence_longer_than_224_tokens_is_not_cut_off():
    engine = HalfContextEngine()
    prompt = [[1, 2, 3]]
    assert len(engine.generate(None, prompt, max_length=448)[0].tokens) == 224
    decoder = FullContextDecoder(engine)
    assert len(decoder.generate(None, prompt, max_length=448)[0].tokens) == 300
    assert decoder.is_multilingual is True


@pytest.mark.parametrize("prompt_length", [3, 4, 50, 224, 228, 300])
def test_spelling_hints_and_output_cannot_overflow_whisper_context(prompt_length):
    output = FullContextDecoder(HalfContextEngine()).generate(None, [list(range(prompt_length))], max_length=448)
    assert prompt_length + len(output[0].tokens) <= 448


def test_explicit_smaller_decode_limit_is_respected():
    output = FullContextDecoder(HalfContextEngine()).generate(None, [[1, 2, 3]], max_length=100)
    assert len(output[0].tokens) == 97


def test_prompt_that_fills_context_fails_before_engine_generation():
    with pytest.raises(ValueError, match="decoder context"):
        FullContextDecoder(HalfContextEngine()).generate(None, [list(range(448))], max_length=448)
