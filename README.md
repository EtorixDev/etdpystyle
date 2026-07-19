# EtorixDev Python Style

An opinionated style enforcer for Python.

## Rules

With no `--select` option, every rule is enabled. Pass `--select ETD001,ETD103` to run only specific rules.

### Statement Spacing

- `ETD001` reports a missing required empty line. A separator is required around multiline statements, between adjacent `if` statements, before terminal control-flow statements after other logic, after multiline-content docstrings, and at assertion-group boundaries.
- `ETD002` reports one unnecessary empty line between one-line statements inside a function.
- `ETD003` reports multiple empty lines between adjacent statements inside a function.

Consecutive imports and consecutive assertions may remain grouped. Top-level and class-body spacing is unaffected by `ETD002` and `ETD003`.

### Docstrings

Docstring rules inspect public module-level functions, classes, and direct public class members. Single-underscore-prefixed files, functions, methods, and classes are skipped by default. Dunder files and callables are not private. Dunder callables are checked but omitted from class `Methods` inventories, and `__init__` is represented by the class docstring. Missing docstrings and uncertain inferences are warnings. Deterministic format or inventory mismatches are errors.

- `ETD101` warns when a public callable or class has no docstring.
- `ETD102` enforces multiline docstring framing. The `---` marker is required when an `Arguments` or `Attributes` section exists and optional otherwise. When present, it must immediately follow the opening `"""`. Without it, the opening delimiter remains alone and the description begins on the next line.
- `ETD103` enforces summaries, section names and order, blank lines before sections, entry formats, punctuation, and fenced Python examples. Wrapped entry descriptions are indented by four spaces, and wrapped nested bullets are indented by another four spaces.
- `ETD104` requires `Arguments` to match a callable's public signature names and order, and warns about detectable type or default mismatches.
- `ETD105` requires `Returns` or `Yields` when a value return or generator can be detected.
- `ETD106` warns when explicit `raise` statements are not covered by `Raises`.
- `ETD107` warns when detected `self` or `cls` mutation is not covered by `Updates`.
- `ETD108` requires a class's `Methods` and `Properties` inventories to contain its public members. Documentation order may differ from source order, but duplicates, missing entries, and extra entries are rejected.
- `ETD109` requires declared public class attributes to match `Attributes`. Attributes inferred only from assignments produce warnings. `TypedDict` keys are excluded because they are mapping keys rather than runtime attributes.
- `ETD110` requires an enum class's `Members` inventory to match its public members and rejects `Members` sections on non-enum classes.

Callable sections use this order when present: `Arguments`, `Returns`, `Yields`, `Updates`, `Raises`, `Example`. Class sections use: `Attributes`, `Members`, `Properties`, `Methods`, `Raises`, `Example`.

Functions with five or fewer implementation lines may use a one-line docstring without the otherwise-required `Arguments`, `Returns`, `Yields`, `Updates`, or `Raises` sections. The docstring, blank lines, and comment-only lines do not count toward the limit. Missing docstrings are still reported, and any sections which are present are fully validated. Set `--short-function-lines 0` to disable the exemption or pass another non-negative limit.

```python
def convert(value: str) -> int:
    """Convert a string to an integer."""
    return int(value)
```

A section-free docstring and a docstring whose sections do not include `Arguments` or `Attributes` omit the marker:

```python
def current_value() -> int:
    """
    Get the current value.

    #### Returns
    - The current value.
    """

    return 1
```

## Installation And Usage

Install the project and check one or more files or directories:

```console
uv add --dev etdpystyle
etdpystyle src tests scripts
```

With no paths, `etdpystyle` checks the current directory recursively. It skips common generated or dependency directories such as `.git`, `.venv`, `.ruff_cache`, `build`, and `dist`.

Use `--short-function-lines N` to configure the short-function limit for a command.

Use `--no-skip-private-files`, `--no-skip-private-functions`, or `--no-skip-private-classes` to include a normally skipped category. Each setting is also available through the Python API as a Boolean keyword argument and defaults to `True`.

Warnings are printed but do not fail the command by default. Pass `--warnings-as-errors` to make them fail. Exit status `0` means the check passed, `1` means a failing diagnostic was found, and `2` means invalid input prevented the check.

## Python API

```python
from etdpystyle import Severity, check_paths, check_source

diagnostics = check_paths(["src", "tests"], short_function_lines=5)
spacing = check_source("value = 1\n", path="example.py", select="ETD001,ETD002,ETD003")
errors = [diagnostic for diagnostic in diagnostics if diagnostic.severity is Severity.ERROR]
```

Diagnostics are immutable structured objects and use the same printable form as the command-line interface.

## Development

```console
uv sync --frozen
uv run python scripts/verify.py
```
