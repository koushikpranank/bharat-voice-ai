import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from pydantic import Field, model_validator

from services.standard_voice.pronunciation import Pronunciation

VOWELS = {
    "a": ("అ", ""), "aa": ("ఆ", "ా"), "i": ("ఇ", "ి"), "ii": ("ఈ", "ీ"),
    "u": ("ఉ", "ు"), "uu": ("ఊ", "ూ"), "ri": ("ఋ", "ృ"), "rri": ("ౠ", "ౄ"),
    "li": ("ఌ", "ౢ"), "lli": ("ౡ", "ౣ"), "e": ("ఎ", "ె"), "ae": ("ఏ", "ే"),
    "ai": ("ఐ", "ై"), "o": ("ఒ", "ొ"), "oe": ("ఓ", "ో"), "au": ("ఔ", "ౌ"),
}
VOWEL_ALIASES = {
    **{key: key for key in VOWELS}, "ee": "ii", "oo": "uu", "ei": "ae", "oa": "oe", "ou": "au",
}
VOWEL_TOKENS = tuple(sorted(VOWEL_ALIASES, key=lambda token: (-len(token), token)))
INDEPENDENT_VOWELS = {value[0]: key for key, value in VOWELS.items()}
VOWEL_SIGNS = {value[1]: key for key, value in VOWELS.items() if value[1]}
CONSONANTS = {
    **dict.fromkeys("కఖ", ("k", "kh")), **dict.fromkeys("గఘ", ("g", "gh")), "ఙ": ("ng",),
    **dict.fromkeys("చఛ", ("ch", "chh", "c")), **dict.fromkeys("జఝ", ("j", "jh")), "ఞ": ("ny", "n"),
    **dict.fromkeys("టఠతథ", ("t", "th")), **dict.fromkeys("డఢదధ", ("d", "dh")),
    **dict.fromkeys("ణన", ("n",)), **dict.fromkeys("పఫ", ("p", "ph", "f")),
    **dict.fromkeys("బభ", ("b", "bh")), "మ": ("m",), "య": ("y",),
    **dict.fromkeys("రఱ", ("r",)), **dict.fromkeys("లళ", ("l",)), "వ": ("v", "w"),
    **dict.fromkeys("శషస", ("s", "sh")), "హ": ("h",), "ౘ": ("ts",), "ౙ": ("dz",), "ౚ": ("r",),
}
MARKS = {"ం": ("m", "n", "ng", "ny"), "ఁ": ("m", "n", "ng", "ny"), "ః": ("h",)}


@dataclass
class TeluguUnit:
    letter: str
    vowel: str | None


def source_units(word):
    units = []
    for char in word:
        if char in CONSONANTS:
            units.append(TeluguUnit(char, "a"))
        elif char in INDEPENDENT_VOWELS:
            units.append(TeluguUnit(char, INDEPENDENT_VOWELS[char]))
        elif char in MARKS:
            units.append(TeluguUnit(char, None))
        elif char in VOWEL_SIGNS or char == "్":
            if not units or units[-1].letter not in CONSONANTS or units[-1].vowel != "a":
                raise ValueError("Use Telugu spelling for this word's pronunciation; its letter form is not supported by phonetic hints")
            units[-1].vowel = None if char == "్" else VOWEL_SIGNS[char]
        else:
            raise ValueError("Use Telugu spelling for this word's pronunciation; its letter form is not supported by phonetic hints")
    return units


def vowel_for(token, unit):
    key = VOWEL_ALIASES[token]
    if token == "e" and unit.vowel in ("e", "ae"):
        return unit.vowel
    if token == "o" and unit.vowel in ("o", "oe"):
        return unit.vowel
    return key


def convert_word(word, hint):
    units = source_units(word)
    compact, boundaries = "", set()
    for part in re.split(r"([ '\u2019\-\u2010-\u2015]+)", hint):
        if not part:
            continue
        if re.fullmatch(r"[ '\u2019\-\u2010-\u2015]+", part):
            boundaries.add(len(compact))
        else:
            compact += part.lower()
    limits = [min((edge for edge in boundaries if edge > position), default=len(compact))
              for position in range(len(compact) + 1)]

    def matches(token, position):
        return position + len(token) <= limits[position] and compact.startswith(token, position)

    @lru_cache(maxsize=None)
    def resolve(index, position):
        if index == len(units):
            return ("",) if position == len(compact) else ()
        unit = units[index]
        results = []
        if unit.letter in INDEPENDENT_VOWELS:
            prefixes = [("", "")]
        else:
            prefixes = [(token, unit.letter) for token in CONSONANTS.get(unit.letter, MARKS.get(unit.letter, ()))
                        if matches(token, position)]
        for prefix, letter in prefixes:
            start = position + len(prefix)
            if unit.vowel is None:
                suffix = "్" if unit.letter in CONSONANTS else ""
                results.extend(letter + suffix + rest for rest in resolve(index + 1, start))
                results = list(dict.fromkeys(results))
                if len(results) > 1:
                    return tuple(results[:2])
                continue
            for token in VOWEL_TOKENS:
                if not matches(token, start):
                    continue
                vowel = vowel_for(token, unit)
                rendered = letter + VOWELS[vowel][1] if letter else VOWELS[vowel][0]
                results.extend(rendered + rest for rest in resolve(index + 1, start + len(token)))
                results = list(dict.fromkeys(results))
                if len(results) > 1:
                    return tuple(results[:2])
        return tuple(results)

    results = resolve(0, 0)
    if len(results) > 1:
        raise ValueError("Ambiguous vowel grouping in this hint; add syllable hyphens, for example a-ai versus aa-i")
    if not results:
        suggested = "-".join(
            INDEPENDENT_VOWELS[unit.letter] if unit.letter in INDEPENDENT_VOWELS
            else CONSONANTS.get(unit.letter, MARKS.get(unit.letter))[0] + (unit.vowel or "")
            for unit in units
        )
        raise ValueError(f"This hint does not match the Telugu word's consonants and syllables. Try {suggested}, or enter Telugu spelling")
    return unicodedata.normalize("NFC", results[0])


def telugu_from_hint(word, hint):
    if not re.fullmatch(r"[A-Za-z '\u2019\-\u2010-\u2015]+", hint) or not re.search(r"[A-Za-z]", hint):
        raise ValueError("Use Latin letters and optional syllable hyphens for a Telugu phonetic hint, for example na-mas-KAA-ram")
    words = word.split()
    hints = hint.split() if len(words) > 1 else [hint]
    if len(words) != len(hints):
        raise ValueError("Separate words with spaces and syllables with hyphens; use one hint per Telugu word")
    return " ".join(convert_word(native, spoken) for native, spoken in zip(words, hints, strict=True))


class InputPronunciation(Pronunciation):
    phonetic_hint: str | None = Field(default=None, max_length=80, exclude=True)

    @model_validator(mode="before")
    @classmethod
    def resolve_hint(cls, value):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        value.pop("phonetic_hint", None)
        word, hint = value.get("word"), value.get("say_as")
        if not isinstance(word, str) or not isinstance(hint, str) or len(word) > 60 or len(hint) > 80:
            return value
        word, hint = unicodedata.normalize("NFC", word.strip()), hint.strip()
        has_telugu = any("\u0c00" <= char <= "\u0c7f" and char.isalpha() for char in word)
        if has_telugu and re.search(r"[A-Za-z]", word) and not re.search(r"[\u0c00-\u0c7f]", hint):
            raise ValueError("Use separate pronunciation rules for Telugu and English words")
        if re.fullmatch(r"[\u0c00-\u0c7f ]+", word) and re.search(r"[A-Za-z]", hint):
            value.update(word=word, say_as=telugu_from_hint(word, hint), phonetic_hint=hint)
        return value
