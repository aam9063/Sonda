# M4: misiones con red de seguridad

Feature document for milestone M4 of `BRIEF.md`. The `## Specs` quote the brief verbatim.

## Specs

### S1 Entregables (BRIEF.md, M4)

`missions`, `sandbox`, `llm` (generación de tests de caracterización y de propuesta), SSE, barra de
comandos `Cmd+K`, tablero de misión, diff de comportamiento, recibo, `sonda mission`.

### S2 Aceptacion (BRIEF.md, M4)

I-4, I-5, I-6, I-7 e I-9 con tests; una misión sobre `fixture-shop` termina con rama en worktree, red
verde y recibo; una misión con red roja se detiene en `stopped/red_net`; un fichero `.env` sembrado
en el fixture nunca aparece en ninguna petición al LLM (test con cliente simulado).

### S3 Metodologia (BRIEF.md, M4)

sustancial, documento propio. RDD **alto**: `sandbox` (ejecuta comandos) y la redacción de secretos
van cada uno en su commit y con verificador independiente. Ramas: `feat/m4-sandbox`,
`feat/m4-missions`, `feat/m4-mission-ui`.

### S4 `sandbox` (BRIEF.md 7)

`git worktree add` sobre una rama `sonda/<slug>`, allowlist, timeouts, limpieza. Salida: aislamiento.

### S5 `missions` (BRIEF.md 7)

Máquina de estados `locating → impact → net → proposal → behavior_diff → receipt`. Salida: recibo en
`.sonda/missions/<id>/receipt.md`.

### S6 `llm` (BRIEF.md 7)

Resúmenes, tour, generación de tests de caracterización, propuesta de cambio; salida validada con
esquema. Siempre `inferred` o artefactos que luego se prueban ejecutándolos.

### S7 CLI (BRIEF.md 8.1)

`sonda mission "<intent>" [--until net|proposal]`, `sonda mission approve|discard <id>`. Todas las
órdenes aceptan `--json` y `--no-llm`.

### S8 API (BRIEF.md 8.3)

`POST /api/missions`, `GET /api/missions/{id}/events` (SSE), `POST /api/missions/{id}/approve`.

### S9 UI (BRIEF.md 5 y mapa de features)

Tablero de misión: columna de pasos en vivo (SSE) sincronizada con el radar; cada paso es una
compuerta con "Aprobar", "Abrir en editor" o "Descartar". Diff de comportamiento: tabla de casos con
antes y después, verde igual, ámbar cambio pedido, rojo cambio no pedido. Barra de comandos con
`Cmd+K` / `Ctrl+K`.

### S10 Invariantes aplicables (BRIEF.md 6.3)

- I-4: Las misiones solo escriben dentro de su worktree. Jamás tocan el árbol de trabajo principal,
  jamás hacen push ni merge.
- I-5: Solo se ejecutan comandos de la allowlist derivada del stack detectado (por ejemplo `pytest`,
  `pnpm test`), con timeout, y siempre quedan registrados como `Run`.
- I-6: La red (tests de caracterización) debe pasar en verde sobre el código intacto antes del paso de
  propuesta. Si no, la misión se detiene en `stopped` con motivo `red_net`.
- I-7: Nada que coincida con patrones de secretos (`.env*`, claves, tokens) sale de la máquina hacia
  el LLM; los fragmentos se redactan antes de enviarse y en `stdout_excerpt`.
- I-9: Las compuertas de misión solo las aprueba una persona (UI o `sonda mission approve`). El
  servidor MCP no expone aprobación.

### S11 Capas (BRIEF.md 5.1 y AGENTS.md 5.1)

`sonda.llm` no importa `sonda.ledger`: la salida del modelo llega al ledger solo por orquestación,
con `basis="llm:<id>"`, y nunca como `confirmed` (I-1). Solo `sonda/gitio/` y `sonda/sandbox/`
importan `subprocess`; solo `sonda/ledger/` importa `sqlite3`.

### S12 Rendimiento de SSE (BRIEF.md 4, AGENTS.md 4)

Los eventos de misión llegan a la UI en menos de 500 ms desde que el motor los emite, medido sobre el
fixture.

## Tasks

| ID | Spec | Route | Commit | State |
|---|---|---|---|---|
| T1 | S4 S10 S11 | feat/m4-sandbox, inline | `284dfa0`, `2a5415e` | done: worktree on `sonda/<slug>`, allowlist, timeouts, cleanup, `Run` per command (I-4, I-5) |
| T2 | S4 S10 S11 | feat/m4-sandbox, inline | `ef0ac10`, `4e27dc4` | done: redaction of a run excerpt (I-7), independent verifier run |
| T3 | S6 S10 S11 | feat/m4-sandbox, inline | `288d7bd` | done: `llm` client, schema-validated output, always `inferred` (I-1, I-7) |
| T4 | S5 S10 | feat/m4-missions, delegated writer | pending | `missions` state machine with the approval gate and the `red_net` stop (I-6, I-9) |
| T5 | S5 S9 S10 | feat/m4-missions | pending | mission receipt `receipt.md` and persisted mission record |
| T6 | S7 | feat/m4-missions | pending | `sonda mission "<intent>" [--until net\|proposal]` and `approve\|discard` with Rich and `--json` |
| T7 | S8 S12 | feat/m4-mission-ui | pending | `POST /api/missions`, `GET /api/missions/{id}/events` (SSE), `POST /api/missions/{id}/approve` |
| T8 | S9 | feat/m4-mission-ui | pending | mission board, behavior diff and command bar (`Cmd+K`) |
| T9 | S2 | feat/m4-mission-ui | pending | Playwright acceptance on fixture-shop and Feature Map rows |

## Log

### L1

Albert's authorization for M4, verbatim, in reply to "Autorizás empezar M4?":

> si

### L2

Albert's standing instruction for this session, verbatim:

> 3. Si el PR #14 ya está mergeado, verificá que TODOS sus commits estén en dev
>    (`git merge-base --is-ancestor <sha> origin/dev`), no sólo que el PR diga MERGED:
>    en esta sesión un PR se cerró con el primer commit y el resto quedó afuera.
> 4. M4 no lo arranques sin que yo lo autorice.

### L3

State verified before planning, `origin/dev` at `9d2e97a`:

- PR #14 is `MERGED`, and all six of its commits (`1a9dacc`, `76cca33`, `688da9e`, `48b77b2`,
  `c2128ee`, `4de795d`) are ancestors of `origin/dev`. No commit was left behind this time.
- No open pull requests.
- `src/sonda/sandbox/`, `src/sonda/missions/` and `src/sonda/llm/` hold only an empty `__init__.py`:
  M4 starts from nothing, so every module is written in this milestone.
- `tests/invariants/` covers I-1, I-2, I-3 and I-8 today. I-4 to I-7 and I-9 are new work here.
- Subagent spawning works again in this session (the earlier `spawn pi ENOENT` is gone), so M4 can
  delegate writers where a delegation reason holds.

### L4

T1 (`sandbox`) and T2 (redaction) were written inline, because both are small enough to keep the
whole contract in one head and the delegation triggers did not fire for them.

RDD per work-unit commit, all assessed against the boundary `4de795d` and then `2a5415e`:

| Commit | Unit | Tier | Review | Verifier |
|---|---|---|---|---|
| `284dfa0` | sandbox (I-4, I-5) | high (`process_boundary` plus an escalation on item 2) | approved, authority burned | found an I-4 blocker |
| `2a5415e` | sandbox fix, own commit | covered by the same slice | n/a | n/a |
| `ef0ac10` | redaction (I-7) | high (item 2) | approved, authority burned | found I-7 blockers |
| `4e27dc4` | redaction fix, own commit | next slice | pending | n/a |

What the two reviewers said, and what was done about it:

- Advisory `R4-001` (ledger optional, so a run could be executed unrecorded) was real. `Sandbox`
  now requires a ledger, which makes I-5 hold by construction.
- Advisory `R3-002` (worktree paths with spaces) did not reproduce: `list_worktrees` splits on
  lines, so a path with spaces is returned verbatim. Pinned with a test instead of changing code.
- The advisory set also named three real redaction false negatives, now fixed in `4e27dc4`: a quoted
  value was redacted only up to its first word, a bearer header lost its specific marker, and a
  colon assignment came back with an equals sign.
- A fourth false negative appeared while testing the llm client: the generic assignment rule ate
  the marker a previous rule had written, so `token: <github token>` lost its name. Closed with a
  lookahead and pinned.

The two independent verifiers (BRIEF asks for one on `sandbox` and one on redaction) were the
valuable part of this unit, because both found blockers the review had approved:

- I-4 containment: a `mission_id` with `../..`, a `mission_id` holding an absolute path, and a
  `.sonda/missions` that is a symlink to another directory all placed the worktree outside the
  repository. Fixed in `d2dd126`: the id and the slug must be plain segments and the resolved
  worktree path must stay inside the resolved repository. Re-probed by hand after the fix.
- I-7 patterns: `KEY=` and `ENCRYPTION_KEY=` leaked because the rule had no bare `key` keyword,
  `assert user.password == "hunter2"` leaked the value through pytest output, a bare Google and a
  bare Stripe key were missed, `postgres://:pass@host` was missed, a private key block truncated
  before its `END` line leaked its body, a token split across a newline leaked both halves, and
  `token_type = "Bearer"` was mangled. Closed with tests in the next commit of this slice.

Delegation, and why it changed mid-milestone: after the context backstop was signalled, the two
verifier blockers were handed to two writers with disjoint surfaces (`src/sonda/sandbox/` and
`src/sonda/models/redact.py`), and T4 was handed to a third writer with an explicit public contract
so the CLI and the API can consume it without rework.

### L5

The slice `ef0ac10..994a97f` (redaction fixes, sandbox containment, llm client) went through its own
native review with the risk, resilience and reliability lenses: approved, authority burned, four
advisory findings, none blocking.

Three of them are about the model client and are answered with a decision rather than code:

- `R4-001` (a new connection per call) and `R4-003` (a fixed 60 second timeout): Sonda is local and
  first, and a mission asks the model a handful of times, not thousands. A pooled client and a
  configurable timeout are worth revisiting when M5 adds the tour and node explanations, which do
  multiply the calls.
- `R4-002` (no retry on a transient 5xx): deliberate. A retry spends the user's tokens without
  telling them, and a failed model call is not a failure of the mission: the mission stops with a
  reason the human can read. Silently retrying behind their back is the behaviour this product
  exists to avoid.
- `R3-001` (greedy `{...}` scan on a malformed answer): the answer is bounded by the provider's
  max tokens and every response is validated by a schema right after, so the scan cost is not on a
  path a user can feel. Kept simple on purpose.
