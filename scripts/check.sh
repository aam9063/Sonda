#!/usr/bin/env bash
# Every static check and test suite CI runs on a pull request to dev.
#
# Usage: scripts/check.sh
#        SONDA_E2E=1 scripts/check.sh    # also run Playwright, needs a live dev build
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

run() {
  local label="$1"
  shift
  printf '\n== %s\n' "$label"
  "$@"
}

run "ruff check" uv run ruff check .
run "ruff format --check" uv run ruff format --check .
run "pyright" uv run pyright
run "import-linter" uv run lint-imports
run "architecture" uv run python scripts/check_arch.py
run "text" uv run python scripts/check_text.py
run "pytest" uv run pytest

if [ -f ui/package.json ]; then
  if [ ! -d ui/node_modules ]; then
    printf '\n== ui node_modules is missing; run: pnpm -C ui install\n' >&2
    exit 1
  fi
  run "ui lint" pnpm -C ui lint
  run "ui typecheck" pnpm -C ui typecheck
  run "ui test" pnpm -C ui test
fi

if [ "${SONDA_E2E:-0}" = "1" ]; then
  run "ui e2e" pnpm -C ui e2e
fi

printf '\nall checks passed\n'
