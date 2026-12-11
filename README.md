# Sonda

<p align="center">
  <img src="docs/demo.gif" alt="Sonda: del repositorio desconocido al primer cambio seguro" width="840" />
  <br>
  <!-- GIF DE LA DEMO: sustituye docs/demo.gif por el gif de 90 segundos. -->
</p>

Sonda takes an engineer from an unfamiliar repository to a first safe change, and shows that
journey live on a visual radar where every claim carries its evidence and expires when the code
changes.

Local-first, deterministic, and honest: an LLM can explain and propose, but never confirms
anything. Every `confirmed` claim is emitted by a deterministic rule or by a command that was
actually run and recorded.

## What it does

1. **Land** — `sonda scan` reads the repository with tree-sitter and builds a map of entry points,
   persistence, and test locations, each claim tagged `confirmed`/`inferred` and anchored to
   `file:lines` with a content hash.
2. **Understand** — `sonda open` serves the radar: concentric rings (entry points, application,
   domain, persistence), evidence panel, impact wave, and flight trace. Stale claims blink.
3. **Protect** — a mission generates a characterisation test, runs it on the untouched code in an
   isolated git worktree, and only then proposes a change. No green net, no proposal.
4. **Change safely** — the behaviour diff shows, per test, what changed as asked, what stayed, and
   what changed unasked, built from evidence produced outside the tested process.

## Quick start

The distribution is published as **`sonda-cli`**; the commands it installs are `sonda` and
`sonda-mcp`. (The bare name `sonda` on PyPI belongs to an unrelated, abandoned package, so
installing that name would get you the wrong tool.)

```bash
# install (Python 3.14 + uv)
uv tool install sonda-cli      # or: uvx --from sonda-cli sonda open <repo>

# from a checkout, without PyPI
uv tool install git+https://github.com/aam9063/Sonda

# scan a repository
sonda scan ~/code/some-repo

# open the radar
sonda open ~/code/some-repo    # serves the UI at http://127.0.0.1:7777
```

More surfaces:

```bash
sonda impact <path>            # blast radius of a node
sonda trace <route|command>    # entry point to persistence
sonda report [--html]          # landing report (Markdown + self-contained HTML)
sonda mission "<intent>"       # a safe change with human gates
sonda verify --ci              # freshness gate for CI
sonda-mcp                      # MCP server over stdio (the sonda-mcp console script)
```

The MCP server is a console script of its own, `sonda-mcp`, not a `sonda` subcommand: the command
and agent surfaces are independent of each other, and an import-linter contract keeps `sonda.cli`
from importing `sonda.mcp`.

The MCP server exposes `sonda_scan`, `sonda_ask` (evidence, never prose), `sonda_impact`,
`sonda_trace`, `sonda_verify`, `sonda_mission_start` and `sonda_mission_status` — and no approval
tool, because mission gates are crossed only by a person.

## The idea, in four promises

- **Evidence that expires.** Every claim is anchored to files, lines, a content hash and a commit.
  When the code changes, the claim goes `stale` and the radar makes it blink. Nobody silently
  re-confirms anything.
- **A model never confirms.** `confirmed` is emitted only by a deterministic rule or a recorded
  command. The model explains and proposes; at most it produces `inferred`.
- **A safety net before the change.** Before touching anything, Sonda writes a characterisation
  test and demands it pass green on the untouched code.
- **A visual behaviour diff.** After the proposal, the same inputs run before and after, and the
  table shows green (unchanged), amber (changed as asked) and red (changed unasked).

## Architecture

```mermaid
flowchart TB
    subgraph interfaces["Interfaces · independent of each other"]
        direction LR
        cli["cli<br/>Typer + Rich"]
        api["api<br/>FastAPI + SSE"]
        mcp["mcp<br/>stdio, 7 tools, no approval"]
        %% invisible links keep the three interfaces on one row, since each
        %% one also has edges that leave the box
        cli ~~~ api ~~~ mcp
    end

    subgraph orchestration["Orchestration"]
        direction LR
        missions["missions<br/>state machine with human gates"]
        report["report<br/>landing report"]
    end

    subgraph services["Services"]
        direction LR
        impact["impact"]
        trace["trace"]
        verify["verify"]
        llm["llm<br/>redacted, always inferred"]
        sandbox["sandbox<br/>worktree + allowlist"]
    end

    subgraph core["Core"]
        direction LR
        scan["scan<br/>tree-sitter + rules"]
        history["history"]
        graphmod["graph"]
        ledger["ledger<br/>SQLite · I-1 to I-3, I-8"]
        models["models<br/>shared contract"]
        gitio["gitio"]
    end

    target[("<b>&lt;repo&gt;/.sonda/</b><br/>ledger.sqlite3 · map.json<br/>missions/ · report/")]

    interfaces --> orchestration
    interfaces --> services
    orchestration --> services
    services --> core

    missions --> sandbox
    missions --> llm
    report --> ledger
    gitio -. reads, and creates worktrees .-> target
    ledger -. writes .-> target


    classDef iface fill:#00a896,stroke:#007a6e,color:#ffffff
    classDef orch fill:#22333b,stroke:#0a0908,color:#ffffff
    classDef svc fill:#e6f7f4,stroke:#00a896,color:#0a0908
    classDef base fill:#ffffff,stroke:#94a3b8,color:#0a0908
    classDef store fill:#fff7ed,stroke:#b7791f,color:#0a0908
    class cli,api,mcp iface
    class missions,report orch
    class impact,trace,verify,llm,sandbox svc
    class scan,history,graphmod,ledger,models,gitio base
    class target store
```

Layering is enforced, not aspirational: `import-linter` keeps the layers in order and the
interfaces independent of each other, `scripts/check_arch.py` keeps `sqlite3` inside `ledger`,
`subprocess` inside `gitio` and `sandbox`, and the HTTP client inside `llm`.

- **Python 3.14** engine, one package per responsibility (`src/sonda/<module>/`).
- **SQLite** ledger (`<repo>/.sonda/ledger.sqlite3`) with the invariants I-1 to I-9 enforced by
  tests.
- **React 19 + TypeScript + Vite + Tailwind 4** UI, bundled inside the wheel.
- **Missions run in a git worktree** on a `sonda/<slug>` branch, with an allowlist, timeouts, and
  no push/merge — ever.

The invariants are contract, not suggestion. Among them: a `confirmed` claim cannot have an `llm:`
basis (I-1), a mission only writes inside its worktree (I-4), only allowlisted commands run (I-5),
the net must be green before the proposal (I-6), and secrets are redacted before anything leaves to
a model (I-7).

## Bench

`sonda bench --fetch` clones the pinned public repositories and measures entry-point precision and
recall plus scan time, against the hand-written ground truth in `bench/<name>/truth.yaml`:

| Repository | Precision | Recall | Scan time |
|---|---|---|---|
| full-stack-fastapi-template | 1.00 | 1.00 | 1.6s |
| angular-realworld-example-app | 1.00 | 0.66 | 0.7s |

The angular recall is honest: the scanner finds the components and services but not the 13 lazy
`loadComponent`/`loadChildren` routes, which the truth lists so the number stays below 1.00. The
stale-detection metric (mutate a file, exactly the anchored claims go stale) is asserted by
`tests/verify` and `tests/invariants` I-3; the mission green-net rate is the M4 acceptance in
`ui/e2e`.

## Development

Requirements: Python 3.14 with `uv`, Node 24 with `pnpm`, and `git`.

```bash
uv sync                              # Python environment and dev tools
pnpm -C ui install                   # UI dependencies
scripts/check.sh                     # every static check and test suite
```

The fixture repository used by tests and demos is generated, never committed:

```bash
uv run python scripts/make_fixture.py            # writes testdata/fixture-shop/repo
uv run python scripts/make_fixture.py --check    # regenerates twice and compares commit ids
```

### Distribution

`uv build` produces a wheel with the compiled UI inside. The build hook in `hatch_build.py` runs
`pnpm -C ui build` when `ui/dist` is missing or older than `ui/src`, then places `ui/dist` at
`sonda/api/static/` inside the wheel. Only building the UI needs Node and pnpm.

## Layout

```text
src/sonda/          engine, one package per module
tests/              mirrors src/; tests/invariants/ holds I-1 to I-9
ui/                 React app, bundled into the wheel
testdata/           fixture generator; repo/ is generated and ignored
bench/              pinned public repos with their hand-written ground truth
design/             design canvas artboards
scripts/            check.sh, check_arch.py, check_text.py, make_fixture.py
```

## License

MIT. See `LICENSE`.
