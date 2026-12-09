"""Property tests for the re-hash: unmodified text verifies fresh, any mutated
line inside the anchor range verifies stale."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from hypothesis.strategies import DrawFn, composite

from sonda.ledger import Ledger
from sonda.models import Anchor, Claim, hash_lines
from sonda.verify import verify_ledger

LINE = st.text(
    alphabet=st.characters(min_codepoint=32, blacklist_categories=("Cs",)),
    min_size=1,
    max_size=20,
)


@composite
def anchored_range(draw: DrawFn) -> tuple[list[str], int, int, int]:
    lines = draw(st.lists(LINE, min_size=1, max_size=10))
    start = draw(st.integers(1, len(lines)))
    end = draw(st.integers(start, len(lines)))
    mutated = draw(st.integers(start - 1, end - 1))
    return lines, start, end, mutated


def put(root: Path, relpath: str, text: str) -> None:
    target = root / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(case=anchored_range())
def test_an_unmodified_file_verifies_fresh_and_a_mutated_line_verifies_stale(
    case: tuple[list[str], int, int, int],
    tmp_path: Path,
) -> None:
    lines, start, end, mutated_index = case
    text = "\n".join(lines)
    assert text != ""
    put(tmp_path, "app.py", text)
    anchor = Anchor(
        path="app.py",
        start_line=start,
        end_line=end,
        content_sha256=hash_lines(text, start, end),
        commit="0" * 40,
    )
    claim = Claim(
        id="claim-1",
        kind="entry_point",
        statement="app.py has an entry point",
        tag="inferred",
        basis="rule:fastapi-routes",
        anchors=[anchor],
        run_ids=[],
        freshness="fresh",
        created_at=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
    )
    with Ledger(tmp_path / f"ledger-{uuid4().hex}.sqlite3") as ledger:
        ledger.add_claim(claim)

        fresh = verify_ledger(tmp_path, ledger)
        assert fresh.claims[0].freshness == "fresh"
        assert fresh.claims[0].anchors[0].outcome == "unchanged"
        stored = ledger.get_claim("claim-1")
        assert stored is not None
        assert stored.freshness == "fresh"

        mutated = list(lines)
        mutated[mutated_index] = mutated[mutated_index] + "!"
        put(tmp_path, "app.py", "\n".join(mutated))

        stale = verify_ledger(tmp_path, ledger)
        assert stale.claims[0].freshness == "stale"
        assert stale.claims[0].anchors[0].outcome == "stale"
        stored = ledger.get_claim("claim-1")
        assert stored is not None
        assert stored.freshness == "stale"
