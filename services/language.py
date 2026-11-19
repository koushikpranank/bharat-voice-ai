import re
import unicodedata
from pathlib import Path
from typing import Literal

import yaml

Locale = Literal["hi-IN", "te-IN", "ta-IN", "kn-IN", "ml-IN"]
Style = Literal["neutral", "calm", "friendly", "empathetic", "questioning", "informative"]
LANGUAGES = yaml.safe_load((Path(__file__).resolve().parents[1] / "configs/languages.yaml").read_text(
    encoding="utf-8"))["languages"]


def normalize(text: str, locale: str):
    if locale not in LANGUAGES:
        raise ValueError("Unsupported language")
    # Preserve numbers and entities; pronunciation expansion needs native-reviewed dictionaries.
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()
