"""Bounded English text features for authorized, already-extracted text."""
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from engines.paperless_ngx._snowball_stopwords import ENGLISH

MAX_CHARACTERS = 100_000
MAX_FEATURES = 256
MAX_TOKEN_LENGTH = 64
_STOP = frozenset(ENGLISH)
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)

@dataclass(frozen=True)
class Term:
    text: str
    count: int

def english_features(text: str, *, max_features: int = 32) -> tuple[Term, ...]:
    """Return frequency-ranked candidate terms, not classification decisions.

    Reject oversize input rather than silently truncating. No I/O, network,
    model loading, permission checks or language detection. Only use text
    authorized for the requesting workspace; results may contain private data.
    """
    if not isinstance(text, str) or len(text) > MAX_CHARACTERS:
        raise ValueError("Expected bounded text")
    if type(max_features) is not int or not 1 <= max_features <= MAX_FEATURES:
        raise ValueError("Invalid feature limit")
    normalized = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    if len(normalized) > MAX_CHARACTERS:
        raise ValueError("Normalized text exceeds limit")
    counts = Counter()
    for match in _WORD.finditer(normalized):
        token = match.group()
        if len(token) > MAX_TOKEN_LENGTH or token in _STOP or not any(c.isalpha() for c in token):
            continue
        counts[token] += 1
    return tuple(Term(token, count) for token, count in
                 sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:max_features])
