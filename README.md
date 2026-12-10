# Sonda

Sonda takes an engineer from an unfamiliar repository to a first safe change, and shows
that work live on a visual radar where every claim carries its evidence and expires when
the code changes.

Status: **M0 bootstrap**. There is no scan engine yet. This repository holds the tooling,
the deterministic fixture and the CI contract that the following milestones build on.

## How to work here

`AGENTS.md` is the operating manual for agents. `BRIEF.md` is the product brief, the
milestone order and the invariants. When they contradict each other, stop and ask.

## Development

Requirements: Python 3.14 with `uv`, Node 24 with `pnpm`, and `git`.

```bash
uv sync                              # Python environment and dev tools
pnpm -C ui install                   # UI dependencies
scripts/check.sh                     # every static check, test suite included
```

The fixture repository used by tests and demos is generated, never committed:

```bash
uv run python scripts/make_fixture.py            # writes testdata/fixture-shop/repo
uv run python scripts/make_fixture.py --check    # regenerates twice and compares commit ids
```

### Distribution

`uv build` produces a wheel with the compiled UI inside. The build hook in
`hatch_build.py` runs `pnpm -C ui build` when `ui/dist` is missing or older
than `ui/src`, then places `ui/dist` at `sonda/api/static/` inside the wheel,
which is where the installed `sonda open` looks for it. Only building the UI
needs Node 24 and pnpm: `uv sync` (editable install) never runs Node, and a
machine without pnpm can still install and run Sonda when `ui/dist` already
exists.

## Layout

```text
src/sonda/          engine, one package per module (see AGENTS.md 5.1)
tests/              mirrors src/; tests/invariants/ holds I-1 to I-9
ui/                 React app, bundled into the wheel
testdata/           fixture generator; repo/ is generated and ignored
bench/              pinned public repos with their hand-written ground truth
scripts/            check.sh, check_arch.py, check_text.py, make_fixture.py
```

## License

MIT. See `LICENSE`.
