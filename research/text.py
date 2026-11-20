"""Checkpoint-specific text frontends. Stored transcripts are never rewritten."""
import importlib.metadata
import threading
from functools import lru_cache

_lock = threading.Lock()
_phonemizer = None
PHONEMIZER_VERSION = "1.8.0"


@lru_cache(maxsize=32768)
def phonetic_text(text, language):
    global _phonemizer
    from piper.phonemize_espeak import EspeakPhonemizer
    if importlib.metadata.version("piper-tts") != PHONEMIZER_VERSION:
        raise ValueError("Use the checkpoint's pinned Piper/eSpeak frontend")
    with _lock:
        if _phonemizer is None:
            _phonemizer = EspeakPhonemizer()
        sentences = _phonemizer.phonemize(language.split("-")[0], text)
    output = " ".join("".join(sentence) for sentence in sentences).strip()
    if not output:
        raise ValueError("Phonemizer returned no symbols for this text/language")
    return output


def tokenize(text, language, config):
    kind = config.get("text_frontend", "utf8_bytes")
    if kind == "espeak_ipa_bytes":
        text = phonetic_text(text, language)
    elif kind != "utf8_bytes":
        raise ValueError("Unknown checkpoint text frontend")
    return [1, *[byte+3 for byte in text.encode("utf-8")], 2]
