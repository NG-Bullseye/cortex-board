#!/usr/bin/env python3
"""
BoardConfig — what is specific about the cortex Kanban board: its columns, id
schema and GitHub repo. The engine lives in github_backend.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class BoardConfig:
    """One board: its columns, id schema and the GitHub repo behind it."""

    columns: tuple[str, ...]
    default_column: str  # column a ticket lands in when its status is unknown
    id_prefix: str
    github_repo: str | None = None  # e.g. "NG-Bullseye/cortex"
    sep_re: re.Pattern = field(default=re.compile(r"\s+[—–\-]\s+"))


# ---- GitHub-backed cortex board (NG-Bullseye/cortex Issues as SSOT) ----------
# Ticket IDs (T-NN, WD-NN) live in issue titles; status is a `status:*` label.
GITHUB_CORTEX_BOARD = BoardConfig(
    # T-313: two review gates around the build — ready-for-plan-review before
    # inprogress, ready-for-review after testing and before done. The order is
    # display-only but kept flow-shaped for the UI.
    columns=(
        "backlog", "new", "ready-for-plan-review", "inprogress",
        "testing", "ready-for-review", "done",
    ),
    default_column="backlog",
    id_prefix="T",
    github_repo="NG-Bullseye/cortex",
)
