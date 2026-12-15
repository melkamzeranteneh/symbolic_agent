"""Small, isolated subprocess interface to the prepared PeTTa runtime."""

import math
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Literal, TypedDict

from baseline import CATEGORY_KEYWORDS, CATEGORY_PRIORITY, SYNONYM_KEYWORDS


PettaStatus = Literal["ok", "empty", "error"]


class PettaAtom(TypedDict):
    predicate: str
    case_id: str
    value: str
    strength: float
    confidence: float


class PettaQueryResult(TypedDict):
    status: PettaStatus
    results: list[PettaAtom]
    error: str


class CaseSearchResult(TypedDict):
    status: PettaStatus
    case_ids: list[str]
    error: str


_CASE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_ATOM_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_MARKER_RE = re.compile(r'^"QUERY_(\d+)"$')
_ATOM_RE = re.compile(
    rf"\((?P<atom>\((?P<predicate>[A-Za-z][A-Za-z0-9_-]*)"
    rf"\s+(?P<case_id>[A-Za-z0-9_]+)\s+(?P<value>[A-Za-z0-9_-]+)\))"
    rf"\s+\(stv\s+(?P<strength>{_NUMBER})\s+(?P<confidence>{_NUMBER})\)\)"
)
_KEYWORD_ATOMS = {
    keyword.replace(" ", "_")
    for keywords in CATEGORY_KEYWORDS.values()
    for keyword in keywords
} | {atom for _, atom in SYNONYM_KEYWORDS}
_CATEGORIES = frozenset(CATEGORY_KEYWORDS)
_PREDICATES = frozenset({"category", "queue"})


def _error(message: str) -> PettaQueryResult:
    return {"status": "error", "results": [], "error": message}


class PettaExecutionError(RuntimeError):
    pass


def _metta_atom(value: str) -> str:
    return value.replace(" ", "_")


class PettaEngine:
    """Runs category and queue goals against the repository's PeTTa setup."""

    def __init__(
        self,
        project_root: Path | None = None,
        timeout: float = 20.0,
        cases_path: Path | None = None,
    ):
        self.project_root = project_root or Path(__file__).resolve().parents[1]
        self.petta_dir = self.project_root / "PeTTa"
        self.kb_dir = self.project_root / "kb"
        self.cases_path = cases_path or self.kb_dir / "cases.metta"
        self.timeout = timeout

    def query(
        self,
        case_id: str,
        keywords: list[str],
        goals: list[tuple[str, str | None]] | None = None,
    ) -> PettaQueryResult:
        """Return PLN atoms for category goals, or explicitly report empty/error."""
        validation_error = self._validate_request(case_id, keywords, goals)
        if validation_error:
            return _error(validation_error)

        query_goals = goals or [
            ("category", category) for category in CATEGORY_PRIORITY
        ]
        try:
            prelude, rules, cases = self._load_knowledge_base()
        except OSError as exc:
            return _error(f"Could not read the PeTTa knowledge base: {exc}")

        current_facts = "\n".join(
            f"(= (keyword {case_id} {_metta_atom(keyword)}) (stv 1.0 0.9))"
            for keyword in dict.fromkeys(keywords)
        )
        query_lines = self._render_queries(case_id, query_goals)
        program = "\n".join((prelude, rules, cases, current_facts, query_lines))

        try:
            output = self._execute_program(program)
        except PettaExecutionError as exc:
            return _error(str(exc))

        return self._parse_output(output, case_id, query_goals)

    def find_cases_by_keyword(self, keyword: str) -> CaseSearchResult:
        """Find stored case IDs using a PeTTa AtomSpace match query."""
        atom = _metta_atom(keyword)
        if atom not in _KEYWORD_ATOMS:
            return {
                "status": "error",
                "case_ids": [],
                "error": f"Unknown keyword: {keyword!r}",
            }
        try:
            prelude, rules, cases = self._load_knowledge_base()
        except OSError as exc:
            return {
                "status": "error",
                "case_ids": [],
                "error": f"Could not read the PeTTa knowledge base: {exc}",
            }
        program = "\n".join(
            (
                prelude,
                rules,
                cases,
                '!(println! "CASE_MATCHES")',
                "!(println! "
                f"(collapse (match &self (case-keyword $case {atom}) (case $case))))",
            )
        )
        try:
            output = self._execute_program(program)
        except PettaExecutionError as exc:
            return {"status": "error", "case_ids": [], "error": str(exc)}

        marker = '"CASE_MATCHES"'
        lines = output.splitlines()
        try:
            marker_index = lines.index(marker)
        except ValueError:
            return {
                "status": "error",
                "case_ids": [],
                "error": "PeTTa did not return the case-search marker",
            }
        if marker_index + 1 >= len(lines):
            return {
                "status": "error",
                "case_ids": [],
                "error": "PeTTa returned no case-search result",
            }
        payload = lines[marker_index + 1].strip()
        if payload == "()":
            return {"status": "empty", "case_ids": [], "error": ""}
        case_ids = re.findall(r"\(case ([A-Za-z0-9_]+)\)", payload)
        if not case_ids:
            return {
                "status": "error",
                "case_ids": [],
                "error": f"Could not parse PeTTa case-search result: {payload}",
            }
        return {
            "status": "ok",
            "case_ids": list(dict.fromkeys(case_ids)),
            "error": "",
        }

    def _load_knowledge_base(self) -> tuple[str, str, str]:
        prelude = (self.kb_dir / "pln_prelude.metta").read_text(encoding="utf-8")
        rules = (self.kb_dir / "rules.metta").read_text(encoding="utf-8")
        cases = self.cases_path.read_text(encoding="utf-8")
        return prelude, rules, cases

    def _execute_program(self, program: str) -> str:
        run_script = self.petta_dir / "run.sh"
        if not run_script.is_file():
            raise PettaExecutionError(f"PeTTa runner was not found: {run_script}")
        try:
            with tempfile.TemporaryDirectory(
                prefix="symbolic-agent-", dir=self.petta_dir
            ) as temporary_directory:
                program_path = Path(temporary_directory) / "query.metta"
                program_path.write_text(program, encoding="utf-8")
                completed = subprocess.run(
                    ["sh", "run.sh", str(program_path), "-s"],
                    cwd=self.petta_dir,
                    env={
                        **os.environ,
                        "LANG": "C.UTF-8",
                        "LC_ALL": "C.UTF-8",
                    },
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    check=False,
                )
        except subprocess.TimeoutExpired as exc:
            detail = self._text(exc.stderr).strip()
            message = f"PeTTa query timed out after {self.timeout:g} seconds"
            raise PettaExecutionError(
                f"{message}: {detail}" if detail else message
            ) from exc
        except OSError as exc:
            raise PettaExecutionError(f"Could not run PeTTa: {exc}") from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip()
            message = f"PeTTa exited with status {completed.returncode}"
            raise PettaExecutionError(
                f"{message}: {detail}" if detail else message
            )
        return completed.stdout

    @staticmethod
    def _text(value: str | bytes | None) -> str:
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return value or ""

    @staticmethod
    def _validate_request(
        case_id: str,
        keywords: list[str],
        goals: list[tuple[str, str | None]] | None,
    ) -> str:
        if not _CASE_ID_RE.fullmatch(case_id):
            return f"Invalid PeTTa case identifier: {case_id!r}"
        unknown_keywords = [
            keyword
            for keyword in keywords
            if _metta_atom(keyword) not in _KEYWORD_ATOMS
        ]
        if unknown_keywords:
            return f"Unknown PeTTa keyword(s): {unknown_keywords!r}"
        if goals is not None and not goals:
            return "At least one PeTTa query goal is required"
        for predicate, value in goals or []:
            if predicate not in _PREDICATES:
                return f"Unsupported PeTTa query predicate: {predicate!r}"
            if value is not None and not _ATOM_NAME_RE.fullmatch(value):
                return f"Invalid PeTTa query value: {value!r}"
            if predicate == "category" and value not in _CATEGORIES:
                return f"Unknown support category in query: {value!r}"
        return ""

    @staticmethod
    def _render_queries(
        case_id: str, goals: list[tuple[str, str | None]]
    ) -> str:
        lines: list[str] = []
        for index, (predicate, value) in enumerate(goals):
            target = value or "$value"
            lines.extend(
                (
                    f'!(println! "QUERY_{index}")',
                    f"!(println! (? ({predicate} {case_id} {target})))",
                )
            )
        return "\n".join(lines)

    @staticmethod
    def _parse_output(
        output: str,
        case_id: str,
        goals: list[tuple[str, str | None]],
    ) -> PettaQueryResult:
        lines = output.splitlines()
        results: list[PettaAtom] = []
        marker_count = 0

        for line_index, line in enumerate(lines):
            marker = _MARKER_RE.fullmatch(line.strip())
            if marker is None:
                continue
            goal_index = int(marker.group(1))
            if goal_index != marker_count or goal_index >= len(goals):
                return _error("PeTTa returned unexpected or out-of-order query markers")
            marker_count += 1
            if line_index + 1 >= len(lines):
                return _error(f"PeTTa returned no output for query {goal_index}")

            payload = lines[line_index + 1].strip()
            if payload == "()":
                continue
            matches = list(_ATOM_RE.finditer(payload))
            if not matches:
                return _error(
                    f"Could not parse PeTTa result for query {goal_index}: {payload}"
                )

            expected_predicate, expected_value = goals[goal_index]
            for match in matches:
                strength = float(match.group("strength"))
                confidence = float(match.group("confidence"))
                if (
                    match.group("predicate") != expected_predicate
                    or match.group("case_id") != case_id
                    or (
                        expected_value is not None
                        and match.group("value") != expected_value
                    )
                    or not math.isfinite(strength)
                    or not math.isfinite(confidence)
                    or not 0.0 <= strength <= 1.0
                    or not 0.0 <= confidence <= 1.0
                ):
                    return _error(
                        f"PeTTa returned an invalid truth value or atom: {payload}"
                    )
                results.append(
                    {
                        "predicate": expected_predicate,
                        "case_id": case_id,
                        "value": match.group("value"),
                        "strength": strength,
                        "confidence": confidence,
                    }
                )

        if marker_count != len(goals):
            return _error(
                f"PeTTa returned {marker_count} of {len(goals)} query results"
            )
        if not results:
            return {"status": "empty", "results": [], "error": ""}
        return {"status": "ok", "results": results, "error": ""}