from __future__ import annotations

import runpy
import sys
from pathlib import Path

import pytest

from etdpystyle import cli


def test_cli_reports_violations_and_returns_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "module.py"
    source.write_text("value = call(\n    argument,\n)\nnext_value = 1\n", encoding="utf-8")

    assert cli.main([str(source)]) == 1
    assert "ETD001 expected an empty line" in capsys.readouterr().out


def test_cli_passes_clean_source(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "module.py"
    source.write_text("value = 1\n", encoding="utf-8")

    assert cli.main([str(source)]) == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("name", ["missing.py", "invalid.py"])
def test_cli_reports_input_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str) -> None:
    source = tmp_path / name

    if name == "invalid.py":
        source.write_text("invalid Python !!!", encoding="utf-8")

    assert cli.main([str(source)]) == 2
    assert capsys.readouterr().err.startswith("etdpystyle:")


def test_cli_defaults_to_the_current_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "module.py").write_text("value = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main([]) == 0


def test_version_and_module_entrypoint(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as version_exit:
        cli.main(["--version"])

    assert version_exit.value.code == 0
    assert capsys.readouterr().out == "etdpystyle 0.1.0\n"

    monkeypatch.setattr(sys, "argv", ["etdpystyle", "--version"])

    with pytest.raises(SystemExit) as module_exit:
        runpy.run_module("etdpystyle.__main__", run_name="__main__")

    assert module_exit.value.code == 0
