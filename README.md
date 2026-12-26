# cortex-board

Cortex' Kanban board — a read-only REST API, no web page of its own.

The board is projected **live** from GitHub Issues `NG-Bullseye/cortex` (SSOT since
2026-07-02); there is no separate JSON store.

```
        GitHub Issues NG-Bullseye/cortex      ← truth
                     │
            src/github_backend.py             (status label → column)
                     │
                 src/api.py                   FastAPI: GET /api/board, /api/board/{column}, /api/quota
```

## Layout

- `src/` — the Python modules (flat imports, `package-dir` in `pyproject.toml`)
- `src/config.py` — the board: columns, id prefix, GitHub repo
- `src/api.py` — REST face, only `/api/*` (systemd `--user` unit `cortex-board-api`, port 8930)

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -e .   # one-time
.venv/bin/python src/api.py                            # REST API, :8930
```

API port via `CORTEX_BOARD_PORT`.
