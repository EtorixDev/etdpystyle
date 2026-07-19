from __future__ import annotations

from pathlib import Path

import pytest

from etdpystyle import SPACING_RULES, Violation, check_file, check_paths, check_source, iter_python_files


def check_spacing(source: str, *, path: str = "<string>") -> list[Violation]:
    return check_source(source, path=path, select=SPACING_RULES)


def test_multiline_left_statement_requires_an_empty_line() -> None:
    source = """\
value = call(
    argument,
)
next_value = 1
    """

    assert check_spacing(source, path="example.py") == [Violation("example.py", 4, "ETD001", "expected an empty line between Assign ending at line 3 and Assign")]
    assert str(check_spacing(source, path="example.py")[0]) == ("example.py:4: ETD001 expected an empty line between Assign ending at line 3 and Assign")


def test_multiline_right_statement_requires_an_empty_line() -> None:
    source = """\
value = 1
next_value = call(
    argument,
)
"""

    assert check_spacing(source)[0].line == 2


def test_adjacent_if_statements_require_an_empty_line() -> None:
    source = """\
if first:
    pass
if second:
    pass
"""

    assert check_spacing(source)[0].code == "ETD001"


@pytest.mark.parametrize(
    "source",
    [
        "import first\nfrom second import value\n",
        "value = call(\n    argument,\n)\n\nnext_value = 1\n",
        "value = 1\nnext_value = 2\n",
    ],
)
def test_intentional_exceptions_and_valid_spacing_pass(source: str) -> None:
    assert check_spacing(source) == []


def test_decorators_are_included_in_statement_start_lines() -> None:
    source = """\
value = 1
@decorator
def example():
    pass
"""

    assert check_spacing(source)[0].line == 2


def test_comments_do_not_count_as_empty_lines() -> None:
    source = """\
value = call(
    argument,
)
# Explain the next assignment.
next_value = 1
"""

    assert check_spacing(source)[0].line == 5


def test_etd002_rejects_one_empty_line_between_one_line_statements_in_functions() -> None:
    source = """\
def example() -> None:
    first = 1

    second = 2
"""

    assert check_spacing(source) == [
        Violation(
            "<string>",
            4,
            "ETD002",
            "unexpected empty line between Assign ending at line 2 and Assign",
        )
    ]


@pytest.mark.parametrize(
    "source",
    [
        "first = 1\n\nsecond = 2\n",
        "class Example:\n    first = 1\n\n    second = 2\n",
    ],
)
def test_etd002_does_not_apply_outside_functions(source: str) -> None:
    assert check_spacing(source) == []


def test_etd002_applies_to_nested_statement_lists_inside_functions() -> None:
    source = """\
def example(condition: bool) -> None:
    if condition:
        first = 1

        second = 2
"""

    assert check_spacing(source)[0].code == "ETD002"


def test_etd003_supersedes_etd002_for_multiple_empty_lines_in_functions() -> None:
    source = """\
def example() -> None:
    first = 1


    second = 2
"""

    violations = check_spacing(source)

    assert [violation.code for violation in violations] == ["ETD003"]
    assert "found 2" in violations[0].message


@pytest.mark.parametrize(
    "source",
    [
        "first = 1\n\n\nsecond = 2\n",
        "class Example:\n    first = 1\n\n\n    second = 2\n",
    ],
)
def test_etd003_does_not_apply_outside_functions(source: str) -> None:
    assert check_spacing(source) == []


def test_final_returns_require_one_empty_line_after_preceding_logic() -> None:
    missing = """\
def example() -> int:
    value = 1
    return value
"""

    valid = """\
def example() -> int:
    value = 1

    return value
"""

    assert check_spacing(missing)[0].code == "ETD001"
    assert check_spacing(valid) == []


def test_a_return_that_is_the_only_statement_in_its_block_can_be_flush() -> None:
    source = """\
def example(condition: bool) -> int | None:
    if condition:
        return 1
"""

    assert check_spacing(source) == []


def test_final_returns_inside_nested_blocks_require_a_separator_after_logic() -> None:
    source = """\
def example(condition: bool) -> int | None:
    if condition:
        value = 1
        return value
"""

    assert check_spacing(source)[0].code == "ETD001"


@pytest.mark.parametrize(
    "docstring",
    ['"""One-line docs."""', '"""First line.\n\n    More docs.\n    """'],
)
@pytest.mark.parametrize("separator", ["", "\n"])
def test_docstrings_allow_flush_or_one_empty_line_before_one_line_content(docstring: str, separator: str) -> None:
    source = f"def example() -> int:\n    {docstring}\n{separator}    return 1\n"

    assert check_spacing(source) == []


@pytest.mark.parametrize(
    "content",
    [
        "    value = 1\n    return value\n",
        "    return (\n        1\n    )\n",
    ],
)
def test_docstrings_require_an_empty_line_before_multiline_content(content: str) -> None:
    source = f'def example() -> int:\n    """Docs."""\n{content}'

    assert check_spacing(source)[0].code == "ETD001"


def test_docstring_spacing_uses_the_same_content_rule_for_modules_and_classes() -> None:
    module = '"""Docs."""\nfirst = 1\nsecond = 2\n'
    class_body = 'class Example:\n    """Docs."""\n    first = 1\n    second = 2\n'

    assert check_spacing(module)[0].code == "ETD001"
    assert check_spacing(class_body)[0].code == "ETD001"


def test_multiple_empty_lines_after_a_function_docstring_are_etd003() -> None:
    source = """\
def example() -> int:
    \"\"\"Docs.\"\"\"


    return 1
"""

    assert [violation.code for violation in check_spacing(source)] == ["ETD003"]


def test_assertion_runs_require_boundaries_from_other_statements() -> None:
    missing = """\
def example() -> None:
    value = 1
    assert value
    assert value < 2
    value = 2
"""

    valid = """\
def example() -> None:
    value = 1

    assert value
    assert value < 2

    value = 2
"""

    assert [violation.code for violation in check_spacing(missing)] == ["ETD001", "ETD001"]
    assert check_spacing(valid) == []


def test_consecutive_assertions_stay_grouped_even_when_one_is_multiline() -> None:
    flush = """\
def example(value: int) -> None:
    assert (
        value > 0
    )
    assert value < 2
"""

    separated = """\
def example(value: int) -> None:
    assert (
        value > 0
    )

    assert value < 2
"""

    assert check_spacing(flush) == []
    assert [violation.code for violation in check_spacing(separated)] == ["ETD002"]


def test_an_assertion_that_is_the_only_statement_in_its_block_can_be_flush() -> None:
    source = """\
def example(condition: bool) -> None:
    if condition:
        assert condition
"""

    assert check_spacing(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "value = 1\nassert value\n",
        "class Example:\n    value = 1\n    assert value\n",
    ],
)
def test_assertion_boundaries_do_not_apply_outside_functions(source: str) -> None:
    assert check_spacing(source) == []


def test_a_single_assertion_can_be_flush_with_its_docstring() -> None:
    source = """\
def example(value: int) -> None:
    \"\"\"Docs.\"\"\"
    assert value
"""

    assert check_spacing(source) == []


@pytest.mark.parametrize(
    "source",
    [
        "def example() -> int:\n    value = 1\n    return value\n",
        "def example() -> None:\n    value = 1\n    raise RuntimeError\n",
        "def example() -> None:\n    while True:\n        value = 1\n        break\n",
        "def example() -> None:\n    while True:\n        value = 1\n        continue\n",
    ],
)
def test_terminal_control_transfer_requires_a_separator_after_logic(source: str) -> None:
    assert [violation.code for violation in check_spacing(source)] == ["ETD001"]


@pytest.mark.parametrize(
    "source",
    [
        "def example() -> int:\n    return 1\n",
        "def example() -> None:\n    raise RuntimeError\n",
        "def example() -> None:\n    while True:\n        break\n",
        "def example() -> None:\n    while True:\n        continue\n",
    ],
)
def test_terminal_control_transfer_can_be_flush_as_the_only_statement_in_a_block(source: str) -> None:
    assert check_spacing(source) == []


def test_terminal_control_transfer_policy_is_function_scoped() -> None:
    assert check_spacing("value = 1\nraise RuntimeError\n") == []


def test_file_discovery_checks_directories_files_exclusions_and_duplicates(tmp_path: Path) -> None:
    package = tmp_path / "package"
    excluded = package / ".venv"
    package.mkdir()
    excluded.mkdir()
    source = package / "module.py"
    source.write_text("value = call(\n    argument,\n)\nnext_value = 1\n", encoding="utf-8")
    (excluded / "ignored.py").write_text("invalid Python !!!", encoding="utf-8")

    assert iter_python_files([package, source]) == [source]
    assert check_file(source, relative_to=tmp_path)[0].path == "package/module.py"
    assert check_paths([package, source], relative_to=tmp_path)[0].path == "package/module.py"


def test_absolute_display_paths_are_preserved_outside_the_display_root(tmp_path: Path) -> None:
    source = tmp_path / "module.py"
    source.write_text("value = 1\n", encoding="utf-8")

    assert check_file(source, relative_to=tmp_path / "other") == []


def test_invalid_discovery_inputs_raise_clear_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        iter_python_files([tmp_path / "missing"])

    text_file = tmp_path / "notes.txt"
    text_file.write_text("notes", encoding="utf-8")

    with pytest.raises(ValueError, match="not a Python file"):
        iter_python_files([text_file])
