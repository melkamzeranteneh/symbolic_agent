"""Persistence and retrieval for explicitly confirmed customer-service cases."""

import fcntl
import os
import re
from pathlib import Path

from baseline import CATEGORY_KEYWORDS
from tools.petta import PettaEngine
from tools.tokenizer import normalize_keyword


_CASE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_ATOM_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_VALID_CATEGORIES = frozenset(CATEGORY_KEYWORDS)
_VALID_KEYWORDS = {
    normalize_keyword(keyword)
    for keywords in CATEGORY_KEYWORDS.values()
    for keyword in keywords
}


class CaseMemory:
    """Append-only confirmed case store backed by MeTTa atoms."""

    def __init__(self, path: Path | None = None):
        project_root = Path(__file__).resolve().parents[1]
        self.path = path or project_root / "kb" / "cases.metta"
        self.engine = PettaEngine(cases_path=self.path)

    def save_case(
        self, case_id: str, keywords: list[str], confirmed_category: str
    ) -> bool:
        """Append one case atom set; return False when the ID is already stored."""
        self._validate_case(case_id, keywords, confirmed_category)
        normalized_keywords = []
        for keyword in keywords:
            normalized = normalize_keyword(keyword)
            if normalized in _VALID_KEYWORDS:
                normalized_keywords.append(normalized)
        unique_keywords = list(
            dict.fromkeys(normalized_keywords)
        )
        atoms = [
            f"!(add-atom &self (case {case_id}))",
            *(
                f"!(add-atom &self (case-keyword {case_id} {keyword}))"
                for keyword in unique_keywords
            ),
            f"!(add-atom &self (case-category {case_id} {confirmed_category}))",
        ]
        block = "\n".join(atoms) + "\n"

        with self.path.open("a+", encoding="utf-8") as cases_file:
            fcntl.flock(cases_file.fileno(), fcntl.LOCK_EX)
            try:
                cases_file.seek(0)
                existing = cases_file.read()
                if f"(case {case_id})" in existing:
                    return False
                cases_file.seek(0, 2)
                if existing and not existing.endswith("\n"):
                    cases_file.write("\n")
                cases_file.write(block)
                cases_file.flush()
                os.fsync(cases_file.fileno())
                return True
            finally:
                fcntl.flock(cases_file.fileno(), fcntl.LOCK_UN)

    def find_by_keyword(self, keyword: str) -> list[str]:
        """Return case IDs matching a normalized token or phrase."""
        result = self.engine.find_cases_by_keyword(keyword)
        if result["status"] == "error":
            raise RuntimeError(f"Case lookup failed: {result['error']}")
        return result["case_ids"]

    @staticmethod
    def _validate_case(case_id: str, keywords: list[str], category: str) -> None:
        if not _CASE_ID_RE.fullmatch(case_id):
            raise ValueError(f"Invalid case identifier: {case_id!r}")
        if category not in _VALID_CATEGORIES:
            raise ValueError(f"Invalid confirmed support category: {category!r}")
        unknown = [
            keyword
            for keyword in keywords
            if not _ATOM_RE.fullmatch(normalize_keyword(keyword))
        ]
        if unknown:
            raise ValueError(f"Invalid case keyword(s): {unknown!r}")
