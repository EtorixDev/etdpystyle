"""Opinionated Python style checks."""

from .checker import check_file, check_paths, check_source, iter_python_files
from .diagnostics import ALL_RULES, DOCSTRING_RULES, SPACING_RULES, Severity, Violation

__version__ = "0.2.0"

__all__ = [
    "ALL_RULES",
    "DOCSTRING_RULES",
    "SPACING_RULES",
    "Severity",
    "Violation",
    "__version__",
    "check_file",
    "check_paths",
    "check_source",
    "iter_python_files",
]
