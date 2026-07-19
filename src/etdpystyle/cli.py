from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .checker import check_paths
from .diagnostics import Severity


def build_parser() -> argparse.ArgumentParser:
    """
    Build the command-line argument parser.

    #### Returns
    - `argparse.ArgumentParser` — The configured argument parser.
    """

    parser = argparse.ArgumentParser(prog="etdpystyle", description="Enforce opinionated Python style rules.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path(".")], help="Python files or directories to check.")
    parser.add_argument("--select", action="append", help="Comma-separated rule codes to check. May be passed more than once. Defaults to all rules.")
    parser.add_argument("--short-function-lines", type=int, default=5, help="Maximum implementation lines which may use a one-line docstring. Set to 0 to disable the exemption. Defaults to 5.")
    parser.add_argument("--skip-private-files", action=argparse.BooleanOptionalAction, default=True, help="Skip docstring checks in single-underscore-prefixed files. Defaults to enabled.")
    parser.add_argument("--skip-private-functions", action=argparse.BooleanOptionalAction, default=True, help="Skip docstring checks for single-underscore-prefixed functions and methods. Defaults to enabled.")
    parser.add_argument("--skip-private-classes", action=argparse.BooleanOptionalAction, default=True, help="Skip docstring checks for single-underscore-prefixed classes. Defaults to enabled.")
    parser.add_argument("--warnings-as-errors", action="store_true", help="Return a failing exit status when warnings are reported.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}", help="Show the installed version and exit.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """---
    Run the command-line style checker.

    #### Arguments
    - argv: `Sequence[str] | None = None` — Arguments to parse instead of `sys.argv`.

    #### Returns
    - `int` — Zero for success, one for failing diagnostics, or two for invalid input.
    """

    args = build_parser().parse_args(argv)

    try:
        violations = check_paths(args.paths, select=args.select, short_function_lines=args.short_function_lines, skip_private_files=args.skip_private_files, skip_private_functions=args.skip_private_functions, skip_private_classes=args.skip_private_classes)
    except (OSError, SyntaxError, UnicodeError, ValueError) as exc:
        print(f"etdpystyle: {exc}.", file=sys.stderr)

        return 2

    for violation in violations:
        print(violation)

    has_errors = any(violation.severity is Severity.ERROR for violation in violations)

    return 1 if has_errors or (args.warnings_as_errors and violations) else 0
