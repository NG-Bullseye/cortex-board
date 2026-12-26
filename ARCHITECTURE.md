# cortex-board — Architektur

## Graph

> Stand 2026-12-26 · Markdown-Backend, MCP-Face und Archiv-Timer entfernt

### Knoten
| id | Art | Stelle | was er tut |
|---|---|---|---|
| api | Schritt | `~/repos/cortex-board/src/api.py::FastAPI(title="Cortex` | REST-Face auf `:8930`, nur `/api/*`, nur lesend |
| config | Schritt | `~/repos/cortex-board/src/config.py::GITHUB_CORTEX_BOARD` | `BoardConfig`: Repo, Spalten, ID-Präfix |
| github | Ausgang | `~/repos/cortex-board/src/github_backend.py::GitHubBackend` | Issues in `NG-Bullseye/cortex` über `gh` |
| quota | Schritt | `~/repos/cortex-board/src/quota.py::report` | Tokens je Verbraucher und RAM/Swap je Registry-Dienst |

### Kanten
| von | nach | was fließt | Bedingung | Modus |
|---|---|---|---|---|
| config | api | `BoardConfig` | beim Start | seriell |
| api | github | Board lesen | HTTP-Request auf `/api/board…` | seriell |
| api | quota | `GET /api/quota` | je Request, 5 min Cache für token-usage | parallel |

## Lesefassung

> Stand 2026-12-26

**Thema und Überblick.** cortex-board projiziert die GitHub-Issues von `NG-Bullseye/cortex` als Kanban-Board und liefert daneben die Quota-Ansicht. Ein REST-Face, ein Backend.

**Face.** `src/api.py` hört auf `:8930` (Unit `cortex-board-api.service`), liefert nur `/api/*` und keine Seite (cortex-website#82); `/api/board*` ist ohne Aufrufer und als `DEAD-SUSPECT` markiert.

**Backend.** `src/github_backend.py` liest die Issues über `gh`; GitHub ist die Quelle der Wahrheit. Das alte Markdown-Archiv liegt im privaten Repo `NG-Bullseye/ticket-archive`.

**Nebenläufigkeit.** `GET /api/quota` läuft je Request neben den Board-Routen und liefert Tokens je Verbraucher (`token-usage report`, 5 min Cache) und RAM/Swap je Dienst aus `monitor-cli registry`.

## Deep Modules — Ticket lesen/schreiben → Board projizieren

> Stand 2026-11-30 · geprüft gegen a931aa5

## Flow

> Stand 2026-12-26

**Sequenz:**

| # | Modul | Eingang | Ausgang | Bedingung | Stellschraube | Innenleben |
|---|---|---|---|---|---|---|
| 1 | REST-Face | HTTP `:8930/api/*` | Aufruf Backend | Unit `systemd/cortex-board-api.service` (Symlink nach `~/.config/systemd/user`, `PATH` mit `%h/.local/bin` für `token-usage`) | `CORTEX_BOARD_PORT` | `src/api.py::app` |
| 2 | GitHub-Backend | Lesen | Board aus `NG-Bullseye/cortex` via `gh` | — | — | `src/github_backend.py::GitHubBackend` |

**Parallel:**

| Modul | Eingang | Ausgang | Bedingung | Stellschraube | Innenleben |
|---|---|---|---|---|---|
| Quota-API (Stand 2026-11-10, pma#333) | `GET /api/quota` | Tokens je Verbraucher (`token-usage report --days 7 --json`, 5 min Prozess-Cache) + RAM/Swap je Registry-Dienst (`systemctl show` je scope; Template-Units `x@.service` über `systemctl list-units 'x@*.service'` auf Instanzen aufgelöst und summiert; `/proc/meminfo`); Dienste und Titel aus `monitor-cli registry --fields title,unit,scope` (2026-12-26, maintenance#31), nicht zugeordnete Sessions mit `title` = Agent-Name aus token-usage (`agent`), sonst cwd | je Request; Fehler 502 `token_usage_failed`/`systemctl_failed`/`registry_unreadable` | — | `src/quota.py::report`, `src/api.py::quota_view` |

## Schnittstellen

> Stand 2026-12-26

- Lesevertrag: `read_board`/`read_column` von `src/github_backend.py::GitHubBackend`; `src/api.py` ist der einzige Aufrufer.
- Board-Konfiguration: `BoardConfig` in `src/config.py` (`GITHUB_CORTEX_BOARD`).

## Standard: Deep Modules + Flow

> Stand 2026-10-27 · geprüft gegen 34d77c6

Kanonisch in `~/repos/speech-engine/ARCHITECTURE.md` (R1–R5); hier nicht kopiert.

Weiteres: Betrieb in `README.md`.


<!-- services:begin -->
## Aktive Services

> Stand 2026-12-22 00:11 · generiert von `~/repos/maintenance/bin/repo_inventory.py` (Skill `repo-inventar`), nicht von Hand editieren

| Art | Name | Wofür | Zustand | Zuletzt benutzt |
|---|---|---|---|---|
| unit | `cortex-board-api.service` | Cortex Board REST API (Kanban board for the Ionic/Capacitor app) | läuft | 2026-12-14 07:43 |

<!-- services:end -->
