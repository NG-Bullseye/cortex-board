#!/usr/bin/env python3
"""
cortex-website#82 B1 — cortex-board serves no web page: only /api/*.

Runs under pytest and standalone (exit 0 == green).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402


def test_no_web_page_is_served():
    client = TestClient(api.app)  # no context manager: skips the quota warm-up
    for path in ("/", "/home", "/board", "/index.html"):
        assert client.get(path).status_code == 404, path


def test_healthz_answers_json():
    response = TestClient(api.app).get("/api/healthz")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_scan_board_is_gone():
    client = TestClient(api.app)
    for path in ("/api/scan-board", "/api/scan-board/open"):
        assert client.get(path).status_code == 404, path
    assert not [k for k in client.get("/api/healthz").json() if k.startswith("scan_")]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("GREEN")
