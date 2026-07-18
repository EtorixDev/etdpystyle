"""Opinionated Python style checks."""

from .checker import Violation, check_file, check_paths, check_source, iter_python_files

__version__ = "0.1.0"

__all__ = [
    "Violation",
    "__version__",
    "check_file",
    "check_paths",
    "check_source",
    "iter_python_files",
]
