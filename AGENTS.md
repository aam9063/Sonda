# AGENTS.md

> Operating manual for AI agents working on **Sonda**, a local-first tool that takes an engineer from an unfamiliar repository to a first safe change, shown live on a visual radar where every claim carries its evidence and expires when the code changes.
> Methodology adapted from Lauren Tan's agent workflow (verification-first, feature maps, hard constraints over soft rules, self-correcting loops, evals for skills), run through **gentle-ai ODD (Organic Driven Development) and RDD (Receipt-Driven Development)** with gentle-shell.
> `BRIEF.md` says **what** to build and in which order. This file says **how** to work. If they contradict each other, stop and ask Albert.
> Language: code, identifiers, commits, PRs and issues in English. `BRIEF.md`, ODD feature documents and Albert's quoted requests may be in Spanish; quote them verbatim, never translate a spec.

---

## 0. Core principle: verify, don't guess

You are a capable engineer with **zero business context** who joined five seconds ago. Your output is only trusted when it is **verified by actually running the software**, the same way a real user would use it.

- **Never** state a root cause ("found the smoking gun") without evidence from code you actually read **and** behavior you actually observed.
- **Never** hand verification back to Albert. He is not your test runner. If you cannot verify something, say so explicitly and explain what is missing.
- Correct code is the minimum bar. Good code is enforced by the constraints in section 5.
- **Sonda sells evidence discipline, so the team building it lives by it.** In every report, label each statement `[confirmed]` (you read it or ran it and observed the result), `[inferred]` (strong signal, not directly checked) or `[unverified]` (believed, untested). An empty search is a coverage limit, not proof of absence. A model's opinion, including yours, is never `[confirmed]` on its own.

---

## 1. The agent loop (mandatory for every task)

Run this loop autonomously. Do not stop and ask Albert unless you are blocked by something only he can provide (an API key, a product decision, a license call, an irreversible action, a merge).

```
1. UNDERSTAND   → Restate the task. Map it to a feature using the Feature Map (section 3)
                  and to a milestone in BRIEF.md section 10. Questions, reviews and proposals
                  stay read-only until Albert authorizes a change (ODD: Authorize).
2. REPRODUCE    → For bugs: reproduce it against testdata/fixture-shop or a bench repo
                  BEFORE touching code. For features: write the acceptance check first
                  (ODD test-first: observed RED before any implementation).
3. INVESTIGATE  → Read the code that is actually involved (ODD: Explore). Delegate to a
                  sub-agent only with a named gentle-ai reason (section 1.2).
                  Form hypotheses, then confirm each one with evidence (logs, traces, tests).
4. IMPLEMENT    → Follow existing conventions. The shortest path must be the correct path
                  (section 5). Substantial work opens its ODD feature document first.
5. VERIFY       → Run the app with the verification skill (section 2). Observe the real behavior.
                  Run static checks: scripts/check.sh (typecheck, lint, tests, arch, text).
6. SELF-CORRECT → If anything fails, go back to step 3 with the new evidence. Repeat.
                  Do not exit the loop until verification and all checks are green.
7. DELIVER      → Work-unit commits, RDD assessment per commit, push, PR to dev (section 6).
                  Report what you verified and how. Never merge.
8. LEARN        → If you hit a failure mode that a rule could have prevented, propose a new
                  lint / CI check / skill (section 5.3).
```

### 1.1 ODD inside the loop

- **Classify by understanding, not size.** Small = understood, contained risk, resumable from the request plus `git diff`: work inline, no task document. Large = cannot be resumed from the diff (several sessions, external waits, a long spec). File count never decides it.
- **Substantial work:** before the first source write, create one feature document at `odd/tasks/<feature>.md` and mirror it in Engram under the project topic `odd/<feature>/tasks`. Tell Albert in one line which document you created and how many tasks it holds. Structure, in this order: short header, `## Specs` (numbered `S#`, Albert's exact strings and examples verbatim, acceptance criteria, checks), `## Tasks` (stable ID, linked `S#`, route, commit), `## Log` (`L1` is Albert's original request verbatim; later corrections and evidence are appended).
- **Milestone mapping:** each milestone in `BRIEF.md` that is marked "sustancial" gets its own feature document, named after the branch (for example `odd/tasks/m1-ledger.md`). Copy the milestone's acceptance criteria into `## Specs` verbatim.
- **Test-first** whenever a runnable deterministic test and a clear expected outcome exist: observed RED, then GREEN, then REFACTOR. One RED test per requested rule, asserting observable effects (output, exit code, persisted data) through the public interface. For every existing command the change touches, add one test proving its previous behavior still holds, and compare stdout, stderr and exit code against the previous code (`git stash` or a copy of HEAD). Any unrequested difference is a regression: fix it and pin it with a test. Record the runner in the feature document; never invent one.
- **Check off a task only with observed proof.** A checkbox is not approval and not a review receipt.
- **Requirement changes** rewrite only the affected `S#` and reopen only its task. New business scope needs Albert's authorization.
- **Resume:** read the Engram observation and the actual task file, reconcile with current code, then continue. If Engram is unavailable, keep local progress and report the pending mirror.

### 1.2 Delegate for a reason, not for size

Spawn a sub-agent only when one of these holds, and name it in the feature document:

| Reason | Applies in Sonda when |
|---|---|
| Exploration | Understanding needs more than one inline batch (about 3 calls and 10k tokens) or more than about five sequential lookups. The explorer returns a short map with `path:line` evidence |
| Parallel writers | Two or more independent units with disjoint edit surfaces, each several minutes of work. Planned cases: `scan/rules/python` vs `scan/rules/typescript` (M1); engine vs `ui/` (M2, M3). Each writer works in its own git worktree |
| Context backstop | A long session hands its next bounded unit to a fresh worker |
| Independent verifier | A unit names a high-risk item (section 1.3). Never the model that wrote the change |

Handoffs pass a reference to the feature document, the task ID and its `S#`, never a paraphrase. Without a reason, work inline.

### 1.3 RDD at every work-unit commit

- RDD is **on by default**. Never run `gentle-ai review mode disable`. Check the state with `gentle-ai review mode status` if in doubt; only Albert changes it.
- After each work-unit commit run:
  `gentle-ai review assess --cwd <repo> --agent <runtime> --base-ref <last reviewed boundary> --committed-only --json`
  Read `review_due` and `review_due_reason`. When `review_due` is `true`, execute the returned `next_transition.command` verbatim and follow its transitions. When `false`, record the reason (`passive`, `under_budget`, `already_reviewed`) and continue. The first boundary is the branch point.
- Record the assessed tier and outcome per commit in the feature document. A failed assessment never implies low risk.
- **High-risk items in Sonda** (each goes in its own commit so it is reviewed alone, and gets an independent verifier):
  - `sonda/ledger/` and `sonda/verify/` (the trust contract: invariants I-1, I-2, I-3, I-8)
  - `sonda/sandbox/` (executes commands of foreign repositories: I-4, I-5)
  - secret redaction and anything that builds an LLM request (I-7)
  - mission gates and approval paths (I-6, I-9)
  - schema changes to `ledger.sqlite` or `map.json`
- RDD results are informational. Commit, push and PR creation follow section 6; merge and release stay with Albert.

### Loop exit criteria (all must be true)

- [ ] The bug no longer reproduces / the feature behaves as specified **in the running app** (`sonda open` on `testdata/fixture-shop`) or in the CLI with real output.
- [ ] Evidence is attached: Playwright screenshot or trace, CLI output, test output, or metric before/after.
- [ ] `scripts/check.sh` passes locally (it runs every command listed in section 2 and 5.1).
- [ ] No new violations of the hard constraints (section 5.1) and every invariant test I-1 to I-9 that exists is green.
- [ ] No performance regression on the affected path (section 4).
- [ ] The ODD feature document (if any) has every touched task checked off with its proof and commit.

### Special case: "already fixed?"

When reproducing a bug report, first check it against the latest `dev`, then `main`. If it does not reproduce on `dev`, report: *"Reproduced on <version or commit>, already fixed on dev, needs Albert to promote dev to main."* Do not write code.

---

## 2. Verification skill

The agent must be able to operate Sonda exactly like a user (CLI, web UI, MCP) and inspect it like an engineer.

| Capability | How in this project |
|---|---|
| Launch a dev build | Engine + API: `uv run sonda open testdata/fixture-shop/repo --port 7777 --no-browser`. UI with hot reload: `pnpm -C ui dev` (Vite proxies `/api` to `127.0.0.1:7777`) |
| Programmatic UI control | Playwright (`pnpm -C ui e2e`), always through `data-testid` selectors from the Feature Map |
| Screenshots | Playwright `page.screenshot()` into `ui/e2e/artifacts/` (gitignored); attach to the PR |
| Console / logs | API: `uv run sonda open ... --log-level debug`. Browser console: Playwright `page.on("console")`, failing the test on any `error` |
| CPU / performance traces | Python: `uv run python -m cProfile -o .prof/scan.prof -m sonda scan <repo>` then `uv run python -m pstats .prof/scan.prof`. UI: Playwright Chromium tracing (`browser.startTracing`) on the radar page |
| Heap snapshots / memory | Python: `tracemalloc` in a dedicated benchmark test. UI: Chromium heap snapshot via CDP from Playwright |
| Network inspection | Playwright `page.on("request")`. For the LLM: tests use `SONDA_LLM_PROVIDER=fake`, which records every outgoing request for assertions |
| API / backend checks | `curl -s http://127.0.0.1:7777/api/map`, `/api/claims?node=<id>`, `/api/missions/<id>/events` (SSE, use `curl -N`) |
| CLI / MCP checks | `uv run sonda scan <repo> --json`, `uv run sonda verify --ci`; MCP via the official MCP inspector against `uv run sonda mcp` |
| Test data / seed | `uv run python scripts/make_fixture.py` rebuilds `testdata/fixture-shop/repo` as a git repo with deterministic history (fixed authors and dates). Bench repos: `uv run sonda bench --fetch` clones the pinned commits listed in `bench/repos.yaml` |
| Test credentials | None: Sonda has no accounts. Tests never use a real LLM key; a live LLM smoke test runs only when Albert exports `SONDA_LLM_API_KEY` himself |

Rules:
- Verification is done against the **real running app or CLI**, not by reading code and assuming.
- Never verify against a real private repository or Albert's work code. Only `testdata/` and the pinned public repos in `bench/`.
- When analyzing a trace, cite the concrete function or long task you found, not a vague impression.
- If the verification tooling itself is broken (fixture generator, Playwright, fake LLM), fixing it has priority over the original task, and you must say so.

---

## 3. Feature Map

The Feature Map lives at `docs/feature-map.md`. It teaches you **where every feature is and how to reach it**, so vague reports ("the radar stutters", a screenshot with "???") can be mapped to code and to a reproduction path. It is created in M2 from the seed entries below and grows with every milestone.

### Format for each entry

```markdown
## <Feature name>
- What it is (user point of view): <one line>
- Sub-features: <a>, <b>
- How to reach it: <UI steps or CLI command>
- Keyboard shortcuts: <keys>
- Selectors for programmatic control: <data-testid values>
- Code location: <directories>
- Backend/API involved: <endpoints, CLI commands, MCP tools>
- Known pitfalls: <notes>
```

### Seed entries (proposals until built; update them when the real names exist)

| Feature | Reach it | Shortcut | Selector root | Code | Backend |
|---|---|---|---|---|---|
| Radar | `sonda open <repo>` | none | `radar` | `ui/src/features/radar/` | `GET /api/map` |
| Evidence panel | Click a radar node | `Enter` on focused node | `evidence-panel` | `ui/src/features/evidence/` | `GET /api/claims`, `POST /api/verify` |
| Impact wave | Node menu, "What breaks if I touch this?" | `I` | `impact-wave` | `ui/src/features/impact/`, `sonda/impact/` | `GET /api/impact`, `sonda impact` |
| Flight trace | Select an entry point, "Trace" | `T` | `flight-trace` | `ui/src/features/trace/`, `sonda/trace/` | `GET /api/trace`, `sonda trace` |
| Command bar | Anywhere | `Cmd+K` / `Ctrl+K` | `command-bar` | `ui/src/features/command-bar/` | `POST /api/missions` |
| Mission board | Opens when a mission starts | `M` | `mission-board` | `ui/src/features/missions/`, `sonda/missions/` | `GET /api/missions/{id}/events` (SSE), `sonda mission` |
| Behavior diff | Mission step "behavior_diff" | none | `behavior-diff` | `ui/src/features/behavior-diff/` | mission events |
| First-day tour | Header button "Tour" | `Shift+T` | `tour` | `ui/src/features/tour/` | `GET /api/tour` |
| Table view | Header toggle "Table" | `V` | `table-view` | `ui/src/features/table-view/` | `GET /api/map` |
| Landing report | `sonda report --html` | none | n/a | `sonda/report/` | CLI only |
| MCP server | `sonda mcp` | none | n/a | `sonda/mcp/` | MCP tools listed in BRIEF.md 8.2 |

### Maintenance

- **Creating it:** explore the codebase and the running app, then build the map entry by entry.
- **Maintaining it:** any PR that adds, moves, renames or removes a feature, route, CLI command, MCP tool, shortcut or selector **must update the Feature Map in the same PR**.
- If you could not find a feature quickly using the map, that is a defect in the map: fix it.

---

## 4. Investigation discipline (anti-hallucination)

- Read the files that are actually affected before proposing a cause. Check your own tool calls: if you did not open the relevant code, you do not know the answer yet.
- Use an exploration sub-agent for wide searches (call sites, related features, history) only under the rule in section 1.2; the parent stays coordinator.
- Use `git log` / `git blame` on the affected files: the git history is a primary source of context.
- Separate clearly in your report: **observed facts**, **hypotheses**, **confirmed causes**, with the tags from section 0.
- Static analysis heuristics (ring assignment, dynamic dispatch, dependency injection, decorators) produce `inferred` claims. Never "fix" a test by upgrading such a claim to `confirmed`.
- Performance targets (measure, do not assume):
  - **Radar UI:** 60 fps, every frame within about 16 ms, with 500 visible nodes on the largest bench repo. Look for long tasks over 16 ms, layout thrashing, force simulations on the main thread during animation, and SVG node counts that should switch to Canvas.
  - **Engine:** `sonda scan` on the largest bench repo without LLM is recorded by `sonda bench`; a PR may not make it more than 10% slower without saying why. The BRIEF goal (about 5,000 files in under 60 s) is a target to measure, not a promise.
  - **SSE:** mission events reach the UI in under 500 ms after the engine emits them on the fixture.

---

## 5. Constraints: hard beats soft

Enforcement layers, from strongest to weakest:

1. **Codebase architecture and conventions** (strongest: agents copy existing patterns)
2. **Static analysis**: pyright strict, ruff, import-linter, `scripts/check_arch.py`, ESLint, `tsc`, CI checks
3. Rules files (this file)
4. Skills
5. Automated code review: RDD advisory review from gentle-ai

Layers 1 and 2 make CI **red**. Layers 3 to 5 are soft: agents can forget them. Never rely only on soft layers for anything important.

### 5.1 Hard constraints (enforced by CI in this project)

All of them run through `scripts/check.sh`, which CI runs on every PR to `dev`. Created in M0; each check lands with the milestone that first needs it.

| Constraint | Enforced by |
|---|---|
| Python modules are colocated per responsibility: `src/sonda/<module>/` (scan, history, graph, ledger, verify, impact, trace, llm, missions, sandbox, report, gitio, models, api, cli, mcp). UI features are colocated in `ui/src/features/<feature>/` | `uv run lint-imports` (import-linter contracts in `pyproject.toml`) and ESLint `import/no-restricted-paths` |
| Layering, top may import bottom, never the reverse: interfaces (`cli`, `api`, `mcp`) → orchestration (`missions`, `report`) → services (`impact`, `trace`, `verify`, `llm`, `sandbox`) → core (`scan`, `history`, `graph`, `ledger`, `gitio`, `models`). `cli`, `api` and `mcp` are independent of each other | `uv run lint-imports` (layers + independence contracts) |
| `sonda.llm` must not import `sonda.ledger`: model output reaches the ledger only through orchestration, which writes it with `basis="llm:<id>"` (I-1) | `uv run lint-imports` (forbidden contract) |
| Only `sonda/ledger/` imports `sqlite3`. Only `sonda/gitio/` and `sonda/sandbox/` import `subprocess`. Only `sonda/llm/` imports the LLM HTTP client | `uv run python scripts/check_arch.py` (AST scan) |
| No `shell=True`, `os.system`, `eval`, `exec`, `pickle`; no bare `except:` | `uv run ruff check .` (rules `S`, `E722`, `BLE`) and `check_arch.py` |
| A claim tagged `confirmed` with a `llm:` basis cannot be written; anchors are re-hashed on verify (I-1, I-2, I-3) | `uv run pytest tests/invariants/` |
| The API binds only to `127.0.0.1` | `uv run pytest tests/invariants/test_bind_localhost.py` |
| No code comments that narrate history, chat instructions or decisions ("Albert said never do this"). Code must be self-explanatory; context goes in the PR description or the ODD feature document. Allowed exceptions: docstrings on public functions, `TODO(<issue-number>)`, license headers, and a one-line reason next to a `noqa` or `eslint-disable` that names the rule | `scripts/check_arch.py` (comment heuristics) and review |
| Strict typing, no escape hatches: no `Any` in public signatures, no `# type: ignore` without a rule code, no `cast` to silence errors; in the UI no `any`, `@ts-ignore`, `@ts-expect-error` without a reason, no non-null `!` assertions | `uv run pyright` (strict), ruff `ANN401`, `PGH003`; `pnpm -C ui typecheck`, ESLint `@typescript-eslint/no-explicit-any`, `ban-ts-comment`, `no-non-null-assertion` |
| UI: no `dangerouslySetInnerHTML` (Sonda renders code from foreign repos); `fetch` only inside `ui/src/api/`; every interactive element has a `data-testid` | ESLint `react/no-danger`, `no-restricted-globals` / `no-restricted-syntax`, Playwright selector test |
| No `print` in library code; user output goes through Rich in `sonda/cli/` | ruff `T20` (per-file allowed in `cli/`) |
| No em dash or en dash in `BRIEF.md`, `docs/**/*.md`, `odd/**/*.md` and UI strings in `ui/src/i18n/*.json` | `uv run python scripts/check_text.py` |
| Every UI string exists in both `es.json` and `en.json` | `pnpm -C ui test` (i18n parity test) |

Exact commands, all wrapped by `scripts/check.sh`:

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run lint-imports
uv run python scripts/check_arch.py
uv run python scripts/check_text.py
uv run pytest
pnpm -C ui lint && pnpm -C ui typecheck && pnpm -C ui test
pnpm -C ui e2e            # needs the dev build from section 2 running
```

### 5.2 Conventions ("the shortest path is the best path")

- Agents naturally take shortcuts, so the framework is designed so that **the quickest way to solve a problem is the correct way**.
- To create something new, copy the canonical pattern. The first one built in each category becomes the reference; until it exists, follow BRIEF.md and create it carefully:

| New thing | Copy from | Plus |
|---|---|---|
| Stack rule (an entry point detector) | `src/sonda/scan/rules/python_fastapi.py` | Its test in `tests/scan/rules/`, a trap case in `fixture-shop`, a row in `bench/*/truth.yaml` if applicable |
| CLI command | `src/sonda/cli/commands/scan.py` | `--json` output with the shared pydantic model, Rich output, help text, Feature Map row |
| MCP tool | `src/sonda/mcp/tools/scan.py` | Same pydantic model as the CLI; no approval tools (I-9) |
| API endpoint | `src/sonda/api/routes/map.py` | Response model from `sonda.models` |
| UI feature | `ui/src/features/radar/` | `index.ts` public surface, `data-testid`s, i18n keys in both languages, Playwright spec in `ui/e2e/` |
| Mission step | `src/sonda/missions/steps/locate.py` | State transition test and SSE event schema |

- About 80% of work on a feature should stay inside its own directory. If you need to touch many unrelated places, stop and reconsider the design.
- Shared models live in `sonda.models` and are the only contract between engine, API, CLI, MCP and UI (the UI types are generated from them; never hand-write a duplicate type).

### 5.3 Turning feedback into rules

Every time Albert has to write a review comment saying "don't do this", that is a **smell**. Instead of only fixing the PR:

1. Fix the PR.
2. Propose how to make it impossible next time, in this order of preference:
   - eliminate the problem categorically (architecture/API change),
   - add a lint rule or CI check (`check_arch.py`, import-linter contract, ESLint rule),
   - add a compiler/type-level constraint,
   - only as a last resort, add a line to this file or a skill.
3. Do **not** turn one-off review feedback into a global rule unless Albert confirms it is durable.

---

## 6. Pull requests

- **Git flow:** `main ← dev ← feat/*` and `fix/*`. Always branch from the latest `dev`. Never commit directly to `dev` or `main`.
- Agents make work-unit commits, push their branch and open the PR **against `dev`** automatically. **No agent ever merges anything.** Albert merges every PR by hand and is the only one who promotes `dev` to `main`.
- Split work into **multiple atomic PRs**; each PR describes one small, coherent change that a reviewer can understand and revert in isolation. About 400 authored changed lines per slice is the ODD planning heuristic, not a hard cap; high-risk units (section 1.3) go in their own commit.
- Branch naming: `feat/<milestone>-<slug>` (for example `feat/m1-ledger`) and `fix/<slug>`. Commit message format: Conventional Commits (`feat(ledger): reject confirmed claims with llm basis`).
- PR description must contain:
  - **What & why** (link to the GitHub Issue, the BRIEF.md milestone and the ODD feature document)
  - **Specs covered** (`S#` list) and **how it was verified** (commands run, Playwright screenshots or traces, before/after metrics)
  - **RDD:** assessed tier and outcome per commit
  - **Feature Map updated?** yes / not needed
  - **New constraint proposed?** (if section 5.3 applied)
- Auto-merge policy: **disabled** everywhere. There is no area where agents merge.

---

## 7. Skills and how they are maintained

Project skills live in `.agents/skills/`. Each skill encodes a lesson learned from an **observed failure mode** of agents. Planned first skills, created only after the failure is observed:

- `drive-sonda-ui`: start the dev build, drive the radar with Playwright through Feature Map selectors, capture screenshot and console.
- `fixture-shop`: add a trap case to the fixture (generated code, custom route decorator, injection) and regenerate its deterministic history.
- `bench-truth`: add or correct a row in `bench/*/truth.yaml` with a source citation for the ground truth.

Do not confuse these with `sonda bench`, which evaluates the **product**. The playbook below evaluates **skills**.

### Eval playbook (run every time a skill is created or modified)

1. **Coordinator agent** writes a rubric of what the skill must achieve.
2. Coordinator spawns **N sub-agents**, each in its own directory with **neutral names** (sub-agents must not realize they are being evaluated, since that changes their behavior).
3. Each sub-agent performs a realistic task using the skill against `testdata/fixture-shop`.
4. Coordinator scores every run against the rubric (0 to 10).
5. A **judge agent on a different model** cross-checks the scores to remove self-bias.
6. Run across the models Albert actually uses in Claude Code, gentle-shell and Pi. Ask Albert for the current list before the first eval and record it in `evals/README.md`.
7. **Hill-climb**: loop (modify skill → re-run eval) until every rubric item reaches 10/10 or progress stalls; then report.

Store evals in `evals/` (rubrics, raw runs, scores, judge notes).

---

## 8. Local first, then cloud and automations

- New verification skills are built and observed **locally** first: watch how the agent drives Sonda, fix where it gets lost.
- Only after trusting it locally, run it on Albert's nan.builders workspace (VPS with Hermes, Pi and gentle-shell), on the same branch rules.
- Automations built on the same verification skills (none before v0.1 unless Albert authorizes it):
  - **Bug triage bot** (`sonda-triage`): picks GitHub Issues labelled `bug`, maps them to the Feature Map, reproduces on a clean checkout of `dev` with the fixture, checks whether `dev` already fixes it, and opens a PR to `dev` or posts findings on the issue.
  - **Dogfooding job:** CI runs `sonda scan` and `sonda verify --ci` on Sonda's own repository, so the product proves itself on its own code.
  - **Nightly bench:** `sonda bench` on the pinned repos, publishing the metrics table used in the README.

Scale gradually: do not jump from 1 trusted agent to many parallel agents; untrusted parallelism only burns tokens.

---

## 9. Project reference

- **Stack:** Python 3.14 with `uv` (fallback 3.13 only if M0 proves a dependency lacks wheels), tree-sitter, networkx, pydantic v2, SQLite, FastAPI + SSE, Typer + Rich, official MCP Python SDK, OpenAI-compatible LLM client (configurable provider). UI: React 19, TypeScript, Vite, Tailwind CSS 4, pnpm, D3, Motion, cmdk. Tests: pytest, hypothesis, vitest, Playwright. CI: GitHub Actions.
- **Repo layout:**

```text
sonda/
├── AGENTS.md  BRIEF.md  README.md  LICENSE  pyproject.toml
├── src/sonda/        # engine, one directory per module (section 5.1)
├── tests/            # mirrors src/; tests/invariants/ holds I-1 to I-9
├── ui/               # React app; built output is bundled into the wheel
│   ├── src/features/ src/api/ src/i18n/
│   └── e2e/
├── testdata/fixture-shop/   # generator + trap cases; repo/ is generated, gitignored
├── bench/            # repos.yaml (pinned commits, licenses), */truth.yaml
├── evals/            # skill evals
├── docs/             # feature-map.md, glossary.md
├── odd/tasks/        # ODD feature documents
├── scripts/          # check.sh, check_arch.py, check_text.py, make_fixture.py
└── .agents/skills/
```

- **Environments:** local only (engine on `127.0.0.1:7777`, Vite dev server for the UI) and CI on GitHub Actions. There is no production server. Releases are PyPI packages published by Albert.
- **Domain glossary:** `docs/glossary.md` (claim, anchor, basis, tag, freshness, run, ring, node, edge, impact wave, flight trace, mission, net, red net, behavior diff, receipt, landing report). Created in M1.
- **Owners / escalation:** Albert (GitHub `aam9063`) owns every decision, merge and release. Escalate product decisions, licenses, API keys and anything in the list below.
- **Things you must never do:**
  - merge any PR, push directly to `dev` or `main`, force-push a shared branch, create release tags or publish to PyPI;
  - disable RDD or skip `gentle-ai review assess` on a work-unit commit;
  - write a `confirmed` claim from model output, or weaken any invariant I-1 to I-9 to make a test pass;
  - run commands of a scanned repository outside `sonda.sandbox`, or point Sonda at a private repository during development;
  - send secrets or `.env*` content to any LLM, commit API keys, or use a real key in tests;
  - change a decision in BRIEF.md section 12 or start milestone M7 without Albert's authorization;
  - copy text from `rpraharaj/forward-deployed-engineer` without keeping its MIT notice.
