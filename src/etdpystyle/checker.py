from __future__ import annotations

import ast
from collections.abc import Iterable
from itertools import pairwise
from pathlib import Path
from typing import cast

from .diagnostics import SPACING_RULES, Violation, normalise_select
from .docstrings import check_docstrings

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


def _validate_short_function_lines(value: int) -> None:
    if value < 0:
        raise ValueError("short_function_lines must be greater than or equal to zero")


def _check_spacing(source: str, tree: ast.Module, *, path: str, select: frozenset[str]) -> list[Violation]:
    lines = source.splitlines()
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

                if "ETD003" in select and within_function and blank_line_count > 1:
                    violations.append(Violation(path, right_start, "ETD003", _statement_pair_message(left, right, f"expected at most one empty line; found {blank_line_count}")))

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

                if "ETD001" in select and requires_blank_line and blank_line_count == 0:
                    violations.append(Violation(path, right_start, "ETD001", _statement_pair_message(left, right, "expected an empty line")))

                    continue

                both_statements_are_one_line = left_end == _statement_start_line(left) and (right.end_lineno or right.lineno) == right_start
                blank_line_is_unnecessary = both_statements_are_one_line or consecutive_asserts

                if "ETD002" in select and within_function and blank_line_count == 1 and blank_line_is_unnecessary and not requires_blank_line and not left_is_docstring:
                    violations.append(Violation(path, right_start, "ETD002", _statement_pair_message(left, right, "unexpected empty line")))

    return sorted(violations, key=lambda violation: (violation.line, violation.code))


def check_source(source: str, *, path: str = "<string>", select: Iterable[str] | str | None = None, short_function_lines: int = 5, skip_private_files: bool = True, skip_private_functions: bool = True, skip_private_classes: bool = True) -> list[Violation]:
    """---
    Check Python source against the selected rules.

    #### Arguments
    - source: `str` — The Python source to check.
    - path: `str = "<string>"` — The displayed source path.
    - select: `Iterable[str] | str | None = None` — The selected rule codes. If `None`, all rules are selected.
    - short_function_lines: `int = 5` — The maximum implementation lines which may use a one-line docstring. Set to `0` to disable the exemption.
    - skip_private_files: `bool = True` — Whether to skip docstring checks in single-underscore-prefixed files.
    - skip_private_functions: `bool = True` — Whether to skip docstring checks for single-underscore-prefixed functions and methods.
    - skip_private_classes: `bool = True` — Whether to skip docstring checks for single-underscore-prefixed classes.

    #### Returns
    - `list[Violation]` — The detected style diagnostics.

    #### Raises
    - `SyntaxError` when the source is not valid Python.
    - `ValueError` when an unknown rule is selected or `short_function_lines` is negative.
    """

    _validate_short_function_lines(short_function_lines)
    selected = normalise_select(select)
    tree = ast.parse(source, filename=path)
    violations = _check_spacing(source, tree, path=path, select=selected & SPACING_RULES)
    violations.extend(check_docstrings(source, tree, path=path, select=selected, short_function_lines=short_function_lines, skip_private_files=skip_private_files, skip_private_functions=skip_private_functions, skip_private_classes=skip_private_classes))

    return sorted(violations, key=lambda violation: (violation.line, violation.code, violation.message))


def _display_path(path: Path, *, relative_to: Path) -> str:
    try:
        return str(path.relative_to(relative_to))
    except ValueError:
        return str(path)


def iter_python_files(paths: Iterable[str | Path]) -> list[Path]:
    """---
    Resolve files and recursively discover Python files under directories.

    #### Arguments
    - paths: `Iterable[str | Path]` — Files and directories to search.

    #### Returns
    - `list[Path]` — The discovered Python files.

    #### Raises
    - `FileNotFoundError` when a supplied path does not exist.
    - `ValueError` when a supplied file is not a Python file.
    """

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


def check_file(path: str | Path, *, relative_to: str | Path | None = None, select: Iterable[str] | str | None = None, short_function_lines: int = 5, skip_private_files: bool = True, skip_private_functions: bool = True, skip_private_classes: bool = True) -> list[Violation]:
    """---
    Check one Python file against the selected rules.

    #### Arguments
    - path: `str | Path` — The Python file to check.
    - relative_to: `str | Path | None = None` — The root used to display a relative path.
    - select: `Iterable[str] | str | None = None` — The selected rule codes. If `None`, all rules are selected.
    - short_function_lines: `int = 5` — The maximum implementation lines which may use a one-line docstring. Set to `0` to disable the exemption.
    - skip_private_files: `bool = True` — Whether to skip docstring checks in single-underscore-prefixed files.
    - skip_private_functions: `bool = True` — Whether to skip docstring checks for single-underscore-prefixed functions and methods.
    - skip_private_classes: `bool = True` — Whether to skip docstring checks for single-underscore-prefixed classes.

    #### Returns
    - `list[Violation]` — The detected style diagnostics.

    #### Raises
    - `OSError` when the file cannot be read.
    - `SyntaxError` when the file does not contain valid Python.
    - `ValueError` when a selected rule or `short_function_lines` is invalid.
    """

    file_path = Path(path)
    display_root = Path.cwd() if relative_to is None else Path(relative_to)
    display_path = _display_path(file_path, relative_to=display_root)

    return check_source(file_path.read_text(), path=display_path, select=select, short_function_lines=short_function_lines, skip_private_files=skip_private_files, skip_private_functions=skip_private_functions, skip_private_classes=skip_private_classes)


def check_paths(paths: Iterable[str | Path], *, relative_to: str | Path | None = None, select: Iterable[str] | str | None = None, short_function_lines: int = 5, skip_private_files: bool = True, skip_private_functions: bool = True, skip_private_classes: bool = True) -> list[Violation]:
    """---
    Check all Python files found at the supplied paths.

    #### Arguments
    - paths: `Iterable[str | Path]` — Python files and directories to check.
    - relative_to: `str | Path | None = None` — The root used to display relative paths.
    - select: `Iterable[str] | str | None = None` — The selected rule codes. If `None`, all rules are selected.
    - short_function_lines: `int = 5` — The maximum implementation lines which may use a one-line docstring. Set to `0` to disable the exemption.
    - skip_private_files: `bool = True` — Whether to skip docstring checks in single-underscore-prefixed files.
    - skip_private_functions: `bool = True` — Whether to skip docstring checks for single-underscore-prefixed functions and methods.
    - skip_private_classes: `bool = True` — Whether to skip docstring checks for single-underscore-prefixed classes.

    #### Returns
    - `list[Violation]` — The detected style diagnostics.

    #### Raises
    - `OSError` when a file cannot be read.
    - `SyntaxError` when a file does not contain valid Python.
    - `ValueError` when a path, selected rule, or `short_function_lines` is invalid.
    """

    display_root = Path.cwd() if relative_to is None else Path(relative_to)
    _validate_short_function_lines(short_function_lines)
    selected = normalise_select(select)
    violations = [violation for path in iter_python_files(paths) for violation in check_file(path, relative_to=display_root, select=selected, short_function_lines=short_function_lines, skip_private_files=skip_private_files, skip_private_functions=skip_private_functions, skip_private_classes=skip_private_classes)]

    return sorted(violations, key=lambda violation: (violation.path, violation.line, violation.code, violation.message))
