# M3: impacto y trazado de vuelo

Feature document for milestone M3 of `BRIEF.md`. The `## Specs` quote the brief verbatim.

## Specs

### S1 Entregables (BRIEF.md, M3)

`impact`, `trace`, onda de impacto y trazado animado en la UI; `sonda impact` y `sonda trace`.

### S2 Aceptacion (BRIEF.md, M3)

en `fixture-shop`, el impacto de un modelo incluye sus dependientes conocidos y los tests que lo
cubren; el trazado de una ruta llega a persistencia; los saltos por inyección salen discontinuos y
`inferred`.

### S3 Metodologia (BRIEF.md, M3)

sustancial. RDD medio. Rama `feat/m3-impact-trace`.

### S4 `impact` (BRIEF.md 7)

Dependientes inversos + co-cambio + tests que cubren. Salida: onda de impacto.

### S5 `trace` (BRIEF.md 7)

Camino desde una puerta hasta persistencia; saltos dinámicos marcados `inferred`.

### S6 CLI (BRIEF.md 8.1)

`sonda impact <path|symbol>` y `sonda trace <route|command>`. Todas las órdenes aceptan `--json` y
`--no-llm`.

### S7 API (BRIEF.md 8.3)

`GET /api/impact`, `GET /api/trace`.

### S8 Lenguaje visual de las dos vistas (BRIEF.md 5)

Onda de impacto: clic en un nodo, "¿qué rompo si toco esto?": onda expansiva por dependientes
directos, indirectos y de co-cambio. Contador por anillo y tests que cubren cada nodo tocado.

Trazado de vuelo: eliges una puerta y un paquete luminoso recorre los saltos hasta persistencia.
Cada salto es una afirmación con su cita; los saltos dinámicos (inyección, decoradores) se pintan
discontinuos y `inferred`.

### S9 Invariante aplicable (BRIEF.md 6.3, I-1)

`tag == "confirmed"` exige `basis` de tipo `rule:` o `command:`. Un salto que sólo se puede inferir
por inyección, decorador o variable no puede llegar como `confirmed`: se emite `inferred` con el
motivo, y la UI lo dibuja discontinuo.

## Tasks

| ID | Spec | Route | Commit | State |
|---|---|---|---|---|
| T1 | S4 | inline (subagents unavailable) | feat/m3-impact-trace | `impact`: inverse dependents, co-change and covering tests as one report |
| T2 | S5 S9 | inline (subagents unavailable) | feat/m3-impact-trace | `trace`: path from an entry point to persistence, dynamic hops `inferred` |
| T3 | S6 | inline | feat/m3-impact-trace | `sonda impact` and `sonda trace` with Rich and `--json` |
| T4 | S7 | inline | feat/m3-impact-trace | `GET /api/impact` and `GET /api/trace` |
| T5 | S8 | inline (subagents unavailable) | feat/m3-impact-trace | impact wave and flight trace views with discontinuous inferred hops |
| T6 | S2 | inline (subagents unavailable) | feat/m3-impact-trace | Playwright acceptance on fixture-shop |
| T7 | S8 | inline | feat/m3-impact-trace | Feature Map rows and selectors for both views |

## Log

### L1

Albert's authorization, verbatim:

> pr 13 merge, continúa

### L2

`dev` at `bbafbef` carries all of M2: API, `sonda open`, radar, evidence panel, table view, themes,
i18n, six Playwright tests in CI and the UI inside the wheel, with 293 Python and 70 UI tests green.

### L3

Continuity with the earlier documents, Albert's original request, verbatim:

> Vamos a empezar. Lee los md que tienes dentro. Antes de nada vas a subir main al repo remoto y como default branch, de ahi sacas dev e igual,
>  para el remoto y ya podemos empezar a trabajar

### L4

The delegated writer could not start twice (`spawn pi ENOENT`), so T1 and T2 were implemented
inline. What the two modules decide, and why:

- `impact_of` groups the blast radius by distance from the target (direct dependents, indirect with
  their distance), lists the covering tests per node from the `covers` edges, and marks a node with
  no covering test as uncovered, because that absence is the actionable part. Co-change partners keep
  their count. An unknown target returns a report with a reason instead of raising.
- `trace_path` resolves the entry through the `entry_point` claims and then as a node id, walks the
  import and route edges, and marks a hop `inferred` when the source wires the destination through
  `Depends(...)`. That is the deterministic answer to `BRIEF.md` 5: the import proves the module edge,
  but the fact that the route executes that service is dependency injection, so it is drawn
  discontinuous and never reaches `confirmed` (I-1). A dead end returns the hops reached plus a
  reason, never an invented hop.
- Persistence rule, documented in the module: a path with a storage segment (`repositories`,
  `storage`, `persistence`, `db`, `models`, ...) or a file whose text talks to a database
  (`sqlite3`, `sqlalchemy`, `sqlmodel`, `session(`, `create_engine`).

The same session found a regression from T8 worth its own commit: the hatch build hook ran `pnpm`
during **editable** installs, because hatchling reports an editable build with `target_name` equal to
`wheel`. Every `uv run` in the repository failed until the hook also skipped `build_data["editable"]`;
it now does, and the packaging tests pin it.

### L5

T5, T6 and T7 were implemented inline for the same reason as T1 and T2: the writer could not start.

- `ui/src/features/impact/` and `ui/src/features/trace/` are two isolated features that reach the API
  through typed parsers in `ui/src/api/impact.ts` and `ui/src/api/trace.ts`, following the pattern the
  radar and the evidence panel already use. The shell composes them behind an Evidence / Impact /
  Flight trace toggle, and the `I` and `T` keys open the two views for the selected node.
- An inferred hop is rendered with a dashed border, `data-confidence="inferred"` and the i18n label,
  so the discontinuity the brief asks for is a property of the DOM, not a style someone has to trust.
- Three platform lessons came out of writing these tests and are worth remembering: a `.test.ts` file
  cannot hold JSX with this vitest configuration, so component tests use `createElement`; the
  repository does not install `jest-dom`, so assertions read `textContent` and `getAttribute`
  directly; and the `react-hooks/set-state-in-effect` rule rejects setting state synchronously inside
  an effect, which is why both panels derive "loading" from the request key instead of setting it.

Acceptance evidence: nine Playwright tests pass, three of them new, covering the impact wave listing a
dependent and its covering test, the trace reaching persistence with a dashed injection hop, and both
keyboard shortcuts.
