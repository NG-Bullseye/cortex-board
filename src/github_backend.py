#!/usr/bin/env python3
"""
GitHubBackend — the board, read from GitHub Issues (the SSOT) via the `gh` CLI.

One issue == one ticket. The column comes from the `status:*` label; issues
without one are "new", or "done" when closed.

Return shapes:
    read_board()  -> {columns, source, <col>: {column,rev,count,tickets[...]}}
                     card = {id,title,description,next_step}
    read_column() -> one <col> dict
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess

from config import BoardConfig


def _rev(tickets: list[dict]) -> str:
    canon = json.dumps(tickets, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()[:12]


# ---- Status label convention ------------------------------------------------
# One status:* label per issue. T-313: a plan-review gate before the build
# starts and a code-review gate after it finishes (before merge).
LABEL_TO_COLUMN = {
    "status:new": "new",
    "status:ready-for-plan-review": "ready-for-plan-review",
    "status:in_progress": "inprogress",
    "status:testing": "testing",
    "status:ready-for-review": "ready-for-review",
    "status:done": "done",
    "status:parked": "backlog",
}


def _gh(*args: str, repo: str = "") -> str:
    """Run `gh` CLI, return stdout. Raises RuntimeError on failure."""
    cmd = ["gh"]
    if repo:
        cmd += ["-R", repo]
    cmd.extend(args)
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if r.returncode != 0:
            raise RuntimeError(f"gh {' '.join(args)} -> rc={r.returncode}: {r.stderr.strip()[-300:]}")
        return r.stdout
    except FileNotFoundError:
        raise RuntimeError("gh CLI not found") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"gh {' '.join(args)} timed out") from None


def _gh_json(*args: str, repo: str = "") -> any:
    """Run `gh` with JSON output, parse and return."""
    out = _gh(*args, repo=repo)
    if not out.strip():
        return [] if "--jq" not in args else ""
    return json.loads(out)


class GitHubBackend:
    """GitHub Issues-backed board: one issue per ticket under a GitHub repo.

    Ticket IDs (T-NN, WD-NN) are embedded in the issue title as `ID — Title`.
    Status is a `status:*` label; exactly one per issue."""

    # how next_step is stored in the issue body
    _NEXT_MARK = "\n\n---\n**Next:** "

    def __init__(self, config: BoardConfig) -> None:
        self.config = config
        self._repo = config.github_repo
        if not self._repo:
            raise ValueError(f"BoardConfig.github_repo required for GitHubBackend (board: {config.id_prefix})")
        # Cache: issue_number → {number, title, labels, body}
        self._cache: list[dict] | None = None
        self._cache_ts: float = 0.0

    def _list_issues(self, state: str = "open") -> list[dict]:
        """List all issues in the repo with JSON fields we need."""
        return _gh_json(
            "issue", "list",
            "--state", state,
            "--limit", "500",
            "--json", "number,title,labels,body,state",
            repo=self._repo,
        )

    def _cached_issues(self) -> list[dict]:
        """Cached issue list, valid for the lifetime of one read_board call.
        Fetches open + closed issues so the done column is populated."""
        import time
        now = time.time()
        if self._cache is None or (now - self._cache_ts) > 2.0:
            open_issues = self._list_issues("open")
            closed_issues = _gh_json(
                "issue", "list", "--state", "closed", "--limit", "500",
                "--json", "number,title,labels,body,state",
                "--search", "sort:updated-desc",
                repo=self._repo,
            )
            seen = set()
            merged = []
            for issue in open_issues + closed_issues:
                n = issue["number"]
                if n not in seen:
                    seen.add(n)
                    merged.append(issue)
            self._cache = merged
            self._cache_ts = now
        return self._cache

    def _parse_id_title(self, title: str) -> tuple[str, str]:
        """Split issue title `T-5 — Title`, `WD-92: Title`, or `WD-81: text — 14` into (id, title).

        Priority: try ID-prefix regex first (most precise), then colon,
        then dash-separator. The ID portion is always `PREFIX-NN` at the start."""
        line = title.strip()

        # 1) ID-first: `T-NN` or `WD-NN` at the very beginning, followed by
        #    a separator (colon, space+dash, or whitespace).
        m = re.match(r"^((?:T|WD)-\d+[A-Za-z]?)\s*[:—–\-]\s*(.*)$", line)
        if m:
            return m.group(1), m.group(2)

        # 2) ID followed by plain whitespace (rare: `T-5 My title`)
        m = re.match(r"^((?:T|WD)-\d+[A-Za-z]?)\s+(.*)$", line)
        if m:
            return m.group(1), m.group(2)

        # 3) Fallback: try the config's sep_re (—/–/-)
        if self.config.sep_re.search(line):
            parts = self.config.sep_re.split(line, maxsplit=1)
            if len(parts) == 2:
                return parts[0].strip(), parts[1].strip()

        return "", line

    def _match_id(self, title: str) -> str | None:
        """Extract ticket ID from an issue title, or None."""
        tid, _ = self._parse_id_title(title)
        if tid and re.match(rf"^({re.escape(self.config.id_prefix)}|WD)-\d+[A-Za-z]?$", tid):
            return tid
        return None

    def _status_column(self, issue: dict) -> str:
        """Determine which board column an issue belongs to."""
        labels = {l["name"] for l in issue.get("labels", [])}
        for label_name, column in LABEL_TO_COLUMN.items():
            if label_name in labels:
                return column
        # Closed issues without status label → done
        if issue.get("state") == "CLOSED":
            return "done"
        # Open without status label → new
        return "new"

    def _split_desc(self, body: str) -> tuple[str, str]:
        """Recover (description, next_step) from issue body."""
        if not body:
            return "", ""
        if self._NEXT_MARK in body:
            base, nxt = body.split(self._NEXT_MARK, 1)
            return base.strip(), nxt.strip()
        return body.strip(), ""

    def _extract_description(self, body: str) -> str:
        """First meaningful paragraph from the body for card display."""
        if not body:
            return ""
        # Body starts with `# ID — Title` heading — skip it
        lines = body.strip().splitlines()
        paras: list[str] = []
        skip_heading = True
        for line in lines:
            s = line.strip()
            if skip_heading and s.startswith("# "):
                skip_heading = False
                continue
            if s.startswith("#") or s.startswith("**Status:"):
                continue
            if not s:
                if paras:
                    break
                continue
            # Strip bold markers
            s = s.replace("**", "").replace("`", "")
            paras.append(s)
            if sum(len(x) for x in paras) > 300:
                break
        desc = " ".join(paras)
        if len(desc) > 260:
            desc = desc[:259].rstrip() + "…"
        return desc

    # ---- Read ----------------------------------------------------------------

    def read_board(self) -> dict:
        cfg = self.config
        buckets: dict[str, list[dict]] = {c: [] for c in cfg.columns}
        for issue in self._cached_issues():
            tid = self._match_id(issue.get("title", ""))
            if not tid:
                continue
            _, title = self._parse_id_title(issue.get("title", ""))
            col = self._status_column(issue)
            if col not in cfg.columns:
                col = cfg.default_column
            desc, nxt = self._split_desc(issue.get("body", "") or "")
            # Truncate for board view: full body available via gh issue view.
            # Board must stay token-lean — 530 tickets × 200 chars = ~100KB, not ~800KB.
            desc_short = (desc or self._extract_description(issue.get("body", "") or ""))
            if len(desc_short) > 200:
                desc_short = desc_short[:197] + "…"
            nxt_short = (nxt or "")
            if len(nxt_short) > 120:
                nxt_short = nxt_short[:117] + "…"
            display_title = f"{tid} — {title}" if title else tid
            buckets[col].append({
                "id": tid,
                "title": display_title,
                "description": desc_short,
                "next_step": nxt_short,
            })
        for c in buckets:
            buckets[c].sort(key=lambda x: x["id"])
        out: dict = {"columns": list(cfg.columns), "source": f"github:{self._repo}"}
        for c in cfg.columns:
            tk = buckets[c]
            out[c] = {"column": c, "rev": _rev(tk), "count": len(tk), "tickets": tk}
        return out

    def read_column(self, column: str) -> dict:
        if column not in self.config.columns:
            raise KeyError(column)
        return self.read_board()[column]
