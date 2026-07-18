from __future__ import annotations

import py_compile
import subprocess
import sys
from pathlib import Path

from etdpystyle import check_paths

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYTHON_ROOTS = (PROJECT_ROOT / "src", PROJECT_ROOT / "scripts", PROJECT_ROOT / "tests")


def run(command: list[str]) -> None:
    subprocess.run(command, cwd=PROJECT_ROOT, check=True)


def iter_python_files() -> list[Path]:
    return sorted(path for root in PYTHON_ROOTS for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def main() -> None:
    for path in iter_python_files():
        py_compile.compile(str(path), doraise=True)

    violations = check_paths(PYTHON_ROOTS, relative_to=PROJECT_ROOT)

    if violations:
        raise RuntimeError("Statement spacing violations:\n" + "\n".join(map(str, violations)))

    run([sys.executable, "-m", "ruff", "format", "--check", "."])
    run([sys.executable, "-m", "ruff", "check", "."])
    run([sys.executable, "-m", "pyright"])
    run([sys.executable, "-m", "pytest", "--cov", "--cov-report=term-missing"])


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from exc
