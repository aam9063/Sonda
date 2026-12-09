# M2: el radar (solo lectura)

Feature document for milestone M2 of `BRIEF.md`. The `## Specs` below quote the brief
verbatim; they are the acceptance contract, not a summary.

## Specs

### S1 Entregables (BRIEF.md, M2)

API (`/map`, `/claims`, `/verify`), `sonda open`, vista Radar, panel de evidencia, vista de tabla
accesible, i18n ES/EN, modo claro y oscuro, UI empaquetada dentro del wheel.

### S2 Aceptacion (BRIEF.md, M2)

test e2e con Playwright sobre `fixture-shop`: el radar pinta los anillos, al clicar un nodo
aparecen sus afirmaciones con etiqueta y ancla, "Re-verificar" cambia un halo tras mutar el
fichero; `prefers-reduced-motion` desactiva el barrido.

### S3 Metodologia (BRIEF.md, M2)

sustancial. RDD medio. Rama `feat/m2-radar`.

### S4 API local (BRIEF.md 8.3)

FastAPI solo en `127.0.0.1`. `GET /api/map`, `GET /api/claims?node=`, `POST /api/verify`, ... M2
implements the first three; `impact`, `trace`, `tour` and the mission endpoints belong to later
milestones.

### S5 Bind invariante (AGENTS.md 5.1)

The API binds only to `127.0.0.1`, enforced by `tests/invariants/test_bind_localhost.py`.

### S6 Lenguaje visual (BRIEF.md 5)

Anillos concéntricos: 1 Puertas (rutas, CLI, jobs), 2 Aplicación, 3 Dominio, 4 Persistencia y
externos. Los tests orbitan fuera como satélites. Tamano = complejidad; brillo = churn de 90 dias;
color = riesgo; halo discontinuo = tiene afirmaciones `stale`. El color nunca va solo: cada estado
lleva icono y texto. Todo el radar tiene una vista de tabla equivalente navegable con teclado.
Respetar `prefers-reduced-motion`.

### S7 `sonda open` (BRIEF.md 8.1)

`sonda open [PATH]` scan if needed, serve UI on `127.0.0.1:7777`.

## Tasks

| ID | Spec | Route | Commit | State |
|---|---|---|---|---|
| T1 | S4 S5 | worker (api) | feat/m2-radar | FastAPI app on 127.0.0.1 with `/api/map`, `/api/claims`, `/api/verify` and the bind invariant |
| T2 | S7 S1 | worker (api) | feat/m2-radar | `sonda open`: scan when needed, serve the API and the built UI on 127.0.0.1:7777 |
| T3 | S6 | worker (radar) | feat/m2-radar | radar view: rings, nodes, sweep, reduced motion |
| T4 | S1 S2 | worker (ui) | feat/m2-radar | evidence panel with tag and anchor, and the re-verify action |
| T5 | S6 | worker (ui) | feat/m2-radar | accessible table view with keyboard navigation |
| T6 | S1 | worker (ui) | feat/m2-radar | i18n ES/EN and light/dark mode |
| T7 | S2 | worker (e2e) | feat/m2-radar | Playwright e2e on fixture-shop |
| T8 | S1 | worker (packaging) | feat/m2-radar | UI bundled into the wheel |

## Log

### L1

Albert's request, verbatim:

> todo merge. sigue

### L2

`dev` at `5178a85` carries all of M1: `scan`, `scan.rules`, `ledger`, `verify`, `history`, `graph`
and the CLI, with 253 tests green locally and in CI on both merge commits. M2 starts from that
commit.

### L3

Albert's original bootstrap request, verbatim, for continuity with the earlier feature document:

> Vamos a empezar. Lee los md que tienes dentro. Antes de nada vas a subir main al repo remoto y como default branch, de ahi sacas dev e igual,
>  para el remoto y ya podemos empezar a trabajar

### L4

T1 and T2 delegated to a bounded worker. It stopped on a real conflict instead of weakening the
checker: `sonda open` must import `sonda.api` to start the server, and the contracts in
`pyproject.toml` forbid it because `cli`, `api` and `mcp` sat in one layer plus an independence
contract over all three.

The worker proposed deleting the independence contract and putting `api` under `cli | mcp`, which
would have made `mcp -> api` legal too. The decision taken instead is narrower: `api` becomes its own
layer below `cli | mcp` and above `missions | report`, and the independence contract now covers
`cli` and `mcp` only. Consequences, stated on purpose:

- `cli -> api` is legal: the command line is a composition root that starts the server.
- `mcp -> api` stays illegal, because both live in the same layer.
- `api` may import `missions` and `report` when the mission endpoints arrive in M4, which is the
  shape `BRIEF.md` 8.3 already describes.

`uvicorn` is now a declared dependency: the worker imported it and it was only reachable through
`mcp`, so leaving it transitive would have been a hidden dependency.

### L5

T3 (the radar) delegated to a bounded worker. Three deviations had to be decided, because the map
payload does not carry everything the visual language asks for:

- Size encodes import degree, not "complexity": `RepositoryMap` has no complexity metric. The brief's
  wording stays aspirational until the graph computes one; the proxy is documented in the layout
  module and in the legend.
- Tests do not orbit as satellites: node data has no test-location signal. The rules emit
  `test_location` claims, so T4 can attach orbit membership from `/api/claims` when it wires
  freshness; until then the radar says nothing about tests rather than guessing.
- The stale halo is a prop (`staleNodeIds`), and `/api/map` has no freshness. Wiring it from
  `/api/claims` is T4's job; the radar itself never invents staleness.

Two platform notes for later slices: the fixture generator failed once with a `PermissionError` on a
stale git object lock (a leftover from two builds at once) and regenerates cleanly after removing
`testdata/fixture-shop/repo`; and the component tests carry a `@vitest-environment jsdom` pragma
because a new vitest config outside `ui/tsconfig.json` trips the ESLint project service.

### L6

T4, T5 and T6 delegated together because they share `App.tsx` and the two i18n files; splitting them
would have produced three conflicting edits of the same files. All green: 70 UI tests and 280 Python
tests, `check.sh` exit 0.

The gap L5 recorded is closed: the shell now fetches `/api/claims` once, derives the stale node ids
from the anchor paths and feeds them to the radar, so a stale node finally shows its dashed halo in
the live app. The shell also supplies the map to both views, which is why `Radar` gained an optional
`map` prop: `undefined` keeps its own fetch path for tests that mount it alone.

Two decisions worth writing down:

- `ui/src/App.test.ts` sits next to `App.tsx`. The worker flagged it because only `App.tsx` was
  listed, but a test beside the file it covers is the repository convention and the composition it
  verifies (view toggle, theme persistence, stale wiring) has no other home. Ratified.
- Features cannot import each other (the ESLint zones), so `table-view` declares its own node type
  and both features declare their `onSelect` locally; the shell, which may import features, composes
  them. `radar/index.ts` re-exports the map parser so the shell shares one parsing path.

Known, accepted for M2: a stored light theme can flash dark for one frame because `index.html` has no
inline theme script, and a failure of the all-claims request is silent (no halos). Both belong to the
polish pass after T7 proves the flow end to end.

### L7

T7 delegated. Six Playwright tests now prove every clause of the milestone's acceptance line through
the Feature Map selectors: rings and nodes, a node's claims with tag and anchor, re-verify reporting
freshness, re-verify flipping a node to stale with its dashed halo after an anchored line changes,
reduced motion removing the sweep while the nodes still render, and the table listing one row per
node with selection opening the panel.

Two real defects surfaced while making it repeatable, and both were worth the detour:

- The end-to-end reset could not be "scan again": `run_scan` never resets the freshness of a claim id
  it already knows, which is I-3 doing its job. The repeatable reset is the deterministic fixture
  generator.
- That generator could not rebuild over an existing fixture on Windows, because git writes its object
  files read-only and `shutil.rmtree` refuses to delete them. This is the same `PermissionError` an
  earlier slice recorded as a "stale lock": it was a defect, not a race. `build` now passes a
  `onexc` handler that clears the read-only bit, and the generator runs twice in a row cleanly.

Two smaller cleanups: `ui/index.html` declares an empty icon so Chromium stops logging a favicon 404,
which let the spec drop its console-error filter, and `sonda open --ui-dir` serves a development build
so the end-to-end stack never depends on packaging.

The CI job gained fixture build, Chromium install and the e2e run; those steps are mirrored from a
locally verified sequence but have not yet executed on GitHub Actions.

### L8

T8 closes M2. A hatchling build hook forces `ui/dist` into the wheel at `sonda/api/static/`, which is
the path `sonda.api` already resolves beside its module, and it runs `pnpm -C ui build` only when the
build is missing or older than `ui/src`. Without pnpm it stays quiet when a build exists and otherwise
fails naming the prerequisite. Editable installs never touch Node, pinned by a test, because
`uv sync` is a developer loop and must not depend on the UI toolchain.

Proof, not a unit test alone: `uv build --wheel` produces `sonda/api/static/index.html` plus its
assets, and CI gained a `wheel-ui` job that lists the built wheel and fails when the UI is missing.
Local evidence at the time of writing: 33 files in the wheel, `index.html` 428 bytes, and
`unzip -p` showing the real `<!doctype html>` document.

`hatch_build.py` is packaging glue at the repository root: it never ships inside the wheel, it is the
only place allowed to call `pnpm`, and it is outside `scripts/check_arch.py`'s scope by construction
because that check scans `src/sonda`. It is typed and ruff-checked but out of pyright's include list,
since hatchling only exists in the build isolation environment; the CI wheel job is its real
integration test.

M2 is complete: API, `sonda open`, radar, evidence panel with re-verify, table view, themes, i18n,
Playwright acceptance on `fixture-shop` and the UI inside the wheel. M3 (impact and flight trace)
stays blocked until Albert authorizes it, per the pattern established in `BRIEF.md` 14.
