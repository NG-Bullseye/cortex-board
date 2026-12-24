#!/usr/bin/env python3
"""Smoketest: rotated server logs are dropped by age only (maintenance#16).

Framework-free, run with .venv/bin/python. Writes only into a tempdir. Exit 0 = green.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["CORTEX_BOARD_LOG_DIR"] = str(TMP / "logdir")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import server  # noqa: E402


def main() -> int:
    server.SLOG_MAX_BYTES = 10
    log = TMP / "server.log"
    for i in range(5):
        log.write_text(f"generation-{i}-" + "x" * 20)
        server._rotate(log)
    got = sorted(p.read_text()[:12] for p in TMP.glob("server.log.*"))
    assert got == [f"generation-{i}" for i in range(5)], got

    old, young = TMP / "server.log.3", TMP / "server.log.1"
    for path, days in ((old, 100), (young, 89)):
        path.write_text(path.name)
        t = time.time() - days * 86400
        os.utime(path, (t, t))
    log.write_text("x" * 20)
    server._rotate(log)
    assert not old.exists(), "sibling older than retention must go"
    assert young.exists(), "sibling younger than 90 days must stay"
    print("OK log rotation keeps every generation younger than retention")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
