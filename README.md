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
