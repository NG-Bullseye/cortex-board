#!/usr/bin/env python3
"""cortex-website#41: the repo unit exists and puts ~/.local/bin (token-usage) on PATH."""
from pathlib import Path

UNIT = Path(str(Path(__file__).resolve()).rsplit("/tests/", 1)[0]) / "systemd" / "cortex-board-api.service"


def test_unit_path() -> None:
    path = [l for l in UNIT.read_text().splitlines() if l.startswith("Environment=PATH=")]
    assert path and "%h/.local/bin" in path[0], path


def test_board_mirror_units_start_a_script_of_this_repo() -> None:
    """NG-Bullseye/maintenance#31: the unit lives with the code it runs."""
    assert (UNIT.parent / "maintenance-board-mirror.timer").is_file()
    unit = (UNIT.parent / "maintenance-board-mirror.service").read_text()
    script = next(l for l in unit.splitlines() if l.startswith("ExecStart=")).split()[1]
    assert (UNIT.parent.parent / script).is_file(), script


if __name__ == "__main__":
    test_unit_path()
    test_board_mirror_units_start_a_script_of_this_repo()
