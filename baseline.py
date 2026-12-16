"""Plain keyword classifier used as the fixed-workflow baseline."""

from tools.tokenizer import contains_sequence, normalize_tokens, tokenize


CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "technical": (
        "app",
        "crash",
        "error",
        "bug",
        "login",
        "log in",
        "password",
        "not working",
        "freeze",
        "load",
    ),
    "billing": (
        "charge",
        "charged",
        "invoice",
        "refund",
        "payment",
        "pay",
        "bill",
        "subscription",
    ),
    "shipping": (
        "shipping",
        "shipment",
        "delivery",
        "tracking",
        "package",
        "order",
    ),
    "complaint": (
        "unacceptable",
        "worst",
        "terrible",
        "complaint",
        "angry",
    ),
    "general": (
        "opening hours",
        "hours",
        "contact",
        "where",
        "when",
    ),
}

# Earlier categories win ties. Technical is first because issues preventing a
# customer from completing a payment need troubleshooting before billing advice.
CATEGORY_PRIORITY = ("technical", "billing", "shipping", "complaint", "general")

def _contains_keyword(message: str, keyword: str) -> bool:
    return contains_sequence(tokenize(message), tokenize(keyword))


def keyword_scores(message: str) -> dict[str, int]:
    """Count distinct matched rules for each category."""
    return {
        category: sum(_contains_keyword(message, keyword) for keyword in keywords)
        for category, keywords in CATEGORY_KEYWORDS.items()
    }


def extract_keywords(message: str) -> list[str]:
    """Return exact, token-boundary keyword matches in stable order."""
    return [
        keyword
        for keywords in CATEGORY_KEYWORDS.values()
        for keyword in keywords
        if _contains_keyword(message, keyword)
    ]


def extract_normalized_keywords(message: str) -> list[str]:
    """Match inflected message terms to canonical keyword forms."""
    tokens = normalize_tokens(tokenize(message))
    matched = extract_keywords(message)
    seen_forms = {
        tuple(normalize_tokens(tokenize(keyword))) for keyword in matched
    }
    for keywords in CATEGORY_KEYWORDS.values():
        for keyword in keywords:
            form = tuple(normalize_tokens(tokenize(keyword)))
            if form in seen_forms or not contains_sequence(tokens, list(form)):
                continue
            matched.append(keyword)
            seen_forms.add(form)
    return matched


def is_urgent(message: str) -> bool:
    return _contains_keyword(message, "urgent")


def classify(message: str) -> str:
    """Classify a message, returning ``escalate`` for urgent requests."""
    if is_urgent(message):
        return "escalate"

    return classify_category(message)


def classify_category(message: str) -> str:
    """Choose a support category using keyword counts and explicit tie policy."""
    scores = keyword_scores(message)
    if not any(scores.values()):
        return "general"
    return max(CATEGORY_PRIORITY, key=lambda category: scores[category])