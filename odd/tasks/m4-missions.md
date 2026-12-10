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

| ID | Spec | Route | State |
|---|---|---|---|
| T1 | S4 S10 S11 | feat/m4-sandbox | `sandbox`: worktree on `sonda/<slug>`, allowlist, timeouts, cleanup, `Run` per command (I-4, I-5) |
| T2 | S4 S10 S11 | feat/m4-sandbox | secret redaction before any LLM request and in `stdout_excerpt` (I-7), own commit and independent verifier |
| T3 | S6 S10 S11 | feat/m4-missions | `llm` client with fake provider, schema-validated output, always `inferred` (I-1, I-7) |
| T4 | S5 S10 | feat/m4-missions | `missions` state machine `locating → impact → net → proposal → behavior_diff → receipt`, stop on `red_net` (I-6) |
| T5 | S5 S9 S10 | feat/m4-missions | mission receipt `receipt.md` and persisted mission record |
| T6 | S7 | feat/m4-missions | `sonda mission "<intent>" [--until net\|proposal]` and `approve\|discard` with Rich and `--json` |
| T7 | S8 S12 | feat/m4-mission-ui | `POST /api/missions`, `GET /api/missions/{id}/events` (SSE), `POST /api/missions/{id}/approve` |
| T8 | S9 | feat/m4-mission-ui | mission board, behavior diff and command bar (`Cmd+K`) |
| T9 | S2 | feat/m4-mission-ui | Playwright acceptance on fixture-shop and Feature Map rows |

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
