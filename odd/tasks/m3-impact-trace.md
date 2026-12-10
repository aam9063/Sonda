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
| T1 | S4 | worker (impact) | pending | `impact`: inverse dependents, co-change and covering tests as one report |
| T2 | S5 S9 | worker (trace) | pending | `trace`: path from an entry point to persistence, dynamic hops `inferred` |
| T3 | S6 | inline | pending | `sonda impact` and `sonda trace` with Rich and `--json` |
| T4 | S7 | inline | pending | `GET /api/impact` and `GET /api/trace` |
| T5 | S8 | worker (ui) | pending | impact wave and flight trace views with discontinuous inferred hops |
| T6 | S2 | worker (e2e) | pending | Playwright acceptance on fixture-shop |
| T7 | S8 | inline | pending | Feature Map rows and selectors for both views |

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
