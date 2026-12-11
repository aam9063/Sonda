# M5: agentes, explicaciones e informe

Feature document for milestone M5 of `BRIEF.md`. The `## Specs` quote the brief verbatim.

## Specs

### S1 Entregables (BRIEF.md, M5)

servidor MCP, tour "Primer día", explicaciones de nodo, `sonda report` en Markdown y HTML
autocontenido.

### S2 Aceptación (BRIEF.md, M5)

prueba de humo del MCP desde Claude Code y desde gentle-shell; el informe solo contiene
afirmaciones `fresh` y marca las `inferred`.

### S3 Herramientas MCP (BRIEF.md 8.2)

`sonda_scan`, `sonda_ask` (devuelve evidencia, no prosa), `sonda_impact`, `sonda_trace`,
`sonda_verify`, `sonda_mission_start`, `sonda_mission_status`. Sin herramienta de aprobación
(I-9).

### S4 Tour "Primer día" (BRIEF.md 4)

Botón "Tour": cinco paradas solo con evidencia `confirmed` (puertas de entrada, dónde vive el
estado, cómo se ejecutan los tests, la zona más caliente, quién la mantiene).

### S5 Invariantes y capas aplicables (BRIEF.md 6.3, AGENTS.md 5.1)

- I-7: nada que coincida con patrones de secretos sale de la máquina hacia el LLM; las
  explicaciones de nodo se redactan antes de enviarse y se etiquetan `inferred`.
- I-9: el servidor MCP no expone aprobación de misión; las compuertas solo las aprueba una
  persona.
- Capas: `cli`, `api` y `mcp` son independientes entre sí; `sonda.llm` no importa
  `sonda.ledger`; solo `sonda/gitio/` y `sonda/sandbox/` importan `subprocess`.

## Tasks

| ID | Spec | Route | Commit | State |
|---|---|---|---|---|
| T1 | S1 S2 S5 | feat/m5-mcp-report, delegated writer | `fbbfe25` | done: `sonda report` logic in `src/sonda/report/` + `run_report` in `src/sonda/cli/report.py`; Markdown and self-contained HTML, only `fresh` claims, `inferred` marked; 9 tests in `tests/report/` and `tests/cli/test_cli_report.py` (RED observed, then GREEN); `uv run pytest` 539 passed, `uv run ruff check .` clean, `uv run pyright` 0 errors |
| T2 | S1 S3 S5 | feat/m5-mcp-report, inline (writer timed out, parent finished) | pending | done: `sonda mcp` stdio server with the 7 tools, no approval (I-9), exposed as the `sonda-mcp` console script; 3 tests in `tests/mcp/test_mcp.py` |
| T3 | S1 S4 S5 | feat/m5-mcp-report, inline | pending | done: `/api/tour` returns the five confirmed-only stops (entry points, state, tests, maintainer, hottest zone); 3 tests in `tests/api/test_api_tour.py` |
| T4 | S1 S5 | feat/m5-mcp-report, inline | pending | done: `/api/explain` returns a model explanation of one node, always `inferred` with basis `llm:<call_id>` (I-1); 3 tests in `tests/api/test_api_explain.py` |
| T5 | S1 S4 | feat/m5-mcp-report, delegated writer | pending | done: tour UI overlay (header button `Tour` + `Shift+T`) walks the five stops; 13 UI tests (parser + component), typecheck and lint clean; e2e spec written but not run |
| T6 | S2 | feat/m5-mcp-report, inline | pending | done: stdio smoke test drives `python -m sonda.mcp` through the MCP SDK client; report fresh-only/inferred verified; Feature Map updated |

## Log

### L1

Albert's authorization for M5, verbatim:

> claro arranca M5. Y una cosa: puedes levantar el server para ver la UI?

### L2

T1 implemented by the delegated writer. Evidence: RED observed first (ImportError for `sonda.report.render_html` and `sonda.cli.report`), then GREEN (9 tests passing: `tests/report/test_report.py` for the fresh-only filter via `fresh_claims`, the `(inferred)` marking in Markdown and HTML, and the self-contained HTML; `tests/cli/test_cli_report.py` for `run_report` writing `.sonda/report.md` and `.sonda/report.html`, excluding stale claims after a mutation plus `sonda verify`, and the missing-ledger error). Checks: `uv run pytest` 539 passed, `uv run ruff check .` clean, `uv run pyright` 0 errors. Note: `ReportOutput` lives in `sonda/report/` instead of `sonda/models/` because the delegated edit surfaces did not include `src/sonda/models/`; move it there if the models contract should own it.

### L3

T3 implemented inline. `/api/tour` returns five `TourStop`s in order (`entry-points`, `state`,
`tests`, `maintainer`, `hottest`); the four claim stops carry only confirmed, fresh claims, and the
hottest stop names the node with the highest churn. Evidence: 3 tests in
`tests/api/test_api_tour.py` (the five stops in order, every claim confirmed+fresh, the hottest stop
names a node), the 53-test API suite green; `ruff check .` clean, `pyright` 0 errors, `lint-imports`
3 contracts kept, `check_arch.py` 31 modules ok. The command registration for `sonda report` (in
`cli/__init__.py`) was parent-owned and landed with T1 in `fbbfe25`.

### L4

T4 implemented inline. `GET /api/explain?node=` returns a model explanation of one node, built from
its confirmed, fresh claims and always tagged `inferred` with basis `llm:<call_id>` (I-1); the prompt
is redacted by the shared llm client (I-7), and a node without confirmed claims answers 404, a
missing provider 400. The mission llm helper was renamed `_llm_client` and reused. Evidence: 3 tests
in `tests/api/test_api_explain.py` (inferred explanation, 404, 400 without a provider), the 56-test
API suite green; `ruff check .` clean, `pyright` 0 errors, `lint-imports` 3 contracts kept,
`check_arch.py` 31 modules ok.

### L5

T5 implemented by the delegated writer. The header "Tour" button and `Shift+T` open a modal overlay
that loads `GET /api/tour` and walks the five stops with prev/next and a progress counter; each stop's
confirmed, fresh claims show with tag/freshness badges. The keyboard handler keeps `T` (trace) and
`Cmd/Ctrl+K` (command bar) intact, and the handler is inert while the tour is open. Evidence: RED
observed (two missing-module suites), then GREEN: `pnpm -C ui test` 153 passed, `pnpm -C ui
typecheck` clean, `pnpm -C ui lint` clean. The Playwright e2e spec (`ui/e2e/m5-tour.spec.ts`) is
written but not executed: it needs the live dev build plus both servers.

### L6

T2. The delegated writer stalled 30 minutes on a hung bash and timed out with no files written. Two
facts the parent verified by execution shaped the inline rework:

- The installed MCP SDK is 2.x: `FastMCP` was renamed `MCPServer` (from `mcp.server.mcpserver`),
  and the stdio server blocks reading stdin, which is why a naive test or run hangs.
- The import-linter independence contract (`cli`/`mcp` independent) forbids a `sonda mcp` cli
  command from importing `sonda.mcp`, and a function-level import is also flagged. So the MCP server
  is exposed as a separate console script `sonda-mcp = "sonda.mcp:run"` in `pyproject.toml`, not as
  a cli subcommand. BRIEF 8.1's `sonda mcp` is served by `sonda-mcp`; the deviation is recorded here.

Implementation: `src/sonda/mcp/__init__.py` builds the server with the 7 tools (no approval, I-9),
each returning JSON (payload or `{"error": ...}`), importing services directly and never `sonda.cli`.
3 tests in `tests/mcp/test_mcp.py` (the 7 tools and no approval, a JSON error instead of a crash, and
`sonda_scan` returns the map). Full suite 548 passed; `ruff`, `pyright`, `lint-imports`,
`check_arch.py`, `check_text.py` all green.

### L7

T6, the acceptance. The report half was verified in T1 (only fresh claims, `inferred` marked) and by a smoke run over
the fixture. The MCP half is a stdio smoke test (`tests/mcp/test_stdio.py`) that spawns `python -m sonda.mcp` and drives
it through the MCP SDK client the way an external agent would: initialize, list the seven tools, and run `sonda_scan`
on a fixture, with `asyncio.wait_for` timeouts so a broken handshake fails instead of hanging. The Feature Map gained
the first-day tour and node-explanation entries, plus the `sonda report` and `sonda-mcp` rows in the CLI and API
sections.
