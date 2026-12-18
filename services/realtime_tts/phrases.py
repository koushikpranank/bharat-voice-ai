"""Natural phrase boundaries; retain both scripts and complete words/identifiers."""
import re


def split_phrases(text, soft_limit=60, hard_limit=100):
    words = re.findall(r"\S+", text)
    if not words:
        raise ValueError("Text must contain spoken words")
    phrases, current = [], []
    for word in words:
        if len(word) > hard_limit:
            raise ValueError("An unbroken word exceeds the phrase limit; add natural spaces")
        size = sum(map(len, current)) + len(current) + len(word)
        if current and size > hard_limit:
            phrases.append(" ".join(current))
            current = []
        current.append(word)
        size = sum(map(len, current)) + len(current) - 1
        # Only break at whitespace; punctuation inside URLs or decimals stays intact.
        terminal = bool(re.search(r'[.!?।][”"\u2019\u0027)]*$', word))
        clause = bool(re.search(r'[,;:—][”"\u2019\u0027)]*$', word))
        if terminal or (size >= soft_limit and clause) or size >= soft_limit:
            phrases.append(" ".join(current))
            current = []
    if current:
        phrases.append(" ".join(current))
    return phrases
