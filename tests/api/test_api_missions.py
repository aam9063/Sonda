"""The mission API: start, the SSE stream and the one human gate (T7, S8, S12, I-9).

Every rule is asserted through the HTTP surface the way a client uses it: status
code, body shape and, for the stream, the sequence of received events. The model
is always the fake provider from the environment, so no network and no real key
is involved; the repositories come from ``tests.support_repos``.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.routing import Route
from tests import support_repos
from tests.missions.conftest import (
    REPLY_LOCATE,
    REPLY_NET_GREEN,
    REPLY_NET_RED,
    REPLY_PROPOSAL_FORGING_CONFTEST_VIA_ARGV,
    REPLY_PROPOSAL_SAFE,
)

from sonda import gitio
from sonda.api import create_app
from sonda.ledger import Ledger
from sonda.missions.record import load_record

_UNKNOWN_ID = "0" * 32

# The failing repository holds no ``src/pkg``: its locate answer names its own test file.
_REPLY_LOCATE_RED = json.dumps({"target": "tests/test_red.py", "reason": "the behaviour to pin"})

_MISSION_KEYS = {
    "id",
    "intent",
    "state",
    "branch",
    "worktree",
    "stop_reason",
    "steps",
    "receipt_path",
    "cases",
}


@pytest.fixture
def passing_repo(tmp_path: Path) -> Path:
    """A committed Python repository whose suite passes."""
    return support_repos.passing_python_repo(tmp_path / "repo")


@pytest.fixture
def failing_repo(tmp_path: Path) -> Path:
    """A committed Python repository whose suite fails, so the net turns red."""
    return support_repos.failing_python_repo(tmp_path / "repo")


@pytest.fixture
def script_llm(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Point the next mission request at the fake provider with scripted replies."""

    def script(replies: list[str]) -> None:
        monkeypatch.setenv("SONDA_LLM_PROVIDER", "fake")
        monkeypatch.setenv("SONDA_LLM_FAKE_REPLIES", "\x1f".join(replies))

    return script


@pytest.fixture
def no_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove every provider configuration, the way a machine without keys looks."""
    monkeypatch.delenv("SONDA_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("SONDA_LLM_FAKE_REPLIES", raising=False)


def _client(repo: Path) -> TestClient:
    return TestClient(create_app(repo))


def _start(
    client: TestClient,
    script_llm: Callable[..., None],
    *,
    until: str | None = "receipt",
    replies: list[str] | None = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Start a mission through the API and return its payload."""
    script_llm(replies if replies is not None else [REPLY_LOCATE, REPLY_NET_GREEN])
    payload: dict[str, Any] = {"intent": "keep the value pinned"}
    if until is not None:
        payload["until"] = until
    if body is not None:
        payload = body
    response = client.post("/api/missions", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def _gate_event(event: dict[str, Any]) -> bool:
    return event["state"] == "net" and event["step"] == "proposal"


def _read_gate_stream(response: Any) -> list[dict[str, Any]]:
    """The replay of an open (gate) stream: every event up to and including the gate."""
    events: list[dict[str, Any]] = []
    for line in response.iter_lines():
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: ") :]))
        if events and _gate_event(events[-1]):
            return events
    return events


def _read_data_events(lines: Any) -> list[dict[str, Any]]:
    """Every event from ``data:`` lines of an SSE response."""
    events: list[dict[str, Any]] = []
    for line in lines:
        if not line.startswith("data: "):
            continue
        events.append(json.loads(line[len("data: ") :]))
    return events


def _mission_record(repo: Path, mission_id: str) -> str:
    """The raw mission record on disk, as the streaming path must leave it."""
    return (repo / ".sonda" / "missions" / mission_id / "mission.json").read_text(encoding="utf-8")


def _file_tree(repo: Path) -> dict[str, tuple[int, int]]:
    """Every file outside ``.sonda`` with its size and mtime, for leak checks."""
    snapshot: dict[str, tuple[int, int]] = {}
    for path in sorted(repo.rglob("*")):
        if ".sonda" in path.relative_to(repo).parts or not path.is_file():
            continue
        stat = path.stat()
        snapshot[str(path.relative_to(repo))] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


def _claim_state(repo: Path) -> list[tuple[str, str]]:
    """The id and freshness of every claim in the ledger, for leak checks."""
    with Ledger(repo / ".sonda" / "ledger.sqlite3") as ledger:
        return [(claim.id, claim.freshness) for claim in ledger.list_claims()]


# Rule 1: POST /api/missions starts the mission and answers with its payload.


def test_start_returns_the_mission_payload_at_its_target(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)

    payload = _start(client, script_llm, until="net")

    assert set(payload) == _MISSION_KEYS
    assert payload["state"] == "net"
    assert payload["branch"].startswith("sonda/")
    assert payload["stop_reason"] is None
    assert [step["name"] for step in payload["steps"]] == [
        "locating",
        "impact",
        "net",
        "proposal",
        "behavior_diff",
        "receipt",
    ]
    assert Path(payload["worktree"]).is_dir()


def test_a_mission_that_stops_during_the_request_returns_its_terminal_state(
    failing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(failing_repo)

    payload = _start(client, script_llm, replies=[_REPLY_LOCATE_RED, REPLY_NET_RED], until="net")

    assert payload["state"] == "stopped"
    assert payload["stop_reason"] == "red_net"


def test_an_empty_intent_is_refused_with_a_clear_message(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    script_llm([REPLY_LOCATE, REPLY_NET_GREEN])

    response = client.post("/api/missions", json={"intent": ""})

    assert response.status_code == 422
    assert "intent" in response.text
    assert not (passing_repo / ".sonda" / "missions").exists()


# Rule 2: GET /api/missions/{id}/events replays, streams and closes.


def test_the_stream_replays_every_emitted_event_in_seq_order_and_then_closes(
    failing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(failing_repo)
    payload = _start(client, script_llm, replies=[_REPLY_LOCATE_RED, REPLY_NET_RED], until="net")

    with client.stream("GET", f"/api/missions/{payload['id']}/events") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = _read_data_events(response.iter_lines())

    assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
    assert all(event["mission_id"] == payload["id"] for event in events)
    assert events[0]["state"] == "locating"
    assert events[-1]["state"] == "stopped"
    assert "the net must be green" in events[-1]["detail"]


def test_an_unknown_id_is_a_404_before_the_stream_opens(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    script_llm([REPLY_LOCATE, REPLY_NET_GREEN])

    response = client.get(f"/api/missions/{_UNKNOWN_ID}/events")

    assert response.status_code == 404
    assert "unknown mission" in response.json()["detail"]


def test_after_approval_the_stream_replays_the_whole_history_and_closes(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    payload = _start(client, script_llm)
    script_llm([REPLY_PROPOSAL_SAFE])
    approved = client.post(f"/api/missions/{payload['id']}/approve")
    assert approved.status_code == 200, approved.text

    with client.stream("GET", f"/api/missions/{payload['id']}/events") as response:
        events = _read_data_events(response.iter_lines())

    assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
    assert [event["state"] for event in events][-1] == "receipt"
    assert any(event["state"] == "proposal" for event in events)


# Rule 3: POST /api/missions/{id}/approve is the one human gate.


def test_approve_passes_the_gate_and_returns_the_mission(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    payload = _start(client, script_llm)
    script_llm([REPLY_PROPOSAL_SAFE])

    response = client.post(f"/api/missions/{payload['id']}/approve")

    assert response.status_code == 200
    approved = response.json()
    assert set(approved) == _MISSION_KEYS
    assert approved["state"] == "receipt"
    assert approved["branch"] == payload["branch"]
    assert all(step["state"] == "passed" for step in approved["steps"])
    assert approved["receipt_path"] is not None
    assert Path(approved["receipt_path"]).is_file()


def test_the_mission_payload_carries_the_behavior_cases(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    payload = _start(client, script_llm)
    script_llm([REPLY_PROPOSAL_SAFE])

    approved = client.post(f"/api/missions/{payload['id']}/approve")

    assert approved.status_code == 200, approved.text
    body = approved.json()
    record = json.loads(_mission_record(passing_repo, payload["id"]))
    assert body["cases"] == record["mission"]["cases"]
    assert {case["test"] for case in body["cases"]} == {
        "tests/test_ok.py::test_ok",
        "tests/test_characterisation.py::test_value_is_pinned",
    }
    assert body["cases"][0]["requested"] is False


def test_a_refused_table_is_a_first_class_outcome_in_the_payload(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    """A mission whose channels disagree carries the refusal, not an empty truth."""
    client = _client(passing_repo)
    payload = _start(client, script_llm)
    script_llm([REPLY_PROPOSAL_FORGING_CONFTEST_VIA_ARGV])

    approved = client.post(f"/api/missions/{payload['id']}/approve")

    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["cases"] == []
    refusal = body["cases_refusal"]
    assert refusal["side"] == "after"
    assert refusal["reason"] in {"outcome_mismatch", "presence_mismatch"}
    assert refusal["tests"]
    record = json.loads(_mission_record(passing_repo, payload["id"]))
    assert record["mission"]["cases_refusal"] == refusal


def test_the_payload_has_no_refusal_key_without_a_refusal(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    """An agreed table keeps the payload exactly as every existing client reads it."""
    client = _client(passing_repo)
    payload = _start(client, script_llm)
    script_llm([REPLY_PROPOSAL_SAFE])

    approved = client.post(f"/api/missions/{payload['id']}/approve")

    assert approved.status_code == 200, approved.text
    assert "cases_refusal" not in approved.json()
    assert approved.json()["cases"]


def test_approve_refuses_an_unknown_id(passing_repo: Path, script_llm: Callable[..., None]) -> None:
    client = _client(passing_repo)
    script_llm([REPLY_PROPOSAL_SAFE])

    response = client.post(f"/api/missions/{_UNKNOWN_ID}/approve")

    assert response.status_code == 404
    assert "unknown mission" in response.json()["detail"]


def test_approve_refuses_a_mission_not_waiting_at_the_gate(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    payload = _start(client, script_llm, until="net")

    response = client.post(f"/api/missions/{payload['id']}/approve")

    assert response.status_code == 409
    assert "not waiting at the approval gate" in response.json()["detail"]


def test_approve_refuses_an_already_terminal_mission(
    failing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(failing_repo)
    payload = _start(client, script_llm, replies=[_REPLY_LOCATE_RED, REPLY_NET_RED], until="net")
    script_llm([REPLY_PROPOSAL_SAFE])

    response = client.post(f"/api/missions/{payload['id']}/approve")

    assert response.status_code == 409
    assert "already finished in state stopped" in response.json()["detail"]


# Rule 4: I-9, approve is the only way past the gate, on any surface.


def test_the_mission_routes_are_exactly_the_four_of_s8(passing_repo: Path) -> None:
    app = create_app(passing_repo)

    paths = sorted(
        route.path
        for route in app.routes
        if isinstance(route, Route) and "/api/missions" in route.path
    )
    assert paths == [
        "/api/missions",
        "/api/missions/{mission_id}/approve",
        "/api/missions/{mission_id}/discard",
        "/api/missions/{mission_id}/events",
    ]
    approving = [
        route.path for route in app.routes if isinstance(route, Route) and "approve" in route.path
    ]
    assert approving == ["/api/missions/{mission_id}/approve"]


def test_no_request_flag_can_auto_approve_the_gate(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)

    payload = _start(
        client,
        script_llm,
        body={"intent": "keep the value pinned", "auto_approve": True, "yes": True},
    )

    assert payload["state"] == "net"
    proposal = next(step for step in payload["steps"] if step["name"] == "proposal")
    assert proposal["state"] == "waiting_approval"


def test_the_mcp_surface_exposes_no_approval_tool() -> None:
    import sonda.mcp

    public_names = [name for name in dir(sonda.mcp) if not name.startswith("_")]
    approval_like = [name for name in public_names if "approve" in name.lower()]
    assert approval_like == []


# Rule 5: a mission needs a model, and refuses before starting half of one.


def test_a_mission_without_a_provider_is_refused_and_starts_nothing(
    passing_repo: Path, no_llm: None
) -> None:
    client = _client(passing_repo)

    response = client.post("/api/missions", json={"intent": "keep the value pinned"})

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "SONDA_LLM_PROVIDER" in detail
    assert not (passing_repo / ".sonda" / "missions").exists()


# Rule 6: S12, an emitted event reaches an open stream within 500 ms.


def test_an_emitted_event_reaches_the_stream_within_500ms(
    passing_repo: Path,
    script_llm: Callable[..., None],
) -> None:
    client = _client(passing_repo)
    payload = _start(client, script_llm)
    received: list[tuple[dict[str, Any], float]] = []

    def read_stream() -> None:
        """Consume the stream, timestamping every line the moment it arrives."""
        with client.stream("GET", f"/api/missions/{payload['id']}/events") as stream:
            assert stream.status_code == 200
            assert stream.headers["content-type"].startswith("text/event-stream")
            for line in stream.iter_lines():
                if line.startswith("data: "):
                    received.append((json.loads(line[len("data: ") :]), time.time()))

    reader = threading.Thread(target=read_stream, name="sse-reader")
    reader.start()
    assert _wait_until(lambda: any(_gate_event(event) for event, _ in received)), received
    replayed = len(received)

    script_llm([REPLY_PROPOSAL_SAFE])
    response = client.post(f"/api/missions/{payload['id']}/approve")
    assert response.status_code == 200, response.text
    reader.join(timeout=120.0)
    assert not reader.is_alive(), "the stream must close once the mission is terminal"

    live = received[replayed:]
    assert live, "the approval must emit events into the already open stream"
    for event, received_at in live:
        emitted_at = datetime.fromisoformat(event["at"]).astimezone(UTC).timestamp()
        assert received_at - emitted_at < 0.5, (event["seq"], received_at - emitted_at)


def _wait_until(predicate: Callable[[], bool], *, timeout: float = 30.0) -> bool:
    """Wait for ``predicate`` without busy-spinning the interpreter."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


# Rule 7: the stream must not leak.


def test_streaming_writes_nothing_outside_sonda_nor_the_ledger(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    payload = _start(client, script_llm)
    files_before = _file_tree(passing_repo)
    claims_before = _claim_state(passing_repo)
    record_before = _mission_record(passing_repo, payload["id"])

    for _ in range(2):
        with client.stream("GET", f"/api/missions/{payload['id']}/events") as response:
            events = _read_gate_stream(response)
        assert events

    assert _file_tree(passing_repo) == files_before
    assert _claim_state(passing_repo) == claims_before
    record_after = _mission_record(passing_repo, payload["id"])
    assert record_after == record_before


def test_closing_the_stream_leaves_a_working_mission_record(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    payload = _start(client, script_llm)

    with client.stream("GET", f"/api/missions/{payload['id']}/events") as response:
        events = _read_gate_stream(response)
    assert events, "the replay must arrive before the client disconnects"

    record = load_record(passing_repo, payload["id"])
    assert record.mission.state == "net"
    script_llm([REPLY_PROPOSAL_SAFE])
    approved = client.post(f"/api/missions/{payload['id']}/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["state"] == "receipt"
    assert load_record(passing_repo, payload["id"]).mission.state == "receipt"


# Rule 8: two concurrent approvals walk the gate exactly once (I-9).


def test_two_concurrent_approves_walk_the_gate_once(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    started = _start(client, script_llm, until="receipt")
    script_llm([REPLY_PROPOSAL_SAFE])
    barrier = threading.Barrier(2)
    results: list[int] = []

    def approve() -> None:
        barrier.wait()
        results.append(client.post(f"/api/missions/{started['id']}/approve").status_code)

    threads = [threading.Thread(target=approve) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == [200, 409]
    with client.stream("GET", f"/api/missions/{started['id']}/events") as response:
        events = _read_data_events(response.iter_lines())
    assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
    assert [event["state"] for event in events].count("proposal") == 1
    assert load_record(passing_repo, started["id"]).mission.state == "receipt"


# Rule 9: POST /api/missions/{id}/discard is the way out of a mission (S8, S9).


def test_discard_ends_a_mission_waiting_at_the_gate(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    started = _start(client, script_llm, until="receipt")
    worktree = Path(started["worktree"])
    assert worktree.is_dir(), started

    discarded = client.post(f"/api/missions/{started['id']}/discard")

    assert discarded.status_code == 200, discarded.text
    body = discarded.json()
    assert body["state"] == "discarded"
    assert body["stop_reason"] == "discarded"
    assert not worktree.exists()
    assert load_record(passing_repo, started["id"]).mission.state == "discarded"


def test_discard_closes_the_stream_of_the_mission(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    started = _start(client, script_llm, until="receipt")
    discarded = client.post(f"/api/missions/{started['id']}/discard")
    assert discarded.status_code == 200, discarded.text

    with client.stream("GET", f"/api/missions/{started['id']}/events") as response:
        events = _read_data_events(response.iter_lines())

    assert [event["state"] for event in events][-1] == "discarded"


def test_discard_needs_no_model_provider(
    passing_repo: Path, script_llm: Callable[..., None], no_llm: None
) -> None:
    client = _client(passing_repo)
    started = _start(client, script_llm, until="receipt")

    discarded = client.post(f"/api/missions/{started['id']}/discard")

    assert discarded.status_code == 200, discarded.text
    assert discarded.json()["state"] == "discarded"


def test_discard_refuses_an_unknown_id(passing_repo: Path) -> None:
    client = _client(passing_repo)

    assert client.post(f"/api/missions/{_UNKNOWN_ID}/discard").status_code == 404


def test_discard_refuses_an_already_terminal_mission(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    started = _start(client, script_llm, until="receipt")
    script_llm([REPLY_PROPOSAL_SAFE])
    assert client.post(f"/api/missions/{started['id']}/approve").status_code == 200

    refused = client.post(f"/api/missions/{started['id']}/discard")

    assert refused.status_code == 409, refused.text
    assert load_record(passing_repo, started["id"]).mission.state == "receipt"


def test_discard_refuses_an_id_that_escapes_the_repository(passing_repo: Path) -> None:
    client = _client(passing_repo)
    outside = passing_repo.parent / "outside"
    outside.mkdir()
    sentinel = outside / "sentinel.txt"
    sentinel.write_text("untouched", encoding="utf-8")
    worktrees = gitio.list_worktrees(passing_repo)

    for mission_id in ("../evil", "a/b", "a\\b", outside.as_posix()):
        assert client.post(f"/api/missions/{mission_id}/discard").status_code == 404

    assert sentinel.read_text(encoding="utf-8") == "untouched"
    assert gitio.list_worktrees(passing_repo) == worktrees


def test_an_approve_that_wins_the_gate_refuses_the_discard(
    passing_repo: Path, script_llm: Callable[..., None]
) -> None:
    client = _client(passing_repo)
    started = _start(client, script_llm, until="receipt")
    script_llm([REPLY_PROPOSAL_SAFE])
    worktree = Path(started["worktree"])
    results: dict[str, int] = {}

    def approve() -> None:
        results["approve"] = client.post(f"/api/missions/{started['id']}/approve").status_code

    def discard_while_approving() -> None:
        time.sleep(0.2)
        results["discard"] = client.post(f"/api/missions/{started['id']}/discard").status_code

    threads = [threading.Thread(target=approve), threading.Thread(target=discard_while_approving)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert results == {"approve": 200, "discard": 409}
    assert load_record(passing_repo, started["id"]).mission.state == "receipt"
    assert worktree.is_dir()
