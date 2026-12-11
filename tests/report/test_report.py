"""``sonda report`` rendering: fresh-only evidence, visible inference marks, one HTML file."""

from __future__ import annotations

from datetime import UTC, datetime

from sonda.graph import RepositoryMap
from sonda.models import Anchor, Claim, ClaimTag, Freshness, Node
from sonda.report import fresh_claims, render_html, render_markdown

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

_ANCHOR = Anchor(
    path="app/main.py",
    start_line=6,
    end_line=8,
    content_sha256="a" * 64,
    commit="0" * 40,
)


def _claim(
    claim_id: str,
    statement: str,
    tag: ClaimTag,
    freshness: Freshness,
) -> Claim:
    return Claim(
        id=claim_id,
        kind="entry_point",
        statement=statement,
        tag=tag,
        basis="rule:py:fastapi-route",
        anchors=[_ANCHOR],
        freshness=freshness,
        created_at=NOW,
    )


def _map() -> RepositoryMap:
    return RepositoryMap(
        root="/repo",
        head_commit="0" * 40,
        nodes=[
            Node(id="app/main.py", path="app/main.py", lang="python", ring=1),
            Node(id="app/utils.py", path="app/utils.py", lang="python", ring=2),
        ],
        edges=[],
    )


def test_fresh_claims_keeps_only_fresh_and_the_report_shows_the_excluded_count() -> None:
    claims = [
        _claim("c-fresh", "fresh claim statement", "confirmed", "fresh"),
        _claim("c-stale", "stale claim statement", "confirmed", "stale"),
        _claim("c-missing", "missing claim statement", "confirmed", "missing"),
    ]

    fresh = fresh_claims(claims)
    markdown = render_markdown(fresh, _map(), excluded=len(claims) - len(fresh))
    page = render_html(fresh, _map(), excluded=len(claims) - len(fresh))

    assert [claim.id for claim in fresh] == ["c-fresh"]
    assert "fresh claim statement" in markdown
    assert "stale claim statement" not in markdown
    assert "missing claim statement" not in markdown
    assert "Excluded stale or missing: 2." in markdown
    assert "fresh claim statement" in page
    assert "stale claim statement" not in page


def test_html_contains_only_fresh_claims() -> None:
    claims = [
        _claim("c-fresh", "fresh claim statement", "confirmed", "fresh"),
        _claim("c-stale", "stale claim statement", "confirmed", "stale"),
    ]

    page = render_html(fresh_claims(claims))

    assert "fresh claim statement" in page
    assert "stale claim statement" not in page


def test_inferred_fresh_claim_is_marked_in_markdown_and_confirmed_is_not() -> None:
    claims = [
        _claim("c-confirmed", "confirmed claim statement", "confirmed", "fresh"),
        _claim("c-inferred", "inferred claim statement", "inferred", "fresh"),
    ]

    markdown = render_markdown(claims)

    assert "inferred claim statement (inferred)" in markdown
    confirmed_line = next(
        line for line in markdown.splitlines() if "confirmed claim statement" in line
    )
    assert "(inferred)" not in confirmed_line


def test_inferred_fresh_claim_is_marked_in_html_and_confirmed_is_not() -> None:
    claims = [
        _claim("c-confirmed", "confirmed claim statement", "confirmed", "fresh"),
        _claim("c-inferred", "inferred claim statement", "inferred", "fresh"),
    ]

    page = render_html(claims)

    assert 'inferred claim statement<span class="inferred"> (inferred)</span>' in page
    confirmed_area = page.split("confirmed claim statement", 1)[1].split("</li>", 1)[0]
    assert 'class="inferred"' not in confirmed_area


def test_html_is_a_single_self_contained_file() -> None:
    claims = [_claim("c-1", "entry claim statement", "confirmed", "fresh")]

    page = render_html(claims, _map())

    assert page.startswith("<!DOCTYPE html>")
    assert page.rstrip().endswith("</html>")
    for fragment in ("<script", "<link", "<img", "http://", "https://"):
        assert fragment not in page


def test_both_formats_show_the_map_context_and_the_anchors() -> None:
    claims = [_claim("c-1", "entry claim statement", "confirmed", "fresh")]

    markdown = render_markdown(claims, _map())
    page = render_html(claims, _map())

    for rendered in (markdown, page):
        assert "app/main.py:6-8" in rendered
        assert "0" * 40 in rendered
        assert "2" in rendered  # node count of the map context
