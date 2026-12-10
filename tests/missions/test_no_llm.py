"""A mission without a model is refused before anything is created (BRIEF 8.1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from sonda.ledger import Ledger
from sonda.missions import MissionError, MissionRunner


def test_a_mission_without_a_model_is_refused(mission_repo: Path, ledger: Ledger) -> None:
    runner = MissionRunner(mission_repo, ledger=ledger, llm=None)

    with pytest.raises(MissionError, match="no-llm"):
        runner.start("anything at all")

    assert not (mission_repo / ".sonda" / "missions").exists()
    assert runner.get("anything") is None
