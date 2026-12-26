#!/usr/bin/env python3
"""Smoketest: the MCP face (src/server.py) starts and lists its tools.

Spawns `.venv/bin/python src/server.py` over stdio and speaks raw JSON-RPC
(initialize -> notifications/initialized -> tools/list), independent of the
installed mcp library. Red when the server dies at import (e.g. mcp 2.x API
break, builder-agent#11). Read-only: no tool is called.

Self-contained, no framework. Exit 0 = green.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(str(Path(__file__).resolve()).rsplit("/tests/", 1)[0])
PY = ROOT / ".venv" / "bin" / "python"


def main() -> int:
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "smoketest", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    ]
    proc = subprocess.Popen([str(PY if PY.exists() else sys.executable), str(ROOT / "src" / "server.py")],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, cwd=ROOT)
    tools: list[str] = []
    try:
        for m in msgs:
            proc.stdin.write(json.dumps(m) + "\n")
            proc.stdin.flush()
            if "id" not in m:
                continue
            line = proc.stdout.readline()
            if not line:
                err = proc.stderr.read()[-600:]
                print(f"[FAIL] server closed stdout before reply to {m['method']}: {err}")
                return 1
            reply = json.loads(line)
            if m["id"] == 2:
                tools = [t["name"] for t in reply.get("result", {}).get("tools", [])]
    finally:
        proc.kill()
        proc.wait(timeout=5)
    ok = len(tools) > 0
    print(f"[{'PASS' if ok else 'FAIL'}] tools/list: {len(tools)} tools {tools}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
