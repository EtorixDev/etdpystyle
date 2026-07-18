# EtorixDev Python Style

An opinionated style enforcer for Python.

## Statement Spacing

`ETD001` reports a missing required empty line. A separator is required when either adjacent statement spans multiple lines and between adjacent `if` statements. Inside functions, `return`, `raise`, `break`, and `continue` require a separator when another statement precedes them in the same block. A terminal statement that is the block's only statement may remain flush with the block header.

```python
result = function_call(
    first_argument,
    second_argument,
)

next_result = 1
```

A docstring requires an empty line after it unless the content it documents consists of exactly one one-line statement. The docstring's own length does not affect this decision. A single-line documented body may be either flush with its docstring or separated by one empty line.

Inside functions, consecutive `assert` statements form a group. The group requires one empty line at each boundary with non-assertion statements, while assertions within the group remain flush. A lone assertion may remain flush when it is the only statement in its block.

`ETD002` reports one unnecessary empty line between two one-line statements inside a function. It applies within nested blocks in functions, but not at module or class scope.

`ETD003` reports multiple empty lines between adjacent statements inside a function. It supersedes `ETD002` so one source gap produces only one violation. Top-level and class spacing is unaffected.

Consecutive imports may remain together. Comments do not count as empty lines.

## Installation And Usage

Install the project and check one or more files or directories:

```console
uv add --dev etdpystyle
etdpystyle src tests scripts
```

With no paths, `etdpystyle` checks the current directory recursively. It skips common generated or dependency directories such as `.git`, `.venv`, `.ruff_cache`, `build`, and `dist`.

Exit status `0` means the check passed, `1` means style violations were found, and `2` means a path, source, or usage error prevented the check.

## Python API

```python
from etdpystyle import check_paths, check_source

violations = check_paths(["src", "tests"])
source_violations = check_source("value = 1\n", path="example.py")
```

Violations are immutable structured objects and have the same printable form used by the command-line interface.

## Development

```console
uv sync --frozen
uv run python scripts/verify.py
```
