#!/usr/bin/env python3
"""
pma#333 (Leo 02.11.: „links Token je Verbraucher, rechts RAM und Swap je Dienst“)
— GET /api/quota serves both halves from one measurement each:

  1. tokens.rows come from `token-usage report --days 7 --json` (one call,
     cached), titled from registry.yaml, sorted by `new` descending.
  2. memory.rows come from one `systemctl show` per scope (user/system) for
     every registry service with a `unit:`; units without a cgroup are dropped.
  3. a failing token-usage run is a loud 502 `token_usage_failed`.
  4. the old /api/token-usage route is gone (404).
  5. a template unit (`x@.service`) never reaches `systemctl show` (which rejects
     it); its loaded instances are summed under the service.

Mocked at the subprocess seam (`quota.subprocess.run`), registry from the faked `monitor-cli registry`.
Runs under pytest and standalone (exit 0 == green).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import quota  # noqa: E402

REGISTRY = {
    "bgllm_perception_judge": {"title": "Perception Judge", "unit": "perception-judge.service"},
    "bgllm_bewusstsein": {"title": "Bewusstseinsschicht"},
    "cortex_claude_bridge": {"title": "Claude-Bruecke", "unit": "cortex-claude-bridge.service", "scope": "system"},
    "infra_some_timer": {"title": "Ein Timer", "unit": "some.timer"},
}


def _registry_reply(cmd: list[str], services: dict, rc: int = 0) -> subprocess.CompletedProcess:
    """Answer of `monitor-cli registry` (monitor-mcp ARCHITECTURE.md § Schnittstellen)."""
    assert cmd == ["monitor-cli", "registry", "--fields", "title,unit,scope"], cmd
    return subprocess.CompletedProcess(cmd, rc, json.dumps({"path": "/x", "services": services}), "boom")


TOKEN_REPORT = {
    "by_service": [
        {"service": "bgllm_bewusstsein", "mode": "transcript", "calls": 3, "neu": 100, "gesamt": 900, "neu_24h": 14},
        {"service": "bgllm_perception_judge", "mode": "transcript", "calls": 9, "neu": 500, "gesamt": 700, "neu_24h": 71},
    ],
    "unattributed": [{"cwd": "/home/leona/repos/builder-agent", "agent": "builder", "kind": "interactive",
                      "calls": 1, "neu": 42, "gesamt": 99},
                     {"cwd": "/home/leona/x", "agent": None, "kind": "interactive", "calls": 1, "neu": 1, "gesamt": 2}],
}

SHOW = {
    "user": "MemoryCurrent=1000\nMemorySwapCurrent=10\nId=perception-judge.service\n\n"
            "MemoryCurrent=[not set]\nMemorySwapCurrent=[not set]\nId=some.timer\n",
    "system": "MemoryCurrent=5000\nMemorySwapCurrent=[not set]\nId=cortex-claude-bridge.service\n",
}


class FakeRun:
    def __init__(self, token_rc: int = 0, registry_rc: int = 0):
        self.calls: list[list[str]] = []
        self.token_rc = token_rc
        self.registry_rc = registry_rc

    def __call__(self, cmd, **_kw):
        self.calls.append(cmd)
        if cmd[0] == "monitor-cli":
            return _registry_reply(cmd, REGISTRY, self.registry_rc)
        if cmd[0] == "token-usage":
            return subprocess.CompletedProcess(cmd, self.token_rc, json.dumps(TOKEN_REPORT), "boom")
        scope = "user" if "--user" in cmd else "system"
        return subprocess.CompletedProcess(cmd, 0, SHOW[scope], "")


def _client(fake: FakeRun) -> TestClient:
    quota._token_cache = None
    quota.subprocess.run = fake
    return TestClient(api.app)


def test_quota_contract():
    fake = FakeRun()
    client = _client(fake)
    body = client.get("/api/quota").json()
    client.get("/api/quota")
    assert body["days"] == 7 and body["generated_at"]
    tok = body["tokens"]
    assert [r["title"] for r in tok["rows"]] == ["Perception Judge", "Bewusstseinsschicht"]
    assert tok["rows"][0] == {"service": "bgllm_perception_judge", "title": "Perception Judge", "kind": "transcript",
                              "sessions": 9, "new": 500, "total": 700, "new_per_24h": 71}
    assert [(u["title"], u["new"]) for u in tok["unattributed"]] == [("builder", 42), ("/home/leona/x", 1)]
    assert "cache_read" in tok["unit_note"]
    assert [c[0] for c in fake.calls].count("token-usage") == 1, "token-usage must be cached between requests"
    mem = body["memory"]
    assert mem["rows"] == [
        {"service": "cortex_claude_bridge", "title": "Claude-Bruecke", "unit": "cortex-claude-bridge.service", "memory": 5000, "swap": 0},
        {"service": "bgllm_perception_judge", "title": "Perception Judge", "unit": "perception-judge.service", "memory": 1000, "swap": 10},
    ]
    assert set(mem["ram"]) == {"total", "used", "available"} and set(mem["swap"]) == {"total", "used"}


def test_token_usage_failure_is_loud():
    resp = _client(FakeRun(token_rc=1)).get("/api/quota")
    assert resp.status_code == 502 and resp.json()["error"] == "token_usage_failed"
    assert resp.headers["x-trace-id"] == resp.json()["trace_id"]


def test_registry_failure_is_loud():
    resp = _client(FakeRun(registry_rc=1)).get("/api/quota")
    assert resp.status_code == 502 and resp.json()["error"] == "registry_unreadable"


TEMPLATE_REGISTRY = {
    "agent_revive": {"title": "Agent-Revive", "unit": "agent-revive@.service"},
    "bgllm_perception_judge": {"title": "Perception Judge", "unit": "perception-judge.service"},
}


def test_template_unit_resolved_to_instances():
    def fake(cmd, **_kw):
        if cmd[0] == "monitor-cli":
            return _registry_reply(cmd, TEMPLATE_REGISTRY)
        if "list-units" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "agent-revive@a.service loaded active running A\n"
                                                         "agent-revive@b.service loaded inactive dead B\n", "")
        if any("@." in a for a in cmd):  # real systemctl: "Unit name ... is not valid"
            return subprocess.CompletedProcess(cmd, 1, "", "Failed to get properties: Unit name agent-revive@.service is not valid.")
        return subprocess.CompletedProcess(cmd, 0, "Id=perception-judge.service\nMemoryCurrent=1000\nMemorySwapCurrent=10\n\n"
                                                   "Id=agent-revive@a.service\nMemoryCurrent=300\nMemorySwapCurrent=5\n\n"
                                                   "Id=agent-revive@b.service\nMemoryCurrent=[not set]\nMemorySwapCurrent=[not set]\n", "")
    quota.subprocess.run = fake
    rows = quota._memory(quota._services())["rows"]
    assert [(r["unit"], r["memory"], r["swap"]) for r in rows] == [
        ("perception-judge.service", 1000, 10), ("agent-revive@.service", 300, 5)]


class SlowFakeRun(FakeRun):
    """token-usage takes SLOW_S like the live ~20 s run (cortex-website#41)."""
    SLOW_S = 1.5

    def __call__(self, cmd, **kw):
        if cmd[0] == "token-usage":
            time.sleep(self.SLOW_S)
        return super().__call__(cmd, **kw)


def test_stale_cache_served_without_waiting():
    """cortex-website#41: after TTL the request must not block on token-usage
    (deck client times out after 5 s, live run ~20 s)."""
    fake = SlowFakeRun()
    client = _client(fake)
    quota._token_cache = (time.monotonic() - quota.TOKEN_TTL_S - 1, TOKEN_REPORT)
    t0 = time.monotonic()
    resp = client.get("/api/quota")
    elapsed = time.monotonic() - t0
    with quota._refresh_lock:  # background refresh finished
        pass
    assert resp.status_code == 200 and resp.json()["tokens"]["rows"]
    assert elapsed < SlowFakeRun.SLOW_S / 2, f"stale request blocked {elapsed:.2f}s"
    assert [c[0] for c in fake.calls].count("token-usage") == 1, "stale cache must trigger one refresh"
    assert time.monotonic() - quota._token_cache[0] < quota.TOKEN_TTL_S


def test_startup_warms_token_cache():
    fake = FakeRun()
    with _client(fake):  # lifespan startup
        with quota._refresh_lock:
            pass
    assert quota._token_cache is not None, "startup must warm the token cache"
    assert [c[0] for c in fake.calls].count("token-usage") == 1


def test_old_route_gone():
    assert TestClient(api.app).get("/api/token-usage").status_code == 404


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("GREEN")
