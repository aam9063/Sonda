"""Typer and Rich command line interface.

Commands: ``sonda scan``, ``sonda verify``, ``sonda open``, ``sonda impact``,
``sonda trace``, ``sonda report`` and ``sonda mission``. Humans get Rich output,
agents get ``--json``; every command also accepts ``--no-llm``, which is a no-op
except for ``mission``, where it refuses because missions need the model. Errors
leave through ``typer.echo(err=True)`` with exit code 1.
"""

from __future__ import annotations

import importlib.metadata
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from sonda.cli import open as open_logic
from sonda.cli.bench import BenchOutput, run_bench
from sonda.cli.errors import CliError
from sonda.cli.mission import approve_mission, discard_mission, start_mission
from sonda.cli.report import run_report
from sonda.cli.scan import run_scan
from sonda.cli.state import load_state
from sonda.cli.verify import run_verify
from sonda.gitio import GitError
from sonda.impact import impact_of
from sonda.llm import LlmUnavailableError
from sonda.missions import Mission, MissionError, MissionEvent, MissionUntil
from sonda.models import Freshness, ScanOutput
from sonda.report import ReportOutput
from sonda.sandbox import SandboxError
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
        Console().print(f"sonda {importlib.metadata.version('sonda-cli')}")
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
def report(
    path: Annotated[
        Path,
        typer.Argument(
            help="Git repository whose landing report is rendered.",
            show_default="current directory",
        ),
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
                "Accepted for surface parity; the report is rendered entirely "
                "from the ledger without the model."
            ),
        ),
    ] = False,
) -> None:
    """Render the evidence landing report (Markdown and HTML) from fresh claims."""
    try:
        output = run_report(path, use_llm=not no_llm)
    except (CliError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    if json_output:
        typer.echo(output.model_dump_json())
        return
    root = Path(output.repo_root)
    console = Console()
    console.print(_report_table(output))
    console.print(f"Markdown: {root / output.markdown_path}")
    console.print(f"HTML: {root / output.html_path}")


def _report_table(output: ReportOutput) -> Table:
    table = Table(title="Sonda report")
    table.add_column("Metric")
    table.add_column("Count", justify="right")
    table.add_row("Claims (total)", str(output.claims_total))
    table.add_row("Claims (fresh)", str(output.claims_fresh))
    for tag, count in output.fresh_by_tag.items():
        table.add_row(f"Fresh ({tag})", str(count))
    table.add_row("Excluded (stale/missing)", str(output.excluded))
    return table


@app.command()
def bench(
    fetch: Annotated[
        bool,
        typer.Option("--fetch", help="Clone the pinned commits before measuring."),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="One JSON object on stdout instead of the Rich table."),
    ] = False,
) -> None:
    """Measure entry-point precision, recall and scan time on the pinned repos."""
    try:
        output = run_bench(fetch=fetch)
    except (CliError, OSError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    if json_output:
        typer.echo(output.model_dump_json())
        return
    Console().print(_bench_table(output))


def _bench_table(output: BenchOutput) -> Table:
    table = Table(title="Sonda bench")
    table.add_column("Repository")
    table.add_column("Precision", justify="right")
    table.add_column("Recall", justify="right")
    table.add_column("Scan time", justify="right")
    for row in output.repos:
        if row.skipped is not None:
            table.add_row(row.name, "-", "-", f"skipped: {row.skipped}")
            continue
        precision = f"{row.precision:.2f}" if row.precision is not None else "-"
        recall = f"{row.recall:.2f}" if row.recall is not None else "-"
        scan_time = f"{row.scan_time_seconds:.2f}s" if row.scan_time_seconds is not None else "-"
        table.add_row(row.name, precision, recall, scan_time)
    return table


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


_MISSION_ACTIONS = ("approve", "discard")


@app.command(name="mission")
def mission(
    action: Annotated[
        str,
        typer.Argument(
            help='An intent in quotes, or "approve" or "discard" together with a mission id.'
        ),
    ],
    value: Annotated[
        str | None,
        typer.Argument(help="Mission id, required when the action is approve or discard."),
    ] = None,
    until: Annotated[
        MissionUntil,
        typer.Option("--until", help="Where a new mission stops: net, proposal or receipt."),
    ] = "receipt",
    json_output: Annotated[
        bool,
        typer.Option("--json", help="One JSON object on stdout instead of the Rich output."),
    ] = False,
    no_llm: Annotated[
        bool,
        typer.Option(
            "--no-llm",
            help=(
                "Run without the model; missions refuse, because they need it "
                "to locate, write the net and propose (BRIEF 8.1)."
            ),
        ),
    ] = False,
) -> None:
    """Run a mission on the current repository, or approve or discard one at its gate."""
    on_event = None if json_output else _echo_mission_event
    try:
        if action in _MISSION_ACTIONS:
            finished = _pass_gate(
                action,
                value,
                use_llm=not no_llm,
                on_event=on_event,
            )
        else:
            if value is not None:
                typer.echo(
                    f"error: unexpected argument {value!r} after the intent; "
                    "quote the whole intent",
                    err=True,
                )
                raise typer.Exit(1)
            finished = start_mission(
                Path("."),
                action,
                until=until,
                use_llm=not no_llm,
                on_event=on_event,
            )
    except (
        CliError,
        GitError,
        LlmUnavailableError,
        MissionError,
        OSError,
        SandboxError,
    ) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    _report_mission(finished, json_output=json_output)


def _pass_gate(
    action: str,
    value: str | None,
    *,
    use_llm: bool,
    on_event: Callable[[MissionEvent], None] | None,
) -> Mission:
    """Run ``approve`` or ``discard`` for the mission id the person typed (I-9)."""
    if value is None:
        typer.echo(f"error: mission {action} needs a mission id", err=True)
        raise typer.Exit(1)
    if action == "approve":
        return approve_mission(Path("."), value, use_llm=use_llm, on_event=on_event)
    return discard_mission(Path("."), value, on_event=on_event)


def _echo_mission_event(event: MissionEvent) -> None:
    typer.echo(f"[{event.state}] {event.step}: {event.detail}")


def _report_mission(mission: Mission, *, json_output: bool) -> None:
    """End the Rich output with the state, the receipt path and the gate message."""
    if json_output:
        typer.echo(json.dumps(mission.model_dump(mode="json")))
        return
    console = Console()
    state_line = f"Mission {mission.id} state: {mission.state}"
    if mission.stop_reason:
        state_line += f" ({mission.stop_reason})"
    console.print(state_line)
    if mission.state == "receipt" and mission.receipt_path:
        console.print(f"Receipt: {mission.receipt_path}")
    if any(step.state == "waiting_approval" for step in mission.steps):
        console.print(
            f"Mission {mission.id} is waiting for your approval before the "
            "proposal step (I-9). Nothing is proposed until you decide."
        )
        console.print(f"Approve: sonda mission approve {mission.id}")
        console.print(f"Discard: sonda mission discard {mission.id}")
