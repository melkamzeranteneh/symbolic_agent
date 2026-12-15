"""Deterministic mock customer and service lookups for enrichment."""

import re
from typing import Literal, TypedDict


LookupStatus = Literal["ok", "empty", "error"]


class LookupResult(TypedDict):
    status: LookupStatus
    data: dict[str, list[str] | str]
    error: str


_CUSTOMER_HISTORY: dict[str, dict[str, list[str] | str]] = {
    "1042": {
        "summary": "The customer's latest order is in transit.",
        "keywords": ["shipping", "tracking"],
    },
    "2048": {
        "summary": "The customer has a pending refund request.",
        "keywords": ["refund"],
    },
}
_SERVICE_STATUS: dict[str, dict[str, list[str] | str]] = {
    "503": {
        "summary": "The account service is currently unavailable.",
        "keywords": ["app", "crash"],
    },
}


def _lookup(
    message: str,
    pattern: re.Pattern[str],
    records: dict[str, dict[str, list[str] | str]],
    *,
    force_error: bool,
) -> LookupResult:
    if force_error:
        return {
            "status": "error",
            "data": {},
            "error": "Failure injected for enrichment test",
        }
    match = pattern.search(message)
    if match is None or match.group(1) not in records:
        return {"status": "empty", "data": {}, "error": ""}
    return {"status": "ok", "data": records[match.group(1)], "error": ""}


def lookup_customer_history(message: str, *, force_error: bool = False) -> LookupResult:
    return _lookup(
        message,
        re.compile(r"\bcustomer[-_ ]?(\d+)\b", re.IGNORECASE),
        _CUSTOMER_HISTORY,
        force_error=force_error,
    )


def lookup_service_status(message: str, *, force_error: bool = False) -> LookupResult:
    return _lookup(
        message,
        re.compile(r"\bservice[-_ ]?(\d+)\b", re.IGNORECASE),
        _SERVICE_STATUS,
        force_error=force_error,
    )