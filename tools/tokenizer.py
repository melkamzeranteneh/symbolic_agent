"""NLTK tokenization and stemming without downloaded corpora or models."""

import re

from nltk.stem import PorterStemmer
from nltk.tokenize import TreebankWordTokenizer


_TOKENIZER = TreebankWordTokenizer()
_STEMMER = PorterStemmer()
_ATOM_TOKEN_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def tokenize(text: str) -> list[str]:
    normalized = text.casefold().replace("’", "'")
    return _TOKENIZER.tokenize(normalized)


def normalize_token(token: str) -> str:
    return _STEMMER.stem(token.casefold().replace("’", "'"))


def normalize_tokens(tokens: list[str]) -> list[str]:
    return [normalize_token(token) for token in tokens]


def normalize_keyword(keyword: str) -> str:
    """Normalize a token or phrase into a safe MeTTa atom name."""
    tokens = normalize_tokens(tokenize(keyword))
    if not tokens or any(not _ATOM_TOKEN_RE.fullmatch(token) for token in tokens):
        return ""
    return "_".join(tokens)


def contains_sequence(tokens: list[str], phrase: list[str]) -> bool:
    if not phrase or len(phrase) > len(tokens):
        return False
    phrase_length = len(phrase)
    return any(
        tokens[index : index + phrase_length] == phrase
        for index in range(len(tokens) - phrase_length + 1)
    )
