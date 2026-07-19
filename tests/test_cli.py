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


def test_cli_defaults_to_all_rules_without_failing_for_warnings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "module.py"
    source.write_text("def public() -> None:\n    pass\n", encoding="utf-8")

    assert cli.main([str(source)]) == 0
    assert "warning ETD101" in capsys.readouterr().out


def test_cli_can_select_rules_and_treat_warnings_as_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "module.py"
    source.write_text("def public() -> None:\n    pass\n", encoding="utf-8")

    assert cli.main([str(source), "--select", "ETD001"]) == 0
    assert capsys.readouterr().out == ""
    assert cli.main([str(source), "--select", "ETD101", "--warnings-as-errors"]) == 1
    assert "warning ETD101" in capsys.readouterr().out


def test_cli_short_function_threshold_is_configurable(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "module.py"
    source.write_text('def convert(value: str) -> int:\n    """Convert a value."""\n    return int(value)\n', encoding="utf-8")

    assert cli.main([str(source)]) == 0
    assert capsys.readouterr().out == ""
    assert cli.main([str(source), "--short-function-lines", "0"]) == 1

    output = capsys.readouterr().out

    assert "ETD104" in output
    assert "ETD105" in output


def test_cli_rejects_negative_short_function_thresholds(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "module.py"
    source.write_text("value = 1\n", encoding="utf-8")

    assert cli.main([str(source), "--short-function-lines", "-1"]) == 2
    assert "short_function_lines must be greater than or equal to zero." in capsys.readouterr().err


def test_cli_private_skip_settings_can_be_disabled(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    private_file = tmp_path / "_module.py"
    private_file.write_text("def public() -> None:\n    pass\n", encoding="utf-8")

    assert cli.main([str(private_file), "--select", "ETD101"]) == 0
    assert capsys.readouterr().out == ""
    assert cli.main([str(private_file), "--select", "ETD101", "--no-skip-private-files"]) == 0
    assert "public callable 'public'" in capsys.readouterr().out

    source = tmp_path / "module.py"
    source.write_text("def _private() -> None:\n    pass\n\nclass _Private:\n    pass\n", encoding="utf-8")

    assert cli.main([str(source), "--select", "ETD101", "--no-skip-private-functions", "--no-skip-private-classes"]) == 0

    output = capsys.readouterr().out

    assert "public callable '_private'" in output
    assert "public class '_Private'" in output


@pytest.mark.parametrize("name", ["missing.py", "invalid.py"])
def test_cli_reports_input_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str) -> None:
    source = tmp_path / name

    if name == "invalid.py":
        source.write_text("invalid Python !!!", encoding="utf-8")

    assert cli.main([str(source)]) == 2

    error = capsys.readouterr().err

    assert error.startswith("etdpystyle:")
    assert error.rstrip().endswith(".")


def test_cli_rejects_unknown_rules(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "module.py"
    source.write_text("value = 1\n", encoding="utf-8")

    assert cli.main([str(source), "--select", "ETD999"]) == 2
    assert "unknown rule code: ETD999." in capsys.readouterr().err


def test_cli_defaults_to_the_current_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "module.py").write_text("value = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert cli.main([]) == 0


def test_version_and_module_entrypoint(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as version_exit:
        cli.main(["--version"])

    assert version_exit.value.code == 0
    assert capsys.readouterr().out == "etdpystyle 0.2.0\n"

    monkeypatch.setattr(sys, "argv", ["etdpystyle", "--version"])

    with pytest.raises(SystemExit) as module_exit:
        runpy.run_module("etdpystyle.__main__", run_name="__main__")

    assert module_exit.value.code == 0
