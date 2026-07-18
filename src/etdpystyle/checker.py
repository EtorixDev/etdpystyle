from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import cast

EXCLUDED_DIRECTORY_NAMES = frozenset(
    {
        ".git",
        ".hg",
        ".mypy_cache",
        ".nox",
        ".pytest_cache",
        ".ruff_cache",
        ".tox",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "venv",
    }
)


@dataclass(frozen=True, slots=True)
class Violation:
    """A style violation at a source line."""

    path: str
    line: int
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.code} {self.message}"


def _statement_start_line(statement: ast.stmt) -> int:
    decorators = getattr(statement, "decorator_list", ())

    return min((statement.lineno, *(decorator.lineno for decorator in decorators)))


def _is_docstring(parent: ast.AST, field_name: str, index: int, statement: ast.stmt) -> bool:
    return field_name == "body" and index == 0 and isinstance(parent, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str)


def _is_within_function(parent: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    current = parent

    while not isinstance(current, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        current = parents[current]

    return isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef)


def _documented_content_is_one_line(statements: list[ast.stmt]) -> bool:
    content = statements[1:]

    return len(content) == 1 and _statement_start_line(content[0]) == (content[0].end_lineno or content[0].lineno)


def _statement_pair_message(left: ast.stmt, right: ast.stmt, action: str) -> str:
    left_end = left.end_lineno or left.lineno

    return f"{action} between {type(left).__name__} ending at line {left_end} and {type(right).__name__}"


def check_source(source: str, *, path: str = "<string>") -> list[Violation]:
    """Check Python source for statement-spacing violations."""

    lines = source.splitlines()
    tree = ast.parse(source, filename=path)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    violations: list[Violation] = []

    for parent in ast.walk(tree):
        for field_name, value in ast.iter_fields(parent):
            if not isinstance(value, list) or not value:
                continue

            unknown_statements = cast(list[object], value)

            if not all(isinstance(statement, ast.stmt) for statement in unknown_statements):
                continue

            statements = cast(list[ast.stmt], unknown_statements)
            within_function = _is_within_function(parent, parents)

            for index, (left, right) in enumerate(pairwise(statements)):
                left_end = left.end_lineno or left.lineno
                right_start = _statement_start_line(right)
                blank_line_count = sum(not line.strip() for line in lines[left_end : right_start - 1])

                if within_function and blank_line_count > 1:
                    violations.append(
                        Violation(
                            path=path,
                            line=right_start,
                            code="ETD003",
                            message=_statement_pair_message(left, right, f"expected at most one empty line; found {blank_line_count}"),
                        )
                    )

                    continue

                left_is_docstring = _is_docstring(parent, field_name, index, left)
                documented_content_is_one_line = left_is_docstring and _documented_content_is_one_line(statements)
                consecutive_imports = isinstance(left, ast.Import | ast.ImportFrom) and isinstance(right, ast.Import | ast.ImportFrom)
                left_is_assert = isinstance(left, ast.Assert)
                right_is_assert = isinstance(right, ast.Assert)
                consecutive_asserts = left_is_assert and right_is_assert
                left_is_multiline = not left_is_docstring and left_end > _statement_start_line(left)
                right_is_multiline = (right.end_lineno or right.lineno) > right_start
                has_multiline_statement = left_is_multiline or right_is_multiline
                has_adjacent_ifs = isinstance(left, ast.If) and isinstance(right, ast.If)
                docstring_requires_blank = left_is_docstring and not documented_content_is_one_line
                terminal_statement_requires_blank = within_function and isinstance(right, ast.Return | ast.Raise | ast.Break | ast.Continue) and not documented_content_is_one_line
                assertion_boundary_requires_blank = within_function and left_is_assert != right_is_assert and not documented_content_is_one_line
                structural_statement_requires_blank = not consecutive_imports and not consecutive_asserts and (has_multiline_statement or has_adjacent_ifs)
                requires_blank_line = docstring_requires_blank or terminal_statement_requires_blank or assertion_boundary_requires_blank or structural_statement_requires_blank

                if requires_blank_line and blank_line_count == 0:
                    violations.append(
                        Violation(
                            path=path,
                            line=right_start,
                            code="ETD001",
                            message=_statement_pair_message(left, right, "expected an empty line"),
                        )
                    )

                    continue

                both_statements_are_one_line = left_end == _statement_start_line(left) and (right.end_lineno or right.lineno) == right_start
                blank_line_is_unnecessary = both_statements_are_one_line or consecutive_asserts

                if within_function and blank_line_count == 1 and blank_line_is_unnecessary and not requires_blank_line and not left_is_docstring:
                    violations.append(
                        Violation(
                            path=path,
                            line=right_start,
                            code="ETD002",
                            message=_statement_pair_message(left, right, "unexpected empty line"),
                        )
                    )

    return sorted(violations, key=lambda violation: (violation.line, violation.code))


def _display_path(path: Path, *, relative_to: Path) -> str:
    try:
        return str(path.relative_to(relative_to))
    except ValueError:
        return str(path)


def iter_python_files(paths: Iterable[str | Path]) -> list[Path]:
    """Resolve files and recursively discover Python files under directories."""

    files: dict[Path, Path] = {}

    for raw_path in paths:
        path = Path(raw_path)

        if not path.exists():
            raise FileNotFoundError(path)

        if path.is_file():
            if path.suffix != ".py":
                raise ValueError(f"not a Python file: {path}")

            files[path.resolve()] = path

            continue

        for candidate in path.rglob("*.py"):
            relative_parts = candidate.relative_to(path).parts[:-1]

            if any(part in EXCLUDED_DIRECTORY_NAMES for part in relative_parts):
                continue

            files[candidate.resolve()] = candidate

    return sorted(files.values(), key=lambda path: str(path))


def check_file(path: str | Path, *, relative_to: str | Path | None = None) -> list[Violation]:
    """Check one Python file."""

    file_path = Path(path)
    display_root = Path.cwd() if relative_to is None else Path(relative_to)
    display_path = _display_path(file_path, relative_to=display_root)

    return check_source(file_path.read_text(encoding="utf-8"), path=display_path)


def check_paths(paths: Iterable[str | Path], *, relative_to: str | Path | None = None) -> list[Violation]:
    """Check all Python files found at the supplied paths."""

    display_root = Path.cwd() if relative_to is None else Path(relative_to)
    violations = [violation for path in iter_python_files(paths) for violation in check_file(path, relative_to=display_root)]

    return sorted(violations, key=lambda violation: (violation.path, violation.line))
