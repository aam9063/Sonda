"""Typer and Rich command line interface.

Commands: ``sonda scan``, ``sonda verify``, ``sonda open``, ``sonda impact``
and ``sonda trace``. Humans get Rich output, agents get ``--json``; every
command also accepts ``--no-llm``, which is a no-op because no LLM module is
wired yet. Errors leave through ``typer.echo(err=True)`` with exit code 1.
"""

from __future__ import annotations

import importlib.metadata
import json
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from sonda.cli import open as open_logic
from sonda.cli.errors import CliError
from sonda.cli.scan import run_scan
from sonda.cli.state import load_state
from sonda.cli.verify import run_verify
from sonda.gitio import GitError
from sonda.impact import impact_of
from sonda.models import Freshness, ScanOutput
from sonda.trace import trace_path
from sonda.verify import VerifyReport

__all__ = ["app"]

app = typer.Typer(
    help="Local-first evidence radar for unfamiliar repositories.",
    no_args_is_help=True,
)

_FRESHNESS_ORDER: tuple[Freshness, ...] = ("fresh", "stale", "missing")


def _version(value: bool) -> None:
    if value:
        Console().print(f"sonda {importlib.metadata.version('sonda')}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version,
            is_eager=True,
            help="Print the package version and exit.",
        ),
    ] = False,
) -> None:
    """Local-first evidence radar for unfamiliar repositories."""


@app.command()
def scan(
    path: Annotated[
        Path,
        typer.Argument(help="Git repository to scan.", show_default="current directory"),
    ] = Path("."),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="One JSON object on stdout instead of the Rich table."),
    ] = False,
    no_llm: Annotated[
        bool,
        typer.Option(
            "--no-llm",
            help=(
                "Accepted for surface parity; no LLM module is wired in M1, "
                "so scan runs completely without it."
            ),
        ),
    ] = False,
    since_days: Annotated[
        int,
        typer.Option("--since-days", min=1, help="History window in days for churn and owners."),
    ] = 90,
) -> None:
    """Scan a git repository into the evidence ledger and the map."""
    try:
        output = run_scan(path, since_days=since_days, use_llm=not no_llm)
    except (CliError, GitError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    if json_output:
        typer.echo(output.model_dump_json())
        return
    console = Console()
    console.print(_scan_table(output))
    console.print(_artifacts_line(output))


def _scan_table(output: ScanOutput) -> Table:
    table = Table(title="Sonda scan")
    table.add_column("Metric")
    table.add_column("Count", justify="right")
    table.add_row("Files", str(output.files))
    for tag, count in output.claims_by_tag.items():
        table.add_row(f"Claims ({tag})", str(count))
    table.add_row("Coverage limits", str(output.coverage_limits))
    table.add_row("Nodes", str(output.nodes))
    table.add_row("Edges", str(output.edges))
    table.add_row("Parse failures", str(output.parse_failures))
    return table


def _artifacts_line(output: ScanOutput) -> str:
    root = Path(output.repo_root)
    first, second = (root / artifact for artifact in output.artifacts)
    return f"Artifacts: {first} and {second}"


@app.command()
def verify(
    path: Annotated[
        Path,
        typer.Argument(
            help="Git repository whose ledger is verified.", show_default="current directory"
        ),
    ] = Path("."),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="One JSON object on stdout instead of the Rich table."),
    ] = False,
    ci: Annotated[
        bool,
        typer.Option(
            "--ci",
            help="Exit 1 when a stale or missing claim anchors a file this run changed.",
        ),
    ] = False,
    base_ref: Annotated[
        str,
        typer.Option("--base-ref", help="Git ref the CI gate compares the worktree against."),
    ] = "HEAD",
    no_llm: Annotated[
        bool,
        typer.Option(
            "--no-llm",
            help=(
                "Accepted for surface parity; no LLM module is wired in M1, "
                "so verify runs completely without it."
            ),
        ),
    ] = False,
) -> None:
    """Verify the freshness of every anchored claim in the ledger."""
    try:
        outcome = run_verify(path, ci=ci, base_ref=base_ref, use_llm=not no_llm)
    except (CliError, GitError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    if json_output:
        payload = outcome.report.model_dump(mode="json")
        if outcome.should_fail_ci is not None:
            payload["should_fail_ci"] = outcome.should_fail_ci
        typer.echo(json.dumps(payload))
    else:
        console = Console()
        console.print(_verify_table(outcome.report))
        console.print(_freshness_summary(outcome.report))
    if outcome.should_fail_ci:
        raise typer.Exit(1)


def _verify_table(report: VerifyReport) -> Table:
    table = Table(title="Sonda verify")
    table.add_column("Claim")
    table.add_column("Statement")
    table.add_column("Freshness")
    for check in report.claims:
        table.add_row(check.claim_id, check.statement, check.freshness)
    return table


def _freshness_summary(report: VerifyReport) -> str:
    counts = Counter(check.freshness for check in report.claims)
    return "Freshness: " + ", ".join(
        f"{freshness}: {counts[freshness]}" for freshness in _FRESHNESS_ORDER
    )


@app.command()
def impact(
    target: Annotated[
        str,
        typer.Argument(help="Repository-relative path of the node to measure."),
    ],
    path: Annotated[
        Path,
        typer.Argument(help="Git repository that was scanned.", show_default="current directory"),
    ] = Path("."),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="One JSON object on stdout instead of the Rich table."),
    ] = False,
) -> None:
    """Show what breaks if this node changes: direct, indirect, co-change and covering tests."""
    try:
        _, repository_map, _ = load_state(path)
        report = impact_of(repository_map, target)
    except (CliError, GitError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    if json_output:
        typer.echo(report.model_dump_json())
        return
    console = Console()
    if report.reason:
        console.print(report.reason)
        return
    table = Table(title=f"Impact of {report.target}")
    table.add_column("Ring")
    table.add_column("Node")
    table.add_column("Distance")
    table.add_column("Covered by")
    for node in [*report.direct, *report.indirect]:
        table.add_row(
            str(node.ring),
            node.id,
            str(node.distance),
            ", ".join(node.covering_tests) or "no test",
        )
    console.print(table)
    for partner in report.cochange:
        console.print(f"co-change: {partner.id} ({partner.count})")
    console.print(
        f"{report.ring_counts['direct']} direct, {report.ring_counts['indirect']} indirect, "
        f"{len(report.uncovered)} uncovered"
    )


@app.command()
def trace(
    entry: Annotated[
        str,
        typer.Argument(help="Route, command or node id to trace to persistence."),
    ],
    path: Annotated[
        Path,
        typer.Argument(help="Git repository that was scanned.", show_default="current directory"),
    ] = Path("."),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="One JSON object on stdout instead of the Rich table."),
    ] = False,
) -> None:
    """Follow one entry point to persistence, marking hops that are only inferred."""
    try:
        root, repository_map, claims = load_state(path)
        result = trace_path(root, repository_map, entry, claims=claims)
    except (CliError, GitError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    if json_output:
        typer.echo(result.model_dump_json())
        return
    console = Console()
    table = Table(title=f"Trace of {result.entry}")
    table.add_column("Hop")
    table.add_column("Node")
    table.add_column("Confidence")
    table.add_column("Reason")
    for index, hop in enumerate(result.hops, start=1):
        table.add_row(str(index), hop.node, hop.confidence, hop.reason)
    console.print(table)
    if result.reaches_persistence:
        console.print("reaches persistence")
    else:
        console.print(result.reason or "no path to persistence")


@app.command(name="open")
def open_command(
    path: Annotated[
        Path,
        typer.Argument(help="Git repository to open.", show_default="current directory"),
    ] = Path("."),
    port: Annotated[
        int,
        typer.Option("--port", min=1, help="TCP port for the local server."),
    ] = 7777,
    no_browser: Annotated[
        bool,
        typer.Option("--no-browser", help="Do not open a browser when the server starts."),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="One JSON object on stdout, then exit without serving."),
    ] = False,
    ui_dir: Annotated[
        Path | None,
        typer.Option(
            "--ui-dir",
            help="Serve this directory as the radar UI instead of the packaged one.",
        ),
    ] = None,
    no_llm: Annotated[
        bool,
        typer.Option(
            "--no-llm",
            help=(
                "Accepted for surface parity; no LLM module is wired in M1, "
                "so open runs completely without it."
            ),
        ),
    ] = False,
) -> None:
    """Scan if needed, then serve the map, the evidence and the UI on 127.0.0.1."""
    try:
        plan = open_logic.prepare_open(path, port=port, ui_dir=ui_dir)
    except (CliError, GitError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    if json_output:
        typer.echo(plan.model_dump_json())
        return
    console = Console()
    console.print(f"Sonda radar at {plan.url} (Ctrl+C to stop)")
    raise typer.Exit(open_logic.serve(path, port=port, open_browser=not no_browser, ui_dir=ui_dir))
