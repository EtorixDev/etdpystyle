from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .checker import check_paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="etdpystyle", description="Enforce opinionated Python statement spacing.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path(".")], help="Python files or directories.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        violations = check_paths(args.paths)
    except (OSError, SyntaxError, UnicodeError, ValueError) as exc:
        print(f"etdpystyle: {exc}", file=sys.stderr)

        return 2

    for violation in violations:
        print(violation)

    return 1 if violations else 0
