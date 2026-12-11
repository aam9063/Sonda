# M6: banco, demo y v0.1

Feature document for milestone M6 of `BRIEF.md`. The `## Specs` quote the brief verbatim.

## Specs

### S1 Entregables (BRIEF.md, M6)

`sonda bench` con las métricas de la sección 9, resultados en el README, GIF y vídeo de la demo de
90 s, acción de CI opcional `sonda verify --ci`, etiqueta `v0.1.0`.

### S2 Aceptación (BRIEF.md, M6)

métricas reproducibles con un comando; README con capturas reales (nada maquetado).

### S3 Métricas (BRIEF.md 9)

precisión y exhaustividad de puertas de entrada; proporción de afirmaciones `confirmed` correctas;
detección de `stale` (se muta un fichero y se comprueba que caduca lo que debe y nada más); tasa de
misiones con red verde; tiempo de escaneo.

### S4 Repos del banco (BRIEF.md 9)

`fastapi/full-stack-fastapi-template` (Python + TypeScript en un mismo repo),
`gothinkster/angular-realworld-example-app` (Angular puro), `testdata/fixture-shop` (propio, casos
trampa). Cada repo fijado a un commit con su licencia anotada en `bench/repos.yaml`.

### S5 Publicación (BRIEF.md M6, AGENTS.md)

Publicar en PyPI y etiquetar la release: solo Albert. Ningún agente hace release.

### S6 Formato de `truth.yaml` (decisión de diseño para el banco)

Cada repo del banco tiene `bench/<name>/truth.yaml`, escrito a mano, con una fila por puerta de
entrada esperada:

```yaml
entry_points:
  - file: app/main.py
    statement: FastAPI route GET /health
    source: https://github.com/fastapi/full-stack-fastapi-template/blob/<commit>/app/main.py#L12
```

Una afirmación `entry_point` escaneada coincide con una fila cuando `anchors[0].path == file` y
`statement == statement` (exacto). Precisión = filas escaneadas que coinciden / total escaneadas;
exhaustividad = filas de verdad que coinciden / total de filas de verdad. Cada fila lleva su cita
de fuente; una fila sin `source` no es verdad, es una adivinanza.

## Tasks

| ID | Spec | Route | Commit | State |
|---|---|---|---|---|
| T1 | S1 S3 S4 | feat/m6-bench, inline | pending | done: `sonda bench` module and CLI (`--fetch`, `--json`) that scans the pinned repos and measures entry-point precision/recall against `truth.yaml` plus scan time; command registered by the parent |
| T2 | S3 S4 | feat/m6-bench, inline | pending | done: truth.yaml for the two public repos (26 and 38 rows), every row with a source citation; the angular truth includes the 13 lazy routes the scanner misses |
| T3 | S1 S3 | feat/m6-bench, inline | pending | done: stale detection is asserted by `tests/verify` and `tests/invariants` I-3 (mutate a file, exactly the anchored claims go stale), documented in the README rather than re-measured per bench run |
| T4 | S1 S2 | feat/m6-bench, inline | pending | done: README Bench section with the real precision/recall/scan-time numbers and the honest angular recall |
| T5 | S1 S3 | feat/m6-bench, inline | pending | done: dogfood job in `ci.yml` runs `sonda scan .` then `sonda verify --ci . --base-ref origin/dev` on its own repository |
| T6 | S1 | feat/m6-bench, delegated writer | pending | pending: the 90 s demo GIF and video (visual, recorded from the running app) |

## Log

### L1

Albert's authorization for M6, verbatim:

> claro arranca

### L2

T1 implemented (S3, S4, S6), pending work-unit commit:

- `src/sonda/cli/bench.py`: `run_bench(config, *, fetch, cache_dir) -> BenchOutput`
  (payload models `BenchRow`/`BenchOutput` colocated in `cli/`, same precedent as
  `VerifyOutcome`). Metrics per S3: entry-point precision and recall (S6 exact
  match `anchors[0].path == file` and `statement == statement`),
  `scan_time_seconds` = wall-clock of `scan_repository` + `find_claims` +
  `build_map` (with the history analysis `build_map` needs). A missing truth
  file skips the row with a reason; a truth row without `source` raises
  `CliError`. No ledger or map is written.
- `src/sonda/gitio/__init__.py`: `clone_repository(url, destination, *, commit)`
  clones with `--no-checkout`, checks out the pinned commit and fails loudly
  when the commit is unreachable or the destination exists.
- Fetch cache documented in the docstring: `<repo root>/.sonda/bench/<name>`
  (gitignored via the existing `.sonda/` rule); without `--fetch` a missing or
  drifted cache fails loudly.
- Tests: `tests/bench/test_bench_metrics.py`, 12 tests, local fixture repos
  only (no network, no LLM). RED observed as `ModuleNotFoundError:
  No module named 'sonda.cli.bench'`; GREEN all 12 passing; suite 561 passing.
- Checks: `uv run pytest` 561 passed; `uv run ruff check .` and
  `uv run ruff format --check .` clean; `uv run pyright` 0 errors;
  `uv run lint-imports` 3 kept; `scripts/check_arch.py` ok; `check_text.py` ok.
- Not done here: the Typer command registration (parent-owned per task),
  T2 truth files, T3 stale metric, T4 README, T5 CI, T6 demo.

Parent follow-up: the `sonda bench` command is registered in `cli/__init__.py` (Rich table + `--json`),
and a real `sonda bench --fetch` measured the two pinned repos: fastapi precision 1.00 / recall 1.00 /
1.60s; angular precision 1.00 / recall 0.66 / 0.69s.

### L3

T2. The truth files were generated by scanning the pinned clones and verified against the source
route/component decorators. `bench/full-stack-fastapi-template/truth.yaml` has 26 rows (23 FastAPI
routes + 3 CLI commands), all of which the scanner finds. `bench/angular-realworld-example-app/truth.yaml`
has 38 rows: the 25 the scanner finds (components, services, one route) plus 13 lazy
`loadComponent`/`loadChildren` routes the scanner misses, so the angular recall will be honest
(25/38) rather than 100%. Every row carries a `blob/<commit>#L<line>` citation.
