from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

SPACING_RULES = frozenset({"ETD001", "ETD002", "ETD003"})
DOCSTRING_RULES = frozenset({"ETD101", "ETD102", "ETD103", "ETD104", "ETD105", "ETD106", "ETD107", "ETD108", "ETD109", "ETD110"})
ALL_RULES = SPACING_RULES | DOCSTRING_RULES


class Severity(str, Enum):
    """
    Diagnostic severity.

    #### Members
    - `ERROR` — A diagnostic which fails the check.
    - `WARNING` — A diagnostic which draws attention without failing the check.
    """

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class Violation:
    """---
    Represents a style diagnostic.

    #### Attributes
    - path: `str` — The displayed path to the source file.
    - line: `int` — The source line containing the diagnostic.
    - code: `str` — The rule which produced the diagnostic.
    - message: `str` — The diagnostic message.
    - severity: `Severity = Severity.ERROR` — Whether the diagnostic fails the check.
    """

    path: str
    line: int
    code: str
    message: str
    severity: Severity = Severity.ERROR

    def __str__(self) -> str:
        """Format the diagnostic for display."""

        prefix = "warning " if self.severity is Severity.WARNING else ""

        return f"{self.path}:{self.line}: {prefix}{self.code} {self.message}"


def normalise_select(select: Iterable[str] | str | None) -> frozenset[str]:
    """---
    Normalize a rule selection.

    #### Arguments
    - select: `Iterable[str] | str | None` — Rule codes or comma-separated rule groups. If `None`, all rules are selected.

    #### Returns
    - `frozenset[str]` — The normalized rule selection.

    #### Raises
    - `ValueError` when an unknown rule is selected.
    """

    if select is None:
        return ALL_RULES

    raw_values = (select,) if isinstance(select, str) else select
    selected = frozenset(code.strip().upper() for value in raw_values for code in value.split(",") if code.strip())
    unknown = selected - ALL_RULES

    if unknown:
        raise ValueError(f"unknown rule code: {', '.join(sorted(unknown))}")

    return selected
