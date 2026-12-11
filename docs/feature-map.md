# Feature Map

Where every feature lives and how to reach it, so a vague report ("the radar stutters") can be
mapped to code and to a reproduction path.

## Radar
- What it is (user point of view): the concentric view of the repository, one node per file, coloured
  and sized by what the engine knows about it.
- Sub-features: rings 1 to 4, node semantics, sweep animation, legend.
- How to reach it: `sonda open <repo>`, then the default Radar view.
- Keyboard shortcuts: Tab reaches every node, Enter or Space selects, arrow keys move between nodes
  of the same ring.
- Selectors for programmatic control: `radar`, `radar-ring-1` to `radar-ring-4`, `radar-node` (plus
  `data-node-id` and `radar-node-halo` on a stale node), `radar-legend`, `radar-sweep`,
  `radar-empty`, `radar-error`.
- Code location: `ui/src/features/radar/`.
- Backend/API involved: `GET /api/map`.
- Known pitfalls: size encodes import degree, not a complexity metric (the map payload has none);
  tests do not orbit as satellites yet, because the node data carries no test signal; a stale halo
  needs `/api/claims` freshness, which the shell supplies.

## Evidence panel
- What it is (user point of view): the claims behind the selected node, with their tag, freshness and
  the exact lines they point at.
- Sub-features: claim list, re-verify action, empty and error states.
- How to reach it: select a node on the radar or in the table.
- Keyboard shortcuts: Enter on a selected node; the re-verify button is a normal focusable button.
- Selectors for programmatic control: `evidence-panel`, `evidence-claim`, `evidence-claim-tag`,
  `evidence-claim-freshness`, `evidence-claim-anchor`, `evidence-reverify`, `evidence-outcome`,
  `evidence-empty`, `evidence-no-selection`, `evidence-loading`, `evidence-error`.
- Code location: `ui/src/features/evidence/`.
- Backend/API involved: `GET /api/claims?node=`, `POST /api/verify`.
- Known pitfalls: the outcome line is `aria-live`, so tests must read it after the request resolves;
  a node with no claims is a neutral empty state, never an error.

## Table view
- What it is (user point of view): the accessible equivalent of the radar, one row per node.
- Sub-features: view toggle, keyboard row navigation, selected-row highlight.
- How to reach it: the view toggle in the header, or the `view-table` control.
- Keyboard shortcuts: ArrowUp and ArrowDown move between rows, Enter or Space selects.
- Selectors for programmatic control: `table-view`, `table-row`, `table-empty`, `table-view-toggle`,
  `view-radar`, `view-table`.
- Code location: `ui/src/features/table-view/`.
- Backend/API involved: none of its own; the shell passes the map it fetched.
- Known pitfalls: the table declares its own node type because features may not import each other.

## Theme and language
- What it is (user point of view): light or dark, Spanish or English.
- Selectors for programmatic control: `theme-toggle`, `locale-en`, `locale-es`.
- Code location: `ui/src/App.tsx`, `ui/src/i18n/`, `ui/src/index.css`.
- Known pitfalls: the theme is applied in a mount effect, so a stored light theme can flash dark for
  one frame; the parity test fails if a key exists in one locale only.

## CLI
- `sonda scan [PATH]` with `--json`, `--no-llm`, `--since-days`: scan into the ledger and the map.
- `sonda verify [PATH]` with `--json`, `--ci`, `--base-ref`: re-hash the anchors, gate CI on drift in
  changed files.
- `sonda open [PATH]` with `--port`, `--no-browser`, `--json`, `--ui-dir`: scan when needed and serve the radar on
  `127.0.0.1:7777`. `--ui-dir <path>` serves that directory as the UI instead of the packaged one; it must contain
  `index.html` and never changes the loopback bind.
- `sonda impact <path|symbol>` with `--json`: the blast radius of a node, direct and indirect dependents with their
  distance, co-change partners, the tests that cover each node and the nodes no test covers.
- `sonda trace <route|command>` with `--json`: the flight path from an entry point to persistence; a hop wired by
  dependency injection is reported `inferred` and drawn discontinuous.
- `sonda mission "<intent>"` with `--until net|proposal|receipt`, `--json`, `--no-llm`: run a mission, one line per
  step, stopping at the approval gate. `sonda mission approve <id>` and `sonda mission discard <id>` are the only way
  past that gate. Missions need a model provider, so `--no-llm` refuses instead of running half a mission. The receipt
  is written to `.sonda/missions/<id>/receipt.md` and the record to `.sonda/missions/<id>/mission.json`.
- `sonda report [PATH]` with `--json`, `--no-llm`: render the landing report from the ledger's fresh claims into
  `.sonda/report.md` and `.sonda/report.html`; `inferred` claims are marked, stale and missing are excluded.
- `sonda-mcp` (a console script, not a `sonda` subcommand, because the CLI and MCP surfaces are independent): start the
  stdio MCP server with the seven tools.
- Code location: `src/sonda/cli/`.

## Mission record and receipt
- What it is (user point of view): a mission survives its process, and a finished one leaves a document a person reads
  before keeping the change.
- How to reach it: `sonda mission "<intent>"`, then `sonda mission approve <id>` in any later process.
- Data: `.sonda/missions/<id>/mission.json` (state, steps, evidence) and `.sonda/missions/<id>/receipt.md`
  (redacted markdown quoting every claim with its tag and basis).
- Code location: `src/sonda/missions/` (`record.py`, `receipt.py`).
- Known pitfalls: the receipt is redacted as a whole document before it is written; a mission whose worktree is gone
  refuses to continue instead of pretending.

## API
- Bound to `127.0.0.1` only.
- `GET /api/map`, `GET /api/claims?node=`, `POST /api/verify`.
- `GET /api/impact`, `GET /api/trace`.
- `GET /api/tour`: the five first-day stops, each backed only by confirmed, fresh claims.
- `GET /api/explain?node=`: a model explanation of one node, always `inferred` (I-1).
- `POST /api/missions` with `{"intent", "until"}`: start a mission and return it. A mission that stops during the
  request still answers 200 with its terminal state; an empty intent is 422; no configured provider is 400 and names
  `SONDA_LLM_PROVIDER` before anything is written.
- `GET /api/missions/{id}/events` as `text/event-stream`: replays the events this app already emitted for the mission and
  then streams new ones, one `data:` object per `MissionEvent` with `seq`, closing when the mission is settled. Unknown
  id is 404 before the stream opens. A mission walked by another process cannot replay its past events, because the
  record stores `seq` and not the events themselves.
- `POST /api/missions/{id}/approve`: the only API path past the mission gate (I-9). Unknown id is 404, a mission that is
  not waiting at the gate or already terminal is 409. No `--yes`, no bulk approval, and `sonda.mcp` exposes no approval
  tool.
- `POST /api/missions/{id}/discard`: the way out of a mission without a model (S8, S9). Unknown id is 404, an already
  terminal mission is 409, and it removes the mission worktree while keeping its `sonda/<slug>` branch.
- Code location: `src/sonda/api/`.

## Mission board
- What it is (user point of view): the live column of mission steps under the radar, where every gate step offers
  Approve, Open in editor or Discard and the mission talks as it happens.
- Sub-features: intent form, live step list over SSE, stop reason, receipt path, `vscode://file/` editor link,
  behaviour diff slot.
- How to reach it: the board below the radar; start a mission from its intent form, or from the command bar with any
  text that is not `radar` or `table`.
- Keyboard shortcuts: `Cmd+K` / `Ctrl+K` opens the palette; Enter there seeds the board and starts the mission.
- Selectors for programmatic control: `mission-board`, `mission-empty`, `mission-intent`, `mission-start`,
  `mission-step` (plus `data-step-name` and `data-state`), `mission-step-name`, `mission-step-state`, `mission-state`,
  `mission-stop-reason`, `mission-approve`, `mission-discard`, `mission-open-editor`, `mission-receipt`,
  `mission-diff`, `mission-error`.
- Code location: `ui/src/features/missions/`.
- Backend/API involved: `POST /api/missions`, `GET /api/missions/{id}/events` (SSE),
  `POST /api/missions/{id}/approve`, `POST /api/missions/{id}/discard`.
- Known pitfalls: the board walks every mission to `receipt`; the start POST runs the whole walk synchronously, so the
  steps paint from the stream replay once it returns; a stopped mission is terminal, so both actions disable, and the
  engine keeps the `sonda/<slug>` branch after removing the worktree, so a repeat run needs a fresh intent (the e2e
  suite appends a run token). In e2e the model is the fake provider configured in `ui/playwright.config.ts` via
  `SONDA_LLM_PROVIDER=fake` and `SONDA_LLM_FAKE_REPLIES`.
- The `testdata/fixture-shop` acceptance (branch in a worktree, green net, receipt) runs the derived allowlist `pytest`
  plus `pnpm -C web exec ng test --watch=false`: the fixture ships a stub `ng` in `web/node_modules/.bin` so that
  command exits 0 on an empty suite without installing anything, and it needs a POSIX environment because the sandbox
  cannot launch the Windows `.cmd` pnpm shim.

## Behavior diff
- What it is (user point of view): the per-test table of what the proposed change does, with a verdict per case.
- Sub-features: case rows with before and after, verdict colour and icon and label, legend, honest empty state.
- How to reach it: inside the mission board once the engine produced the cases: the `behavior_diff` step finished or
  the mission reached `receipt`.
- Keyboard shortcuts: none.
- Selectors for programmatic control: `behavior-diff`, `behavior-diff-empty`, `behavior-diff-row` (plus
  `data-verdict`), `behavior-diff-test`, `behavior-diff-before`, `behavior-diff-after`, `behavior-diff-verdict`,
  `behavior-diff-legend`.
- Code location: `ui/src/features/behavior-diff/`.
- Backend/API involved: the mission payload `cases`, carried by `POST /api/missions`,
  `POST /api/missions/{id}/approve` and the SSE events.
- Known pitfalls: the `requested` verdict is a heuristic that compares the test's file with the files the proposal
  asked to touch, so the UI presents it as an inference, never a fact; the table needs a suite that reports per-test
  outcomes (the engine runs pytest with `--junitxml`), and anything else renders the empty state, not an error.

## Command bar
- What it is (user point of view): the `Cmd+K` palette: `radar` and `table` switch the view, any other text seeds a
  mission intent on the board and starts it.
- Sub-features: command parsing, hint buttons, focus trap and focus restore.
- How to reach it: `Cmd+K` / `Ctrl+K` from anywhere.
- Keyboard shortcuts: `Cmd+K` / `Ctrl+K` toggles it, Escape closes it, Tab cycles inside it.
- Selectors for programmatic control: `command-bar`, `command-bar-input`, `command-bar-hint-radar`,
  `command-bar-hint-table`.
- Code location: `ui/src/features/command-bar/`.
- Backend/API involved: none of its own; a mission command reaches `POST /api/missions` through the board.
- Known pitfalls: there is no draft mode: any text that is not exactly `radar` or `table` starts a real mission at the
  gate the moment Enter is pressed; the palette only mounts while it is open, so tests must reopen it each time.

## Impact wave
- What it is (user point of view): what breaks if this node changes, with the tests that cover it.
- Sub-features: direct and indirect dependents, co-change partners, uncovered nodes.
- How to reach it: select a node, then the Impact toggle or the `I` key.
- Keyboard shortcuts: `I`.
- Selectors for programmatic control: `impact-wave`, `impact-row` (plus `data-node-id`),
  `impact-counts`, `impact-empty`, `impact-error`, `view-impact`.
- Code location: `ui/src/features/impact/`, `src/sonda/impact/`.
- Backend/API involved: `GET /api/impact?target=`, `sonda impact <target>`.
- Known pitfalls: a node with no dependents is a real answer, not an error; co-change partners are
  historical signals, not imports.

## Flight trace
- What it is (user point of view): the road from an entry point to persistence, with the hops that are
  only inferred drawn discontinuous.
- Sub-features: hop list with confidence, persistence flag, dead-end reason.
- How to reach it: select a node, then the Flight trace toggle or the `T` key.
- Keyboard shortcuts: `T`.
- Selectors for programmatic control: `flight-trace`, `trace-hop`, `trace-hop-inferred` (with
  `data-confidence="inferred"`), `trace-reaches`, `trace-empty`, `trace-error`, `view-trace`.
- Code location: `ui/src/features/trace/`, `src/sonda/trace/`.
- Backend/API involved: `GET /api/trace?entry=`, `sonda trace <route|command>`.
- Known pitfalls: an injection hop is `inferred` by construction (the import proves the module, not
  the wiring), so it must never be styled like a confirmed hop; a dead end returns its reason instead
  of a partial path presented as complete.

## First-day tour
- What it is (user point of view): the guided walk through five confirmed facts about a repository on the first day.
- Sub-features: five stops (entry points, state, tests, maintainer, hottest zone), prev/next, progress counter.
- How to reach it: the "Tour" button in the header, or `Shift+T`.
- Keyboard shortcuts: `Shift+T` opens, Escape closes.
- Selectors for programmatic control: `tour`, `tour-open`, `tour-stop-<id>`, `tour-prev`, `tour-next`, `tour-close`.
- Code location: `ui/src/features/tour/`, `ui/src/api/tour.ts`.
- Backend/API involved: `GET /api/tour`.
- Known pitfalls: every stop's claims are confirmed and fresh by construction; the hottest stop carries no claims and
  names the node instead, because churn is a metric.

## Node explanation
- What it is (user point of view): a one-paragraph explanation of a node, always tagged `inferred`.
- How to reach it: `GET /api/explain?node=<path>` (the UI surfaces it later).
- Code location: `src/sonda/api/` (`explain_node`).
- Backend/API involved: `GET /api/explain?node=`.
- Known pitfalls: the prompt is redacted before it leaves (I-7); a node with no confirmed claims answers 404.
