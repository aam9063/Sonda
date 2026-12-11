"""Landing report rendered from fresh claims.

The report module turns the ledger's evidence into a Markdown landing report
and a self-contained HTML page. It reads claims and the repository map, keeps
only ``fresh`` claims (stale and missing evidence never reaches the report)
and marks every ``inferred`` claim visibly in both formats. Rendering is
deterministic: the output carries no wall-clock fields, so two runs over
unchanged evidence serialize identically.
"""

from __future__ import annotations

import html
from collections import Counter

from pydantic import BaseModel, Field

from sonda.graph import RepositoryMap
from sonda.models import Claim, ClaimTag

__all__ = ["ReportOutput", "fresh_claims", "render_html", "render_markdown"]

_TITLE = "Sonda landing report"
_INFERENCE_MARK = " (inferred)"
_TAG_ORDER: tuple[ClaimTag, ...] = ("confirmed", "inferred", "unverified")
_MARKDOWN_PATH = ".sonda/report.md"
_HTML_PATH = ".sonda/report.html"

_STYLE = """\
body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 56rem; color: #202124; }
h1 { font-size: 1.5rem; } h2 { font-size: 1.15rem; margin-top: 2rem; }
code { background: #f1f3f4; padding: 0 0.25rem; border-radius: 3px; }
li { margin: 0.35rem 0; }
.tag { font-weight: 600; }
.tag-confirmed { color: #188038; }
.tag-inferred { color: #b45309; }
.tag-unverified { color: #5f6368; }
.inferred { color: #b45309; font-weight: 600; }
"""


class ReportOutput(BaseModel):
    """JSON payload of ``sonda report``: the artifacts written and the claim counts.

    ``fresh_by_tag`` counts the ``fresh`` claims the report shows, ``excluded``
    the ``stale`` and ``missing`` claims it left out. ``markdown_path`` and
    ``html_path`` are repository-relative posix paths under ``<repo>/.sonda/``.
    """

    repo_root: str
    head_commit: str = ""
    claims_total: int
    claims_fresh: int
    fresh_by_tag: dict[ClaimTag, int] = Field(default_factory=lambda: dict[ClaimTag, int]())
    excluded: int
    markdown_path: str = _MARKDOWN_PATH
    html_path: str = _HTML_PATH


def fresh_claims(claims: list[Claim]) -> list[Claim]:
    """Keep only the ``fresh`` claims: stale and missing evidence never reaches the report."""
    return [claim for claim in claims if claim.freshness == "fresh"]


def render_markdown(
    claims: list[Claim],
    repository_map: RepositoryMap | None = None,
    *,
    excluded: int = 0,
) -> str:
    """Render the fresh claims as the Markdown landing report."""
    lines: list[str] = [
        f"# {_TITLE}",
        "",
        *_repository_lines(repository_map),
        "",
        "## Evidence",
        "",
    ]
    if claims:
        lines.extend(_markdown_claim(claim) for claim in claims)
    else:
        lines.append("No fresh claims.")
    lines.extend(["", "## Coverage", "", _coverage_line(claims, excluded)])
    return "\n".join(lines) + "\n"


def render_html(
    claims: list[Claim],
    repository_map: RepositoryMap | None = None,
    *,
    excluded: int = 0,
) -> str:
    """Render the fresh claims as one self-contained HTML page: inline CSS, no external files."""
    items = "".join(f"    {_html_claim(claim)}\n" for claim in claims)
    if not claims:
        items = "    <li>No fresh claims.</li>\n"
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        f"<title>{_TITLE}</title>\n"
        f"<style>\n{_STYLE}</style>\n"
        "</head>\n"
        "<body>\n"
        f"<h1>{_TITLE}</h1>\n"
        + "".join(f"<p>{line}</p>\n" for line in _repository_lines(repository_map))
        + "<h2>Evidence</h2>\n"
        '<ul class="claims">\n' + items + "</ul>\n"
        "<h2>Coverage</h2>\n"
        f"<p>{_coverage_line(claims, excluded)}</p>\n"
        "</body>\n"
        "</html>"
    )


def _repository_lines(repository_map: RepositoryMap | None) -> list[str]:
    if repository_map is None:
        return []
    return [
        f"Repository: {repository_map.root}",
        f"Head: {repository_map.head_commit}",
        f"Nodes: {len(repository_map.nodes)}. Edges: {len(repository_map.edges)}.",
    ]


def _coverage_line(claims: list[Claim], excluded: int) -> str:
    counts = Counter(claim.tag for claim in claims)
    by_tag = ", ".join(f"{tag}: {counts[tag]}" for tag in _TAG_ORDER)
    return f"Fresh: {len(claims)} ({by_tag}). Excluded stale or missing: {excluded}."


def _markdown_claim(claim: Claim) -> str:
    statement = claim.statement
    if claim.tag == "inferred":
        statement += _INFERENCE_MARK
    anchors = ", ".join(
        f"{anchor.path}:{anchor.start_line}-{anchor.end_line}" for anchor in claim.anchors
    )
    parts = [f"- `{claim.id}` **[{claim.tag}]** {statement}"]
    if anchors:
        parts.append(f"anchor: {anchors}")
    parts.append(f"basis: `{claim.basis}`")
    return " - ".join(parts)


def _html_claim(claim: Claim) -> str:
    statement = html.escape(claim.statement)
    if claim.tag == "inferred":
        statement += f'<span class="inferred">{_INFERENCE_MARK}</span>'
    anchors = ", ".join(
        f"{html.escape(anchor.path)}:{anchor.start_line}-{anchor.end_line}"
        for anchor in claim.anchors
    )
    anchor_text = f"anchor: {html.escape(anchors)}" if anchors else ""
    return (
        f"<li><code>{html.escape(claim.id)}</code> "
        f'<span class="tag tag-{claim.tag}">[{claim.tag}]</span> '
        f"{statement}"
        + (f" - {anchor_text}" if anchor_text else "")
        + f" - basis: <code>{html.escape(claim.basis)}</code></li>"
    )
