from __future__ import annotations

from pathlib import Path

import etdpystyle


def test_public_package_metadata() -> None:
    package_root = Path(etdpystyle.__file__).parent

    assert etdpystyle.__version__ == "0.2.0"
    assert (package_root / "py.typed").read_bytes() == b""
