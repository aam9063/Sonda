# M1: escaneo determinista y libro de evidencia

Feature document for milestone M1 of `BRIEF.md`. One task per work unit, each with its linked
`S#`, its route and the commit that holds it. The `## Specs` below quote `BRIEF.md` verbatim;
they are the acceptance contract, not a summary.

## Specs

### S1 Entregables (BRIEF.md, M1)

`scan`, `scan.rules` (Python y TypeScript/Angular), `history`, `graph`, `ledger`, `verify`;
`sonda scan` y `sonda verify` con salida Rich y `--json`.

### S2 Aceptacion (BRIEF.md, M1)

invariantes I-1, I-2, I-3 e I-8 con tests (incluido `hypothesis` para el re-hash);
`fixture-shop` produce las puertas esperadas; mutar un fichero del fixture deja `stale`
exactamente las afirmaciones ancladas a él.

### S3 Metodologia (BRIEF.md, M1)

sustancial, documento de feature `odd/tasks/m1-scan-ledger.md`. Un RED por regla pedida.
RDD: alto en el ledger y `verify` (son el contrato de confianza de todo el producto): commit
propio para las invariantes.

### S4 I-1 (BRIEF.md 6.3)

`tag == "confirmed"` exige `basis` de tipo `rule:` o `command:`. Un `llm:` nunca produce
`confirmed`; el ledger lo rechaza al escribir

### S5 I-2 (BRIEF.md 6.3)

Toda afirmación tiene al menos un `Anchor` o un `Run` asociado

### S6 I-3 (BRIEF.md 6.3)

`verify` recalcula el hash en el HEAD actual: distinto pasa a `stale`, fichero ausente pasa a
`missing`. Nunca vuelve a `fresh` sin re-ejecutar la regla o el comando que la originó

### S7 I-8 (BRIEF.md 6.3)

Una búsqueda vacía nunca se registra como prueba de ausencia: se registra como límite de
cobertura

### S8 Modelo de datos (BRIEF.md 6.2)

`Anchor(path, start_line, end_line, content_sha256, commit)`, `Claim(id, kind, statement, tag,
basis, anchors, freshness, created_at, verified_at)`, `Run(id, argv, cwd, exit_code,
stdout_sha256, stdout_excerpt, duration_ms, started_at)`. `Claim.kind` es uno de `entry_point`,
`edge`, `persistence`, `test_location`, `owner`, `risk`, `behavior`, `note`. `Claim.tag` es uno
de `confirmed`, `inferred`, `unverified`. `Claim.basis` es `rule:<rule_id>` |
`command:<run_id>` | `llm:<call_id>`. `freshness` es `fresh`, `stale` o `missing`.

### S9 CLI (BRIEF.md 8.1)

`sonda scan [PATH]` y `sonda verify [--ci]`. Todas las órdenes aceptan `--json` y `--no-llm`.
Con `--no-llm` el mapa, la verificación, el impacto y el trazado funcionan completos.

### S10 Puertas de entrada esperadas en fixture-shop

Python: las rutas FastAPI de `app/api/users.py` (`GET /users/`, `POST /users/`), la ruta por
decorador propio de `app/routes_custom.py` (`/legacy/ping`) y `GET /health` de `app/main.py`.
TypeScript: la ruta Angular `users` y el servicio `UsersService`. Los tests viven en
`tests/test_users.py`. El código generado (`app/generated/schema.py`) no es una puerta.

### S11 Coherencia de bases

Ninguna afirmación `confirmed` puede escribirse con `basis` vacío, `basis` desconocido o más de
un prefijo. `command:` exige un `Run` registrado. `rule:` exige un `rule_id` no vacío.

## Tasks

| ID | Spec | Route | Commit | State |
|---|---|---|---|---|
| T1 | S8 | inline | 95db0a1 | shared pydantic models for Anchor, Claim, Run |
| T2 | S4 S5 S6 S7 S11 | worker, high risk, own commit | 77b7f92 + read-integrity fix | SQLite ledger enforcing I-1, I-2, I-8 and recording freshness |
| T3 | S6 S2 | worker, high risk, own commit | feat/m1-verify | `verify` re-hashes anchors at HEAD, `--ci` exit code, hypothesis property for the re-hash |
| T4 | S1 | inline | 25a847c + e9f8f61 | `scan`: git ls-files, stack detection from manifests, tree-sitter parse, generated-code split |
| T5 | S1 S10 | worker (python rules) | e60e428 | `scan.rules` for FastAPI, Flask, Django, CLI entry points and test locations |
| T6 | S1 S10 | worker (typescript rules) | e60e428 | `scan.rules` for Angular routes, components and injectable services |
| T7 | S1 | worker (history + graph) | feat/m1-history-graph | `history`: churn, co-change and current owners from `git log --numstat` |
| T8 | S1 | worker (history + graph) | feat/m1-history-graph | `graph`: nodes, edges, ring assignment, risk score, `map.json` |
| T9 | S9 | worker (cli) | feat/m1-cli | `sonda scan` and `sonda verify` with Rich output and `--json` |
| T10 | S2 | inline | feat/m1-cli | fixture-shop expectations for template traps and the stale mutation test |

## Log

### L1

Albert's original request, verbatim:

> Vamos a empezar. Lee los md que tienes dentro. Antes de nada vas a subir main al repo remoto y como default branch, de ahi sacas dev e igual,
>  para el remoto y ya podemos empezar a trabajar

### L2

M0 delivered as four chained PRs (#1 to #4) because the native reviewer rejects a candidate
above roughly 1300 to 2700 diff lines with `lens_context_budget_exceeded`. Merged into `dev` on
2026-12-09. `scripts/check.sh` green locally and in CI on the last two slices.

### L3

Albert authorizes M1, verbatim: `ok sigue`. Branch chain starts with `feat/m1-ledger` from
`dev` at `f9f4b7b`.

### L4

Independent verifier run on T2 (`Risk: item 1`), read-only, adversarial. Findings and how they
were resolved:

- Read path had no invariant check: a row poisoned to `confirmed` with `llm:` basis came back
  through `get_claim` and `export_jsonl` as valid evidence. **Fixed**: `get_claim` rehydrates
  through `Claim.model_validate` and re-runs the basis and evidence checks, and turns either
  failure into `LedgerViolationError` naming the claim. Pinned by
  `tests/ledger/test_read_integrity.py`.
- One corrupt row (for example `freshness = 'HOT'`) raised a raw pydantic error and lost the
  whole book, breaking the "legible ledger.jsonl" deliverable. **Fixed** the same way: the error
  is now a `LedgerViolationError` naming the offending claim, fail-closed by design: an evidence
  file that cannot be trusted is not exported silently.
- `rule:` with a whitespace-only or padded reference was accepted. **Fixed**: the reference must
  be non-empty and must not differ from its stripped form.
- Every `sqlite3.IntegrityError` in `add_claim` reported "already exists", masking a NOT NULL or
  foreign-key failure. **Fixed**: only UNIQUE and PRIMARY KEY map to "already exists"; anything
  else reports the real cause.
- `hash_lines("", 1, 1)` returned the digest of the empty string. **Fixed**: an empty text has
  no line 1 and raises `ValueError`.
- I-8 heuristic is evadable and only applied to `kind == "note"`. **Kept as is, deliberately**:
  a keyword guard cannot be made sound, and widening it to every kind blocks legitimate notes
  ("GET /users/ returns 404 Not Found"). The structural guarantee is that `scan` records an
  empty search through `add_coverage_limit`, never as a claim; the keyword guard is a second
  line of defence for notes only. T4 and T5 must call `add_coverage_limit` by construction, and
  T10 must pin that with the fixture.
- Dangling run references after an external deletion are now fail-closed on read because
  `get_claim` re-checks I-2.

Constraints this hands to T3 (`verify`), from the same verification:

1. Capture and verify must read file content with `newline=""`. Reading with universal newlines
   strips `\r`, so every anchor in a CRLF checkout would be marked `stale` falsely. Verified
   difference: `c8dba689...` with `newline=""` against `4fdbc441...` without.
2. Line counting must match `hash_lines`, which splits on `\n` (a trailing newline yields a
   phantom final empty line), not `splitlines()`.
3. A hash computed from text re-encoded as UTF-8 will not match file bytes in another encoding
   or with a BOM; `verify` compares against the same convention the capture used.

### L5

T3 (`sonda.verify`) implemented test-first by a bounded worker, then verified by an independent
read-only verifier (`Risk: item 1`). Verdicts: I-3 monotonicity pass, read convention pass,
determinism pass, persistence pass, flaky property test not reproduced (10 explicit hypothesis
seeds plus 5 suite runs, all green).

Applied from the verification:

- `should_fail_ci` normalizes both sides with `Path(...).as_posix()` so a `./` prefixed path or a
  Windows backslash path still matches a posix anchor.
- The CI gate now requires the *drifted* anchor to be in the changed set, not merely any anchor
  of a stale claim. A claim whose drift sits in an untouched file no longer fails an unrelated
  CI run.
- Six regression tests pinned from the verifier's probes: seeded `stale` with identical content
  stays `stale`, a directory where the file should be is `missing`, invalid ranges are `missing`
  with a reason, a lone `\r` file verifies under the capture convention, path normalization in
  the gate, and a two-anchor claim failing only on its drifted anchor.

Deferred, with the reason:

- `verified_at` is never written by `verify`. Nothing in S6 needs it; the "last verified" display
  arrives with the CLI and API in T9, and that is where a `mark_verified` write belongs, so the
  trust contract is not widened without a consumer.
- Capture convention handoff (L4 constraint 1) is now duplicated in `tests/verify/conftest.py`.
  T4/T5 must compute `content_sha256` with the same read (`utf-8-sig`, `newline=""`); a shared
  helper belongs to T4, when `scan` first captures an anchor.

### L6

T4 was implemented by a bounded worker and then verified by an independent read-only verifier
(`Risk: item 1` and item 5). Three blockers and four gaps, all fixed in `e9f8f61` and pinned by
`tests/scan/test_scan_regressions.py`:

- B1: `_run_git` used `text=True` without an encoding, so git output was decoded with the locale
  and a tracked `café.txt` came back as `cafÃ©.txt`; `capture_hash` would then fail to find the
  file. Fixed with `encoding="utf-8"` (git emits UTF-8 with `-z`). Mutation proof: restoring
  `text=True` makes the regression test fail.
- B2: `.tsx` was parsed with the TypeScript grammar, so valid JSX produced `ERROR` nodes and the
  file landed in `parse_failures`. Fixed by selecting the tsx parser for `.tsx`.
- B3: a tracked file deleted from the worktree made `_parse_file` raise and abort the whole scan.
  Fixed: `OSError` becomes a `ParseFailure` with a reason and the scan continues.
- G1: `detect_stack` walked the tree (including untracked manifests) while `scan_repository` used
  only tracked ones, so the two surfaces could disagree. Fixed: `detect_stack(repo, paths=None)`;
  `scan_repository` passes the tracked list and both agree by construction.
- G2: `capture_hash` had no containment guard and would hash a file outside the repository, or
  follow a symlink that escapes it. Fixed: resolve and require the target to stay under the root.
- G4: the generated marker was read from the first 5 lines, so a generator that emits a license
  header was misclassified. Widened to 10 lines.
- G3 (`.pyi` classified as `other`) is accepted as the documented extension-primary rule.

Measured by the same verifier on 2000 small files: 10.72 s cold, 0.51 s warm, peak 2.3 MB of
Python allocations, no descriptor growth, which extrapolates to about 27 s for 5000 files inside
the BRIEF target of 60 s.

T5 and T6 were implemented by two workers with disjoint surfaces in one worktree, each test-first.
Their honesty guards matter more than their hits: a route path built from a variable, a component
reached only through Angular DI, an unexported function and a spec without hooks all produce no
claim, per BRIEF section 11. Rules never record coverage limits; that stays with whoever owns the
ledger (I-8). The registry `sonda.scan.rules.find_claims` picks the stacks from the scan result.

### L7

T7 and T8 were delegated together to one worker because the graph consumes the history signals.
The worker hung in its own validation and was cancelled after 25 minutes; the parent diagnosed and
finished the unit.

What the hang was: `_import_distances` walked ring propagation with a `while frontier` loop that
tested `distances[neighbour] == 4` where 4 is also the default value, so a cycle between ring-4
nodes requeued them forever. Found with `pytest -o faulthandler_timeout=25`, which printed the
exact line, and fixed with an explicit `assigned` set and a ring cap. Lesson for later units: a
default value that doubles as "unassigned" is a defect waiting for a cycle.

Fixed on top, each with evidence:

- `git log --since=400.days` is an approximate git date expression, not "400 days ago": the window
  boundary moved with the time of day and dropped a commit dated exactly 400 days back. The query
  now asks for one extra day and the exact `committed_at` filter stays authoritative in Python.
- `log_numstat` raised `GitError` on a repository without commits. Now a path that is not a
  repository fails loudly and a repository with no commits returns an empty log.
- One churn expectation forgot the deleted lines; the product rule is added plus deleted, and the
  test now asserts it.
- pyright reported 246 errors in the new test packages, all from untyped fixtures and parameters.
  A bounded worker annotated them (and only them) to zero, without `type: ignore`, `cast` or `Any`.
- `ruff format` with `target-version = "py314"` rewrites `except (A, B):` into the parenthesless
  PEP 758 form, which the native reviewer already rejected once as a BLOCKER and which reads like
  Python 2 to a human. The formatter now targets `py313`, so the parentheses stay; the project
  still requires Python 3.14.

### L8

T9 delegated to a bounded worker. It stopped on a real architectural gap instead of working around
it, which is the behavior I want: `sonda verify --ci` needs `git status` and `git diff`, every
subprocess belongs to `sonda.gitio`, and `gitio` had no public runner for those two queries. Reusing
the private `_run_git` from the CLI failed pyright strict, and the escape hatches AGENTS.md bans were
the only alternatives.

Decision: `gitio.changed_paths(repo, base_ref)` is now public, with its own tests, and the CLI calls
it. That keeps one module owning git, keeps `_run_git` private, and gives T10's gate the same typed
question the command asks.

### L9

T10 closes M1's acceptance criteria with an end-to-end gate over `fixture-shop` built in-process:
`tests/cli/test_stale_gate.py` scans, verifies, mutates exactly one anchored file and asserts that
the `stale` claims are exactly the ones anchored to that file, that no anchored claim stays `fresh`,
and that the CI gate fails for drift inside the changed set and passes for drift committed out of
view.

Two follow-ups from the CLI review were fixed inside this candidate rather than left behind:
`--no-llm` is proven to be a no-op by comparing two runs over a stable repository state (the earlier
assertion compared a first run with a second and was measuring coverage-limit deduplication), and an
unresolvable `--base-ref` now reads as a reported CLI error instead of a raw git failure.

M1 is complete: scan, rules, ledger, verify, history, graph and CLI, with I-1, I-2, I-3 and I-8
pinned by tests and the stale gate proven end to end. M2 (the radar) stays blocked until Albert
authorizes it, per BRIEF section 14.

### L10

The unreproducible failure L5 recorded is now explained and fixed. It was hypothesis'
`DeadlineExceeded`: the default 200 ms per-example deadline measures disk latency in property tests
that write real files, and under load a first example took 572 ms. It reproduced in a full
`scripts/check.sh` run after the CLI slice, which is the load the earlier isolated runs did not
have. `tests/conftest.py` now registers a `sonda` profile with `deadline=None` and loads it, so the
properties assert invariants instead of timings. Two consecutive full runs are green.

The CLI slice also produced two platform-only failures that are worth remembering, because both
were test defects and neither was visible on Windows: Rich wraps paths and the help panel at 80
columns, so an assertion on a whole file name fails on a narrow terminal, and the stale-gate test
appended drift at the end of the file, outside the anchored range. The console width is now pinned
in the CLI tests, and the gate mutates the first line of every anchor that points at the file.
