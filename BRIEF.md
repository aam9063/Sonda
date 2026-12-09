# BRIEF: Sonda (nombre de trabajo)

> Documento de arranque para los agentes. Describe **qué construir, por qué y en qué orden**, con la metodología (ODD, RDD y flujo Git) integrada en cada parte. Las reglas operativas permanentes viven en `AGENTS.md`.
> Idioma: este brief está en español. Código, identificadores, commits, PRs e issues van en inglés. La interfaz de usuario sale en español e inglés (i18n desde el primer día).

---

## 1. En una frase

**Sonda lleva a un ingeniero desde un repositorio que no conoce hasta su primer cambio seguro, y lo enseña en directo sobre un radar visual donde cada afirmación tiene su prueba y caduca si el código cambia.**

Inspiración: [rpraharaj/forward-deployed-engineer](https://github.com/rpraharaj/forward-deployed-engineer) (50 skills en Markdown para ingenieros que aterrizan en sistemas desconocidos). Sonda **no es un fork ni una contribución**: toma tres ideas (artefactos que sobreviven a la conversación, evidencia etiquetada, el orden "entender, proteger, cambiar") y las convierte en un motor ejecutable con interfaz visual. No se copia texto de ese repo; si algún día se copia, se conserva su aviso MIT.

## 2. Por qué es distinto (posicionamiento honesto)

El "mapa interactivo de un repo" ya existe y no es la novedad:

| Herramienta | Qué hace | Qué no hace |
|---|---|---|
| Understand Anything (plugin de Claude Code) | Grafo de conocimiento + dashboard + chat | No verifica que lo dicho siga siendo cierto; no ejecuta cambios |
| RepoLocus | Mapa determinista con citas `fichero:línea`, solo lectura | Por diseño no ejecuta comandos, no edita, no abre PRs |
| DeepWiki | Wiki generada de repos públicos | Ni local, ni acción, ni evidencia que caduca |
| forward-deployed-engineer | Procedimientos en Markdown para el agente | Nada lo hace cumplir; la evidencia es texto libre |

**Lo nuevo de Sonda son cuatro cosas juntas:**

1. **Evidencia que caduca.** Cada afirmación se ancla a fichero, rango de líneas, hash del contenido y commit. Si el código cambia, la afirmación pasa a `stale` y el radar la hace parpadear. Nadie la "re-confirma" en silencio.
2. **Un LLM nunca puede confirmar nada.** `confirmed` solo lo emite una regla determinista o un comando ejecutado y registrado. El modelo explica y propone; como mucho produce `inferred`.
3. **Red de seguridad antes del cambio.** Antes de tocar nada, Sonda genera tests de caracterización de la zona afectada y exige que pasen en verde sobre el código intacto. Sin red verde no hay propuesta.
4. **Diff de comportamiento visual.** Tras la propuesta, se ejecutan las mismas entradas antes y después y se muestra qué cambió como se pidió, qué se mantuvo y qué cambió sin que nadie lo pidiera.

Todo ocurre en directo: escribes una intención en la barra de comandos y ves en el radar cómo la sonda localiza, mide el impacto, tiende la red y propone el cambio.

## 3. Qué es y qué no es (alcance v0.1)

**Dentro:**

- Escaneo determinista de repos **Python y TypeScript** (incluido Angular: rutas, componentes, servicios inyectables).
- Historial git: churn, co-cambio (ficheros que cambian juntos) y quién mantiene ahora cada zona.
- Libro de evidencia local (SQLite) con verificación de frescura.
- UI local con radar, onda de impacto, trazado de vuelo, panel de evidencia, tablero de misión y diff de comportamiento.
- Misiones con compuertas humanas, ejecutadas siempre en un git worktree aislado.
- CLI con salida bonita (Rich) y `--json` para agentes, y servidor MCP.
- Informe de aterrizaje exportable (Markdown + HTML autocontenido).
- Banco de pruebas público con verdad de referencia.

**Fuera de v0.1:** C#/.NET, Go y Java (llegan después, ver hito M7); integración con gestores de tareas; despliegue en la nube; multiusuario; push o merge automáticos (nunca).

## 4. Experiencia de usuario (el guion de la demo de 90 segundos)

```text
$ uvx sonda open ~/code/full-stack-fastapi-template
  Sonda 0.1 · scanning 412 files · python, typescript · 9.8 s
  Radar ready at http://127.0.0.1:7777
```

1. **Aterrizaje (0 a 15 s).** El radar arranca con un barrido. Aparecen los blips por anillos. Arriba, el contador: `142 confirmed · 37 inferred · 4 unverified`.
2. **Primer día (15 a 30 s).** Botón "Tour": cinco paradas solo con evidencia `confirmed` (puertas de entrada, dónde vive el estado, cómo se ejecutan los tests, la zona más caliente, quién la mantiene).
3. **Intención (30 a 45 s).** `Cmd+K` → "Añadir campo `phone` a los usuarios". La sonda localiza: los nodos implicados se encienden y la onda de impacto se expande con su contador de dependientes.
4. **Red (45 a 65 s).** El tablero de misión muestra los tests de caracterización generándose y ejecutándose en el worktree. Red verde.
5. **Propuesta (65 a 80 s).** Diff del código y, al lado, el diff de comportamiento: verde lo que se mantiene, ámbar lo que cambió como se pidió, rojo lo no pedido.
6. **Recibo (80 a 90 s).** "Aprobar" deja una rama `sonda/add-user-phone` en el worktree y un recibo con cada afirmación y su prueba. El push lo haces tú.

## 5. Lenguaje visual

Estética de **centro de control de una sonda espacial**: fondo oscuro profundo, un acento (propuesta: cian `#22d3ee`), ámbar para avisos y rojo para lo no pedido. Modo claro disponible. Tipografía monoespaciada para datos y una sans geométrica para texto. Movimiento con propósito: cada animación significa algo, nunca es decoración. Respetar `prefers-reduced-motion`.

| Vista | Qué se ve | Qué significa |
|---|---|---|
| **Radar** | Anillos concéntricos: 1 Puertas (rutas, CLI, jobs), 2 Aplicación, 3 Dominio, 4 Persistencia y externos. Los tests orbitan fuera como satélites | Tamaño = complejidad; brillo = churn de 90 días; color = riesgo; halo discontinuo = tiene afirmaciones `stale` |
| **Onda de impacto** | Clic en un nodo, "¿qué rompo si toco esto?": onda expansiva por dependientes directos, indirectos y de co-cambio | Contador por anillo y tests que cubren cada nodo tocado |
| **Trazado de vuelo** | Eliges una puerta y un paquete luminoso recorre los saltos hasta persistencia | Cada salto es una afirmación con su cita; los saltos dinámicos (inyección, decoradores) se pintan discontinuos y `inferred` |
| **Panel de evidencia** | Lista de afirmaciones del nodo con etiqueta, ancla y botón "Re-verificar" | La etiqueta y la frescura se ven siempre, nunca se esconden |
| **Tablero de misión** | Columna de pasos en vivo (SSE) sincronizada con el radar | Cada paso es una compuerta con "Aprobar", "Abrir en editor" o "Descartar" |
| **Diff de comportamiento** | Tabla de casos con antes y después | Verde igual, ámbar cambio pedido, rojo cambio no pedido |
| **Línea temporal** *(post v0.1)* | Deslizador por el historial git que hace crecer el radar | Cómo evolucionó el sistema |

**Accesibilidad:** el color nunca va solo; cada estado lleva icono y texto. Todo el radar tiene una vista de tabla equivalente navegable con teclado.

## 6. Arquitectura

```text
┌──────────────────────────── sonda (paquete Python) ────────────────────────────┐
│ cli (Typer + Rich)      mcp (servidor stdio)      api (FastAPI + SSE)            │
│        │                       │                         │      └── sirve ui/   │
│        └────────────── core ───┴─────────────────────────┘          (build)     │
│  scan ──> graph ──> ledger <── verify                                           │
│   │         │         ▲                                                         │
│ history   impact     llm (solo explica; nunca confirma)                          │
│                       │                                                         │
│ missions (máquina de estados) ──> sandbox (git worktree + allowlist)            │
└─────────────────────────────────────────────────────────────────────────────────┘
        Repo objetivo: <repo>/.sonda/  (ledger.sqlite, map.json, missions/, report/)
```

### 6.1 Stack

| Capa | Elección | Motivo |
|---|---|---|
| Lenguaje núcleo | **Python 3.14**, gestionado con `uv` | Decisión de Albert. Si alguna dependencia no tiene wheels para 3.14 en M0, se baja a 3.13 y se registra |
| Parsing | `tree-sitter` + gramáticas de Python y TypeScript | Multilenguaje, incremental, sin ejecutar el código |
| Grafo | `networkx` | Dependientes, caminos, centralidad |
| Git | `git` por subprocess con salida parseada | Sin dependencias nativas; mismo comportamiento que el usuario ve |
| Modelos | `pydantic` v2 | Esquemas compartidos por CLI, API y MCP |
| Persistencia | SQLite (stdlib) | Local, un fichero, cero servicios |
| API | `FastAPI` + Server-Sent Events | Misiones en vivo hacia la UI |
| CLI | `typer` + `rich` | Salida bonita por defecto y `--json` para agentes |
| MCP | SDK oficial de MCP para Python | Los agentes (Claude Code, gentle-shell, pi) usan el mismo motor |
| LLM | Cliente compatible con OpenAI configurable por variables de entorno | Proveedor intercambiable; por defecto la API de NaN Builders si es compatible (ver P-03) |
| UI | **React 19 + TypeScript + Vite + Tailwind CSS 4 + pnpm** | Radar con **D3** (layout radial) en SVG/Canvas, animación con **Motion**, paleta de comandos con **cmdk** |
| Calidad | `ruff`, `pyright` (estricto), `import-linter`, `pytest`, `hypothesis`; en la UI `eslint`, `vitest`, Playwright | Tests deterministas para todo el núcleo |
| Distribución | Wheel con la UI compilada dentro: `uvx sonda open` | Un comando, sin Node en la máquina del usuario |

### 6.2 Modelo de datos (núcleo)

```python
class Anchor(BaseModel):
    path: str                # relative to repo root
    start_line: int
    end_line: int
    content_sha256: str      # hash of the exact lines at capture time
    commit: str              # HEAD when captured

class Claim(BaseModel):
    id: str
    kind: Literal["entry_point", "edge", "persistence", "test_location", "owner", "risk", "behavior", "note"]
    statement: str
    tag: Literal["confirmed", "inferred", "unverified"]
    basis: str               # "rule:<rule_id>" | "command:<run_id>" | "llm:<call_id>"
    anchors: list[Anchor]
    freshness: Literal["fresh", "stale", "missing"]
    created_at: datetime
    verified_at: datetime | None

class Run(BaseModel):        # recorded command evidence
    id: str
    argv: list[str]
    cwd: str
    exit_code: int
    stdout_sha256: str
    stdout_excerpt: str      # secrets redacted
    duration_ms: int
    started_at: datetime

class Node(BaseModel):
    id: str; path: str; lang: str
    ring: Literal[1, 2, 3, 4]; ring_claim_id: str
    churn_90d: int; owners: list[str]; risk_score: float

class Edge(BaseModel):
    src: str; dst: str
    kind: Literal["import", "call", "route", "cochange", "covers"]
    weight: float; claim_id: str

class Mission(BaseModel):
    id: str; intent: str
    state: Literal["locating", "impact", "net", "proposal", "behavior_diff", "receipt", "stopped", "discarded"]
    branch: str | None; worktree: str | None
    steps: list[MissionStep]
```

### 6.3 Invariantes (cada una con su test; son contrato, no sugerencia)

| ID | Invariante |
|---|---|
| I-1 | `tag == "confirmed"` exige `basis` de tipo `rule:` o `command:`. Un `llm:` nunca produce `confirmed`; el ledger lo rechaza al escribir |
| I-2 | Toda afirmación tiene al menos un `Anchor` o un `Run` asociado |
| I-3 | `verify` recalcula el hash en el HEAD actual: distinto pasa a `stale`, fichero ausente pasa a `missing`. Nunca vuelve a `fresh` sin re-ejecutar la regla o el comando que la originó |
| I-4 | Las misiones solo escriben dentro de su worktree. Jamás tocan el árbol de trabajo principal, jamás hacen push ni merge |
| I-5 | Solo se ejecutan comandos de la allowlist derivada del stack detectado (por ejemplo `pytest`, `pnpm test`), con timeout, y siempre quedan registrados como `Run` |
| I-6 | La red (tests de caracterización) debe pasar en verde sobre el código intacto antes del paso de propuesta. Si no, la misión se detiene en `stopped` con motivo `red_net` |
| I-7 | Nada que coincida con patrones de secretos (`.env*`, claves, tokens) sale de la máquina hacia el LLM; los fragmentos se redactan antes de enviarse y en `stdout_excerpt` |
| I-8 | Una búsqueda vacía nunca se registra como prueba de ausencia: se registra como límite de cobertura |
| I-9 | Las compuertas de misión solo las aprueba una persona (UI o `sonda mission approve`). El servidor MCP no expone aprobación |

## 7. Motor por módulos

| Módulo | Responsabilidad | Salida |
|---|---|---|
| `scan` | `git ls-files`, detección de stack por manifiestos (`pyproject.toml`, `package.json`, `angular.json`), parsing con tree-sitter, separación de código generado vs escrito | Símbolos, imports, puertas de entrada |
| `scan.rules` | Reglas deterministas por stack: rutas FastAPI/Flask/Django, comandos CLI (`typer`, `click`, `argparse`), rutas y servicios Angular, routers Express, ubicación de tests | Afirmaciones `confirmed` con `rule:<id>` |
| `history` | `git log --numstat` para churn y co-cambio; autoría reciente vs histórica | Aristas `cochange`, `owners` |
| `graph` | Construye el grafo, asigna anillo (heurística por regla, etiquetada), calcula riesgo (churn × centralidad × falta de tests) | `map.json` |
| `ledger` | SQLite con las invariantes I-1 a I-3 y I-8; exporta `ledger.jsonl` legible | Libro de evidencia |
| `verify` | Re-hash de anclas en HEAD; `--ci` sale con código 1 si hay `stale` en ficheros cambiados | Frescura |
| `impact` | Dependientes inversos + co-cambio + tests que cubren | Onda de impacto |
| `trace` | Camino desde una puerta hasta persistencia; saltos dinámicos marcados `inferred` | Trazado de vuelo |
| `llm` | Resúmenes, tour, generación de tests de caracterización, propuesta de cambio; salida validada con esquema | Siempre `inferred` o artefactos que luego se prueban ejecutándolos |
| `missions` | Máquina de estados `locating → impact → net → proposal → behavior_diff → receipt` | Recibo en `.sonda/missions/<id>/receipt.md` |
| `sandbox` | `git worktree add` sobre una rama `sonda/<slug>`, allowlist, timeouts, limpieza | Aislamiento |
| `report` | Informe de aterrizaje desde afirmaciones `fresh` | `report.md` + `report.html` |

## 8. Superficies

### 8.1 CLI

```text
sonda scan [PATH]                     # deterministic map + ledger
sonda open [PATH]                     # scan if needed, serve UI on 127.0.0.1:7777
sonda verify [--ci]                   # freshness check
sonda impact <path|symbol>            # blast radius
sonda trace <route|command>           # entry point to persistence
sonda mission "<intent>" [--until net|proposal]
sonda mission approve|discard <id>
sonda report [--html]
sonda mcp                             # MCP server over stdio
```

Todas las órdenes aceptan `--json` y `--no-llm`. Con `--no-llm` el mapa, la verificación, el impacto y el trazado funcionan completos; solo se pierden explicaciones, tour y misiones.

### 8.2 MCP (para agentes)

`sonda_scan`, `sonda_ask` (devuelve evidencia, no prosa), `sonda_impact`, `sonda_trace`, `sonda_verify`, `sonda_mission_start`, `sonda_mission_status`. Sin herramienta de aprobación (I-9).

### 8.3 API local

FastAPI solo en `127.0.0.1`. `GET /api/map`, `GET /api/claims?node=`, `POST /api/verify`, `GET /api/impact`, `GET /api/trace`, `GET /api/tour`, `POST /api/missions`, `GET /api/missions/{id}/events` (SSE), `POST /api/missions/{id}/approve`.

## 9. Banco de pruebas público (lo que el original no demuestra)

`bench/` contiene repos de referencia fijados a un commit y un fichero `truth.yaml` escrito a mano con las puertas de entrada, la persistencia y la ubicación de tests.

| Repo candidato | Por qué | Estado |
|---|---|---|
| `fastapi/full-stack-fastapi-template` | Python + TypeScript en un mismo repo | Licencia y commit a fijar en M0 |
| `gothinkster/angular-realworld-example-app` | Angular puro | Licencia y commit a fijar en M0 |
| `testdata/fixture-shop` (propio) | Repo sintético pequeño con casos trampa: código generado, rutas por decorador propio, inyección | Se crea en M0 |

**Métricas publicadas en el README:** precisión y exhaustividad de puertas de entrada; proporción de afirmaciones `confirmed` correctas; detección de `stale` (se muta un fichero y se comprueba que caduca lo que debe y nada más); tasa de misiones con red verde; tiempo de escaneo. Objetivo orientativo, a medir y no a prometer: escaneo de un repo de unos 5.000 ficheros en menos de 60 s sin LLM.

## 10. Hitos

Cada hito indica cómo se trabaja con la metodología. Recordatorio común:

- **ODD** decide el tamaño por comprensión, riesgo y si se puede retomar desde el diff, no por número de ficheros. El trabajo sustancial abre un único documento de feature en `odd/tasks/<feature>.md` con `## Specs` (S#), `## Tasks` y `## Log`, y su espejo en Engram. Test-first por defecto: RED observado, GREEN, REFACTOR.
- **RDD** está activo por defecto. Cada commit de unidad de trabajo se evalúa con `gentle-ai review assess`; una unidad que toca algo de alto riesgo va en su propio commit. Ningún agente desactiva RDD.
- **Git:** `main ← dev ← feat/*` y `fix/*`. Los agentes crean la rama desde `dev`, hacen commits de unidad de trabajo con Conventional Commits, push y abren PR contra `dev`. **Ningún agente hace merge.** Albert mergea a mano cada PR y es el único que pasa `dev` a `main`.
- **Delegación** solo por los motivos de gentle-ai (exploración, escritores en paralelo con superficies disjuntas, relevo de contexto, verificador independiente). Si no hay motivo, se trabaja inline.

### M0. Arranque

- **Entregables:** repo con `uv`, `pyproject.toml`, `ruff`, `pyright`, `import-linter`, `pytest`; carpeta `ui/` con Vite + React 19 + Tailwind 4 + pnpm; `scripts/check.sh`, `check_arch.py`, `check_text.py` y `make_fixture.py` (ver AGENTS.md 5.1 y 2); CI en GitHub Actions que ejecuta `scripts/check.sh`; `testdata/fixture-shop` con historial git determinista; `bench/repos.yaml` con los dos repos candidatos fijados a commit y su licencia anotada; comprobación de wheels de tree-sitter para Python 3.14.
- **Aceptación:** `scripts/check.sh` en verde en CI; `make_fixture.py` genera dos veces el mismo historial (mismos hashes de commit); `bench/repos.yaml` con licencias verificadas o el repo descartado.
- **ODD:** pequeño, inline. **RDD:** pasivo. **Rama:** `feat/m0-bootstrap`.

### M1. Escaneo determinista y libro de evidencia

- **Entregables:** `scan`, `scan.rules` (Python y TypeScript/Angular), `history`, `graph`, `ledger`, `verify`; `sonda scan` y `sonda verify` con salida Rich y `--json`.
- **Aceptación:** invariantes I-1, I-2, I-3 e I-8 con tests (incluido `hypothesis` para el re-hash); `fixture-shop` produce las puertas esperadas; mutar un fichero del fixture deja `stale` exactamente las afirmaciones ancladas a él.
- **ODD:** sustancial, documento de feature `odd/tasks/m1-scan-ledger.md`. Un RED por regla pedida.
- **RDD:** **alto** en el ledger y `verify` (son el contrato de confianza de todo el producto): commit propio para las invariantes.
- **Delegación:** escritores en paralelo justificados: `scan.rules` de Python y de TypeScript tienen superficies disjuntas, cada uno en su worktree.
- **Ramas:** `feat/m1-ledger`, `feat/m1-rules-python`, `feat/m1-rules-ts`.

### M2. Radar (solo lectura)

- **Entregables:** API (`/map`, `/claims`, `/verify`), `sonda open`, vista Radar, panel de evidencia, vista de tabla accesible, i18n ES/EN, modo claro y oscuro, UI empaquetada dentro del wheel.
- **Aceptación:** test e2e con Playwright sobre `fixture-shop`: el radar pinta los anillos, al clicar un nodo aparecen sus afirmaciones con etiqueta y ancla, "Re-verificar" cambia un halo tras mutar el fichero; `prefers-reduced-motion` desactiva el barrido.
- **ODD:** sustancial. **RDD:** medio. **Rama:** `feat/m2-radar`.

### M3. Impacto y trazado de vuelo

- **Entregables:** `impact`, `trace`, onda de impacto y trazado animado en la UI; `sonda impact` y `sonda trace`.
- **Aceptación:** en `fixture-shop`, el impacto de un modelo incluye sus dependientes conocidos y los tests que lo cubren; el trazado de una ruta llega a persistencia; los saltos por inyección salen discontinuos y `inferred`.
- **ODD:** sustancial. **RDD:** medio. **Rama:** `feat/m3-impact-trace`.

### M4. Misiones con red de seguridad

- **Entregables:** `missions`, `sandbox`, `llm` (generación de tests de caracterización y de propuesta), SSE, barra de comandos `Cmd+K`, tablero de misión, diff de comportamiento, recibo, `sonda mission`.
- **Aceptación:** I-4, I-5, I-6, I-7 e I-9 con tests; una misión sobre `fixture-shop` termina con rama en worktree, red verde y recibo; una misión con red roja se detiene en `stopped/red_net`; un fichero `.env` sembrado en el fixture nunca aparece en ninguna petición al LLM (test con cliente simulado).
- **ODD:** sustancial, documento propio. **RDD:** **alto**: `sandbox` (ejecuta comandos) y la redacción de secretos van cada uno en su commit y con verificador independiente.
- **Ramas:** `feat/m4-sandbox`, `feat/m4-missions`, `feat/m4-mission-ui`.

### M5. Agentes, explicaciones e informe

- **Entregables:** servidor MCP, tour "Primer día", explicaciones de nodo, `sonda report` en Markdown y HTML autocontenido.
- **Aceptación:** prueba de humo del MCP desde Claude Code y desde gentle-shell; el informe solo contiene afirmaciones `fresh` y marca las `inferred`.
- **ODD:** sustancial. **RDD:** medio. **Rama:** `feat/m5-mcp-report`.

### M6. Banco, demo y v0.1

- **Entregables:** `sonda bench` con las métricas de la sección 9, resultados en el README, GIF y vídeo de la demo de 90 s, acción de CI opcional `sonda verify --ci`, etiqueta `v0.1.0`.
- **Aceptación:** métricas reproducibles con un comando; README con capturas reales (nada maquetado).
- **ODD:** sustancial. **RDD:** medio. **Publicar en PyPI y etiquetar la release: solo Albert.**

### M7. Después de v0.1 (no empezar sin autorización)

C#/.NET (controladores, servicios, EF), línea temporal del radar, Go.

## 11. Riesgos

| Riesgo | Mitigación |
|---|---|
| El análisis estático falla con decoradores, inyección de dependencias y rutas dinámicas | Se marcan `inferred` y discontinuos; el banco incluye casos trampa; nunca se presentan como `confirmed` |
| Ejecutar código del repo objetivo es peligroso | Worktree, allowlist, timeouts, confirmación humana antes de ejecutar por primera vez en un repo; contenedor opcional después de v0.1 |
| Fuga de secretos o código propietario al LLM | I-7, `--no-llm`, fragmentos mínimos, proveedor configurable |
| Tests de caracterización que "pasan" sin comprobar nada | Exigir aserciones sobre salidas observables y mutación mínima: el test debe fallar si se altera el código cubierto |
| El radar se vuelve ilegible en repos grandes | Agrupación por directorio con zoom semántico; límite de nodos visibles; la vista de tabla siempre disponible |
| Python 3.14 sin wheels de alguna dependencia | Comprobación en M0; caída a 3.13 registrada como decisión |
| Alcance que crece hacia "50 skills" | El alcance de la sección 3 manda; lo nuevo entra como hito tras v0.1 con autorización |

## 12. Decisiones tomadas

| ID | Decisión |
|---|---|
| D-01 | Proyecto propio inspirado en forward-deployed-engineer, no fork ni contribución |
| D-02 | Núcleo en Python 3.14 con `uv` |
| D-03 | Local-first; el LLM es opcional y nunca confirma |
| D-04 | UI en React 19 + TypeScript + Vite + Tailwind 4 + pnpm, empaquetada dentro del wheel |
| D-05 | v0.1 cubre Python y TypeScript/Angular |
| D-06 | Sonda nunca hace push ni merge; en el repo de Sonda, los agentes abren PR a `dev` y solo Albert mergea |
| D-07 | Brief en español; código, commits y PRs en inglés; UI bilingüe |

## 13. Preguntas abiertas para Albert

| ID | Pregunta | Por defecto si no se responde |
|---|---|---|
| P-01 | ¿Nombre definitivo? Alternativas: Baliza, Cartógrafo, Desembarco, Recon | Sonda |
| P-02 | ¿Licencia? | MIT |
| P-03 | ¿La API de NaN Builders es compatible con el formato de OpenAI? No está verificado | Cliente compatible con OpenAI y proveedor configurable |
| P-04 | ¿Publicar en PyPI en v0.1? | Sí, lo hace Albert a mano |

## 14. Prompt de arranque para el agente

```text
Lee AGENTS.md y BRIEF.md completos antes de tocar nada.
Trabaja con ODD y RDD de gentle-ai tal como describe AGENTS.md.
Empieza por el hito M0 de BRIEF.md. Crea la rama feat/m0-bootstrap desde dev.
Cumple los criterios de aceptación de M0 con pruebas observadas, haz commits de
unidad de trabajo con Conventional Commits, haz push y abre la PR contra dev.
No hagas merge. No avances a M1 sin que yo lo autorice.
Si algo del brief es contradictorio o no se puede verificar, para y pregúntame.
```
