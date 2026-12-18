"""Optional promotional reading plan; keep language, speaker and whole-word context."""
import re
from dataclasses import dataclass

from services.realtime_tts.phrases import split_phrases
from services.standard_voice.pronunciation import Pronunciation, apply_pronunciations

ACRONYMS = [Pronunciation(word=word, say_as=spelling) for word, spelling in (
    ("AI", "A I"), ("DND", "D N D"), ("API", "A P I"), ("UPI", "U P I"),
    ("ఏఐ", "ఏ ఐ"),
)]


@dataclass(frozen=True)
class ReadingPhrase:
    text: str
    gap_before: float


def reading_phrases(paragraph):
    pieces = []
    for phrase in split_phrases(paragraph, soft_limit=95, hard_limit=100):
        if (pieces and len(pieces[-1]) + len(phrase) + 1 <= 100
                and re.search(r'[.!?।][”"\u2019\u0027)]*$', pieces[-1])):
            pieces[-1] += " " + phrase
        else:
            pieces.append(phrase)
    return pieces


def reading_plan(text):
    text = apply_pronunciations(text, ACRONYMS)
    text = re.sub(r"(?<![\w\u200c\u200d])డీఎన్[\u200c\u200d]?డీ(?![\w\u200c\u200d])", "డీ ఎన్ డీ", text)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    result = []
    for paragraph in paragraphs:
        for index, phrase in enumerate(reading_phrases(paragraph)):
            if not result:
                gap = 0
            elif index == 0:
                gap = .36
            elif re.search(r'[!?][”"\u2019\u0027)]*$', result[-1].text):
                gap = .26
            elif re.search(r'[.।][”"\u2019\u0027)]*$', result[-1].text):
                gap = .20
            else:
                gap = .12
            result.append(ReadingPhrase(phrase, gap))
    if not result:
        raise ValueError("Text must contain spoken words")
    return result
