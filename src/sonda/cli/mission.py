"""The logic of ``sonda mission``: start a mission and pass its human gate.

The runner owns the state machine; this module only wires the repository, the
ledger and the model client together and reports every transition through a
callback as it happens. The repository is the current directory, matching the
command grammar in BRIEF 8.1. Nothing here can pass the gate: only
``sonda mission approve`` does, and it always needs a person who typed it.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from sonda.cli.errors import CliError
from sonda.gitio import is_git_repository
from sonda.ledger import Ledger
from sonda.llm import MODEL_VARIABLE, LlmClient, provider_from_environment
from sonda.missions import Mission, MissionEvent, MissionRunner, MissionUntil

__all__ = ["approve_mission", "discard_mission", "start_mission"]

_LEDGER_RELATIVE = ".sonda/ledger.sqlite3"
_DEFAULT_MODEL = "gpt-4o-mini"


def start_mission(
    repo: Path,
    intent: str,
    *,
    until: MissionUntil = "receipt",
    use_llm: bool = True,
    on_event: Callable[[MissionEvent], None] | None = None,
) -> Mission:
    """Run a new mission on ``repo`` up to ``until``, stopping at the approval gate."""
    llm = _llm_client(use_llm)
    with _ledger(repo) as ledger:
        runner = MissionRunner(repo, ledger=ledger, llm=llm, emit=on_event)
        return runner.start(intent, until=until)


def approve_mission(
    repo: Path,
    mission_id: str,
    *,
    use_llm: bool = True,
    on_event: Callable[[MissionEvent], None] | None = None,
) -> Mission:
    """Reload a mission waiting at the gate and run the proposal step (I-9)."""
    llm = _llm_client(use_llm)
    with _ledger(repo) as ledger:
        runner = MissionRunner(repo, ledger=ledger, llm=llm, emit=on_event)
        return runner.approve(mission_id)


def discard_mission(
    repo: Path,
    mission_id: str,
    *,
    on_event: Callable[[MissionEvent], None] | None = None,
) -> Mission:
    """Reload a mission and end it without applying anything; no model is needed."""
    with _ledger(repo) as ledger:
        runner = MissionRunner(repo, ledger=ledger, llm=None, emit=on_event)
        return runner.discard(mission_id)


def _llm_client(use_llm: bool) -> LlmClient | None:
    """Build the model client, or None when the person asked for no model at all."""
    if not use_llm:
        return None
    provider = provider_from_environment()
    model = os.environ.get(MODEL_VARIABLE, _DEFAULT_MODEL)
    return LlmClient(provider=provider, model=model)


def _ledger(repo: Path) -> Ledger:
    """Open the ledger of ``repo``, creating it when no scan ran yet."""
    root = Path(repo).resolve()
    if not is_git_repository(root):
        raise CliError(f"not a git repository: {root}")
    (root / ".sonda").mkdir(exist_ok=True)
    return Ledger(root / _LEDGER_RELATIVE)
