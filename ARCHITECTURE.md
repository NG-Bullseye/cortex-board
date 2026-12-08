# cortex-board — Architektur

## Graph

> Stand 2026-12-07 21:40 · geprüft gegen 76432e2 (+ src/-Umzug builder-agent#11) · NG-Bullseye/project-manager-agent#327

### Knoten
| id | Art | Stelle | was er tut |
|---|---|---|---|
| mcp | Schritt | `~/repos/cortex-board/src/server.py::FastMCP("board")` | MCP-Face für Claude über stdio, Tools wie `get_board` |
| api | Schritt | `~/repos/cortex-board/src/api.py::FastAPI(title="Cortex` | REST-Face auf `:8930`, hostet die App aus `app/www` |
| facade | Schritt | `~/repos/cortex-board/src/tickets_source.py::read_board` | Fassade: gleiche Signaturen für jedes Backend |
| make | Entscheidung | `~/repos/cortex-board/src/tickets_source.py::_make_board` | wählt genau ein Backend nach `BOARD_BACKEND`, Default `github` |
| config | Schritt | `~/repos/cortex-board/src/config.py::GITHUB_CORTEX_BOARD` | `BoardConfig` je Board: Repo, Spalten, Ausschlüsse |
| github | Ausgang | `~/repos/cortex-board/src/github_backend.py::GitHubBackend` | Issues in `NG-Bullseye/cortex` über `gh` |
| markdown | Ausgang | `~/repos/cortex-board/src/backend.py::MarkdownBackend` | Legacy: Tickets als `.md`-Dateien |
| todoist | Ausgang | `~/repos/cortex-board/src/todoist_backend.py::TodoistBackend` | Tickets als Todoist-Tasks |
| quota | Schritt | `~/repos/cortex-board/src/quota.py::report` | Tokens je Verbraucher und RAM/Swap je Registry-Dienst |
| findings | Schritt | `~/repos/cortex-board/src/backend.py::FindingsBackend` | liest `maintenance/state/findings.json`, nur `active` |
| mirror | Ausgang | `~/repos/cortex-board/src/tools/sync_md_to_todoist.py::sync` | spiegelt Karten nach Todoist `boards/maintenance`, trash vor create |
| archive | Ausgang | `~/repos/cortex-board/src/tools/archive_done_tickets.py::main` | verschiebt erledigte Markdown-Tickets nach `archive/` |

### Kanten
| von | nach | was fließt | Bedingung | Modus |
|---|---|---|---|---|
| mcp | facade | Board-Operation | Tool-Call | seriell |
| api | facade | Board-Operation | HTTP-Request auf `/api/board…` | seriell |
| facade | make | erster Zugriff | Backend noch nicht gebaut | seriell |
| config | make | `BoardConfig` | je Board | seriell |
| make | github | Operation | `BOARD_BACKEND=github` | seriell |
| make | markdown | Operation | `BOARD_BACKEND=markdown` | seriell |
| make | todoist | Operation | `BOARD_BACKEND=todoist` | seriell |
| api | quota | `GET /api/quota` | je Request, 5 min Cache für token-usage | parallel |
| findings | mirror | aktive Findings ohne `excluded_categories` | `maintenance-board-mirror.timer` 05:00 | seriell |
| mirror | todoist | creates und trashes | nicht `--dry-run` | seriell |
| markdown | archive | erledigte Tickets | `maintenance-board-mirror.timer` 05:00 | parallel |

## Lesefassung

> Stand 2026-12-07 21:40 · geprüft gegen 76432e2 (+ src/-Umzug builder-agent#11)

**Thema und Überblick.** cortex-board ist das Ticket-Board des Hauses: Claude und die App lesen und schreiben Tickets, das Board projiziert sie aus genau einem Backend. Zwei Faces rufen eine Fassade, die Fassade wählt ein Backend; daneben laufen Quota-Ansicht und zwei Timer-Pflegeläufe. Drei Schichten: Faces, Fassade, Backends.

**Schicht 1, Faces.** `src/server.py` ist das MCP-Face (FastMCP `board`, stdio) für Claude-Sessions. `src/api.py` ist das REST-Face auf `:8930` (Unit `cortex-board-api.service`) und hostet die Ionic-App aus `app/www`. Keines der Faces kennt ein Backend.

**Schicht 2, Fassade.** `src/tickets_source.py` hält Modul-Globals und Signaturen, die für jedes Backend gleich sind. `_make_board` baut beim ersten Zugriff das Backend nach `BOARD_BACKEND` (Default `github`) mit der `BoardConfig` aus `src/config.py`.

**Schicht 3, Backends.** Das GitHub-Backend schreibt Issues in `NG-Bullseye/cortex` über `gh` und ist die Quelle der Wahrheit. Markdown-Backend (Legacy, `.md`-Dateien) und Todoist-Backend bleiben wählbar.

**Nebenläufigkeit.** `GET /api/quota` läuft je Request neben den Board-Routen und liefert Tokens je Verbraucher (`token-usage report`, 5 min Cache) und RAM/Swap je Dienst aus `~/repos/monitor-mcp/registry.yaml`. Der Timer `maintenance-board-mirror.timer` (Unit im maintenance-Repo) fährt um 05:00 die Archivierung erledigter Markdown-Tickets und den Findings→Todoist-Mirror für das Board `maintenance`.

## Deep Modules — Ticket lesen/schreiben → Board projizieren

> Stand 2026-11-30 · geprüft gegen a931aa5

## Flow

> Stand 2026-10-27 · geprüft gegen 34d77c6

**Sequenz:**

| # | Modul | Eingang | Ausgang | Bedingung | Stellschraube | Innenleben |
|---|---|---|---|---|---|---|
| 1 | MCP-Face | Tool-Call (stdio) | Aufruf Fassade | — | — | `src/server.py:82` |
| 1 | REST-Face + App-Host | HTTP `:8930` | Aufruf Fassade, `app/www` | Unit `systemd/cortex-board-api.service` (Symlink nach `~/.config/systemd/user`, `PATH` mit `%h/.local/bin` für `token-usage`) | `CORTEX_BOARD_PORT`, `CORTEX_BOARD_WWW` | `src/api.py:42` |
| 2 | Fassade | Board-Operation | Backend-Instanz | — | `BOARD_BACKEND` | `src/tickets_source.py:49` |
| 3 | GitHub-Backend (Default) | Operation | Issue in `NG-Bullseye/cortex` via `gh` | `BOARD_BACKEND=github` | `src/config.py:306` | `src/github_backend.py:88` |
| 3 | Markdown-Backend (Legacy) | Operation | `.md`-Datei | `BOARD_BACKEND=markdown` | `CORTEX_TICKETS_DIR` | `src/backend.py:63` |
| 3 | Todoist-Backend | Operation | Todoist-Task | `BOARD_BACKEND=todoist` | — | `src/todoist_backend.py:178` |

**Parallel:**

| Modul | Eingang | Ausgang | Bedingung | Stellschraube | Innenleben |
|---|---|---|---|---|---|
| Quota-API (Stand 2026-11-10, pma#333) | `GET /api/quota` | Tokens je Verbraucher (`token-usage report --days 7 --json`, 5 min Prozess-Cache) + RAM/Swap je Registry-Dienst (`systemctl show` je scope; Template-Units `x@.service` über `systemctl list-units 'x@*.service'` auf Instanzen aufgelöst und summiert; `/proc/meminfo`); Titel aus `~/repos/monitor-mcp/registry.yaml`, nicht zugeordnete Sessions mit `title` = Agent-Name aus token-usage (`agent`), sonst cwd | je Request; Fehler 502 `token_usage_failed`/`systemctl_failed` | `MONITOR_REGISTRY` | `src/quota.py:157`, `src/api.py:92` |
| Archivierung erledigter Tickets | Markdown-Board | `archive/` | `maintenance-board-mirror.timer` 05:00 (`--board cortex`) | — | `src/tools/archive_done_tickets.py:327` |
| Findings→Todoist-Mirror (Board `maintenance`) | `~/repos/maintenance/state/findings.json`, nur `active`, ohne `excluded_categories` (`pm-watchdog` = GitHub-Issue-Kopien, Leo 09.11.) | Todoist `boards/maintenance`, `MNT-<sha1(key)[:8]>`; trashes vor creates | `maintenance-board-mirror.timer` 05:00 (Unit im maintenance-Repo, davor `sync_todoist_closures.py`) | `src/config.py:295` `excluded_categories`; Subtasks (`parent_id`) bekommen keinen Section-Move, `src/tools/sync_md_to_todoist.py:220` (maintenance `todoist_group.py` gruppiert danach, todo#30 S8a) | `src/backend.py:399`, `src/tools/sync_md_to_todoist.py:230` |

Verifiziert 2026-10-27: 12/12 Zellen treffen (1 berichtigt). Zeile Findings→Todoist-Mirror nachgezogen 2026-11-09 (Leo 09.11. „ja behebe das alles bitte“). Token-Usage-Sampler (Timer, `token_usage.py`, `/api/token-usage`, Monitoring-Seite) 2026-11-09 entfernt, ersetzt durch Quota-API (pma#333).

## Schnittstellen

> Stand 2026-10-27 · geprüft gegen 34d77c6

- Fassaden-Vertrag: Modul-Globals und Signaturen von `src/tickets_source.py` sind je Backend identisch (`src/tickets_source.py:47`) — `src/server.py`/`api.py` kennen kein Backend.
- Board-Konfiguration: `BoardConfig` in `src/config.py`, je Board eine Instanz (`GITHUB_CORTEX_BOARD`).

## Standard: Deep Modules + Flow

> Stand 2026-10-27 · geprüft gegen 34d77c6

Kanonisch in `~/repos/speech-engine/ARCHITECTURE.md` (R1–R5); hier nicht kopiert.

Weiteres: Betrieb und Board-Agent in `README.md`.


<!-- services:begin -->
## Aktive Services

> Stand 2026-12-08 00:24 · generiert von `~/repos/maintenance/bin/repo_inventory.py` (Skill `repo-inventar`), nicht von Hand editieren

| Art | Name | Wofür | Zustand | Zuletzt benutzt |
|---|---|---|---|---|
| timer | `maintenance-board-mirror.timer` | Board-Mirror — spiegelt das md-Board (autoritativ) einweg nach Leos Todoist-Sicht (T-2 Phase 3) | Timer | 2026-12-07 05:00 |
| unit | `cortex-board-api.service` | Cortex Board REST API (Kanban board for the Ionic/Capacitor app) | läuft | 2026-12-07 21:34 |

<!-- services:end -->
