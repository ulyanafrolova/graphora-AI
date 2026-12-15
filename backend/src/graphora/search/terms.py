"""Terms of the lexical index: identifiers split into words, a light English stemmer, stop words and field weights
(specs/023-semantic-search research R4)."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable

FIELD_WEIGHT = 3

_ENGLISH = frozenset(
    "a an and are as at be been but by can do does for has have how if in into is it its of on or so that the "
    "their then there these they to was we were what when where which who why will with you your".split()
)
_KEYWORDS = frozenset(
    "def class import from return const let var public private protected static using namespace function self "
    "this new true false none null void async await export default".split()
)
_EXTENSIONS = frozenset("py pyi ts tsx js jsx mjs cjs cs csproj md mdx json yaml yml toml txt cfg ini".split())
STOP_WORDS = _ENGLISH | _KEYWORDS | _EXTENSIONS

_WORD = re.compile(r"\w+")
# Camel case splits at ASCII capitals only; any other letter continues a part, so `hasła` and `Łódź` stay whole.
_PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[^\W\d_A-Z]+|[A-Z]+|\d+")


def split_identifier(word: str) -> list[str]:
    """`getHTTPResponse2` → get, http, response, 2; separators are anything that is not a letter or digit."""
    parts: list[str] = []
    for chunk in re.split(r"[\W_]+", word):
        parts.extend(p.lower() for p in _PART.findall(chunk))
    return parts


def stem(word: str) -> str:
    """Plain English suffixes only, for ASCII words: passwords → password, hashed → hash, retries → retry."""
    if not word.isascii() or not word.isalpha() or len(word) <= 3:
        return word
    if word.endswith(("ies", "ied")) and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("sses"):
        return word[:-2]
    if word.endswith("ing") and len(word) - 3 >= 4:
        return word[:-3]
    if word.endswith("ed") and len(word) - 2 >= 3 and not word.endswith("eed"):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokens(text: str) -> list[str]:
    """Terms of a text in order: each word's stemmed parts, then the whole identifier when it has several parts.
    Keywords and English function words are dropped as whole words; inside identifiers only the English ones are."""
    out: list[str] = []
    for word in _WORD.findall(text):
        parts = split_identifier(word)
        if not parts:
            continue
        if len(parts) == 1:
            if parts[0] in STOP_WORDS:
                continue
            term = stem(parts[0])
            if len(term) > 1:
                out.append(term)
            continue
        out.extend(stem(p) for p in parts if p not in _ENGLISH and len(p) > 1)
        out.append(word.lower())
    return out


def query_terms(query: str) -> list[str]:
    return sorted(set(tokens(query)))


def counts(name: str | None, path: str, body: Iterable[str]) -> Counter[str]:
    weighted: Counter[str] = Counter()
    for text in ([name] if name else []) + [path]:
        for term in tokens(text):
            weighted[term] += FIELD_WEIGHT
    for line in body:
        weighted.update(tokens(line))
    return weighted


def piece_terms(name: str | None, path: str, body: Iterable[str]) -> str:
    """Sorted `term:count` pairs; name and path terms count FIELD_WEIGHT times, body terms once."""
    return " ".join(f"{term}:{n}" for term, n in sorted(counts(name, path, body).items()))


def parse_terms(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for pair in text.split():
        term, _, n = pair.rpartition(":")
        out[term] = int(n)
    return out
