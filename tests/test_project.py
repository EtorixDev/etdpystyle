from __future__ import annotations

from pathlib import Path

import tomllib

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_project_metadata_preserves_funding_links() -> None:
    project = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    assert project["urls"]["Sponsor"] == "https://github.com/sponsors/EtorixDev"
    assert project["urls"]["Donate"] == "https://ko-fi.com/Etorix"
    assert (PROJECT_ROOT / ".github" / "FUNDING.yml").read_text(encoding="utf-8") == ("github: EtorixDev\nko_fi: Etorix\n")
