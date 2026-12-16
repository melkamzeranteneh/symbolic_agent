"""NLTK tokenization and stemming without downloaded corpora or models."""

from nltk.stem import PorterStemmer
from nltk.tokenize import TreebankWordTokenizer


_TOKENIZER = TreebankWordTokenizer()
_STEMMER = PorterStemmer()


def tokenize(text: str) -> list[str]:
    normalized = text.casefold().replace("’", "'")
    return _TOKENIZER.tokenize(normalized)


def normalize_token(token: str) -> str:
    return _STEMMER.stem(token.casefold().replace("’", "'"))


def normalize_tokens(tokens: list[str]) -> list[str]:
    return [normalize_token(token) for token in tokens]


def contains_sequence(tokens: list[str], phrase: list[str]) -> bool:
    if not phrase or len(phrase) > len(tokens):
        return False
    phrase_length = len(phrase)
    return any(
        tokens[index : index + phrase_length] == phrase
        for index in range(len(tokens) - phrase_length + 1)
    )
