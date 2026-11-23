"""Text frontend for Telugu Piper voices reading code-switched English."""
import re
import unicodedata

from pydantic import BaseModel, Field, field_validator, model_validator

_TOKENS = re.compile(r"\[\[[^\]]*\]\]|[A-Za-z]+|[\u0C00-\u0C7F]+|[^A-Za-z\u0C00-\u0C7F\[]+|\[")
_LETTERS = r"\w\u0C00-\u0C7F"


class Pronunciation(BaseModel):
    word: str = Field(min_length=1, max_length=60)
    say_as: str = Field(min_length=1, max_length=80)

    @field_validator("word", "say_as")
    @classmethod
    def validate_spelling(cls, value):
        value = unicodedata.normalize("NFC", value.strip())
        if not re.fullmatch(r"[A-Za-z\u0C00-\u0C7F0-9 '’-]+", value) or not any(c.isalpha() for c in value):
            raise ValueError("Use Telugu or English spellings, optionally with spaces or hyphens")
        return value


    @model_validator(mode="after")
    def preserve_language(self):
        if has_english(self.word) != has_english(self.say_as):
            raise ValueError("Write the pronunciation in the same language as the original word")
        return self


def apply_pronunciations(text, entries):
    if not entries:
        return text
    lookup = {entry.word.casefold(): entry.say_as for entry in entries}
    ordered = sorted(lookup, key=len, reverse=True)
    choices = "|".join(map(re.escape, ordered))
    return re.sub(
        rf"(?<![{_LETTERS}])(?:{choices})(?![{_LETTERS}])",
        lambda match: lookup[match.group().casefold()],
        unicodedata.normalize("NFC", text), flags=re.IGNORECASE,
    )


def spoken_spans(text):
    """Return ordered English/Telugu runs without rewriting their characters."""
    spans = []
    language = None
    buffer = []
    for token in _TOKENS.findall(text):
        first = token[0]
        if token.startswith("[[") or "\u0C00" <= first <= "\u0C7F":
            next_language = "te"
        elif first.isascii() and first.isalpha():
            next_language = "en"
        else:
            next_language = None
        if next_language and language and next_language != language:
            spans.append((language, "".join(buffer)))
            buffer = []
        if next_language:
            language = next_language
        buffer.append(token)
    if buffer:
        spans.append((language or "te", "".join(buffer)))
    return spans


def has_english(text):
    return any(language == "en" for language, _ in spoken_spans(text))
