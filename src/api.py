#!/usr/bin/env python3
"""
Cortex Board REST API.

The board is projected live from the GitHub Issues of NG-Bullseye/cortex
(github_backend.py); this face is read-only.

Endpoints (v2):
    GET  /api/healthz            -> {"ok": true, "columns": [...], "source": "..."}
    GET  /api/board              -> whole board
    GET  /api/board/{column}     -> one column {column, rev, count, tickets}
    GET  /api/quota              -> tokens per consumer + RAM/swap per service (quota.py)

Run:  uvicorn api:app --host 0.0.0.0 --port ${CORTEX_BOARD_PORT:-8930}
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

import quota
from config import GITHUB_CORTEX_BOARD
from github_backend import GitHubBackend

log = logging.getLogger("cortex-board.api")
board_backend = GitHubBackend(GITHUB_CORTEX_BOARD)

@asynccontextmanager
async def _lifespan(_app):
    quota.warm()  # cortex-website#41: first /api/quota must not pay the token-usage run
    yield


app = FastAPI(title="Cortex Board API", version="2.0", lifespan=_lifespan)


@app.get("/api/healthz")
def healthz() -> dict:
    return {
        "ok": True,
        "columns": list(GITHUB_CORTEX_BOARD.columns),
        "source": f"github:{GITHUB_CORTEX_BOARD.github_repo}",
    }


# DEAD-SUSPECT pma#336 2026-12-25: /api/board* lost their only caller,
# the Ionic app (cortex-website#82 B1). Calls stay visible in the uvicorn access log (journal).
@app.get("/api/board")
def board() -> dict:
    return board_backend.read_board()


@app.get("/api/board/{column}")
def column(column: str) -> dict:
    try:
        return board_backend.read_column(column)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"unknown column {column!r}")


@app.get("/api/quota")
def quota_view(request: Request):
    """Quota view (pma#333): tokens per consumer (token-usage, 7 d) + RAM/swap
    per registry service. Contract and sources: quota.py docstring."""
    trace_id = request.headers.get("x-trace-id") or uuid.uuid4().hex
    t0 = time.monotonic()
    try:
        body, status = quota.report(), 200
    except quota.QuotaError as exc:
        body, status = {"error": exc.code, "detail": str(exc), "trace_id": trace_id}, 502
    log.info(json.dumps({"route": "/api/quota", "trace_id": trace_id, "status": status,
                         "error": body.get("error"), "ms": round((time.monotonic() - t0) * 1000)}))
    return JSONResponse(body, status_code=status, headers={"X-Trace-Id": trace_id})


if __name__ == "__main__":
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("CORTEX_BOARD_PORT", "8930")))
