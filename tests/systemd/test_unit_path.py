#!/usr/bin/env python3
"""cortex-website#41: the repo unit exists and puts ~/.local/bin (token-usage) on PATH."""
from pathlib import Path

UNIT = Path(str(Path(__file__).resolve()).rsplit("/tests/", 1)[0]) / "systemd" / "cortex-board-api.service"


def test_unit_path() -> None:
    path = [l for l in UNIT.read_text().splitlines() if l.startswith("Environment=PATH=")]
    assert path and "%h/.local/bin" in path[0], path


if __name__ == "__main__":
    test_unit_path()
