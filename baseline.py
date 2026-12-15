"""Plain keyword classifier used as the fixed-workflow baseline."""

import re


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
    pattern = r"(?<!\w)" + re.escape(keyword).replace(r"\ ", r"\s+") + r"(?!\w)"
    return re.search(pattern, message, flags=re.IGNORECASE) is not None


def keyword_scores(message: str) -> dict[str, int]:
    """Count distinct matched rules for each category."""
    return {
        category: sum(_contains_keyword(message, keyword) for keyword in keywords)
        for category, keywords in CATEGORY_KEYWORDS.items()
    }


def extract_keywords(message: str) -> list[str]:
    """Return matched keyword rules in stable category/rule order."""
    return [
        keyword
        for keywords in CATEGORY_KEYWORDS.values()
        for keyword in keywords
        if _contains_keyword(message, keyword)
    ]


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
    if (
        scores["billing"]
        and (
            _contains_keyword(message, "login")
            or _contains_keyword(message, "log in")
        )
    ):
        return "technical"
    return max(CATEGORY_PRIORITY, key=lambda category: scores[category])