"""I-7 and I-1 for the model client: nothing leaves unredacted, nothing is confirmed."""

from __future__ import annotations

from typing import Literal

import pytest
from pydantic import BaseModel

from sonda.llm import (
    FakeProvider,
    LlmClient,
    LlmError,
    LlmUnavailableError,
    provider_from_environment,
)


class CharacterisationTest(BaseModel):
    """A minimal schema, the shape a mission asks the model for."""

    name: str
    body: str
    kind: Literal["characterisation"] = "characterisation"


def _client(provider: FakeProvider) -> LlmClient:
    return LlmClient(provider=provider, model="fake-1")


def test_a_valid_response_comes_back_typed_and_always_inferred() -> None:
    provider = FakeProvider(
        replies=['{"name": "test_total", "body": "def test_total() -> None:\\n    pass\\n"}']
    )

    response = _client(provider).complete_structured(
        "write a characterisation test for total.py", CharacterisationTest
    )

    assert isinstance(response.value, CharacterisationTest)
    assert response.value.name == "test_total"
    assert response.tag == "inferred"
    assert response.call_id


def test_the_tag_cannot_be_changed_to_confirmed() -> None:
    provider = FakeProvider(replies=['{"name": "t", "body": "b", "kind": "characterisation"}'])

    response = _client(provider).complete_structured("intent", CharacterisationTest)

    with pytest.raises(Exception):  # noqa: B017  # pydantic refuses a frozen field
        response.tag = "confirmed"  # type: ignore[misc]  # pydantic refuses a frozen field
    assert response.tag == "inferred"


def test_a_secret_in_the_prompt_never_reaches_the_provider() -> None:
    token = "ghp_0123456789abcdefghijklmnopqrstuvwxyz"  # noqa: S105  # a fixture secret
    provider = FakeProvider(replies=['{"name": "t", "body": "b"}'])

    _client(provider).complete_structured(f"explain this token: {token}", CharacterisationTest)

    sent = provider.requests[0].prompt
    assert token not in sent
    assert "[redacted:github-token]" in sent


def test_the_recorded_request_excerpt_is_redacted() -> None:
    token = "sk-proj-0123456789abcdefghijklmnop"  # noqa: S105  # a fixture secret
    provider = FakeProvider(replies=['{"name": "t", "body": "b"}'])

    response = _client(provider).complete_structured(f"use {token}", CharacterisationTest)

    assert token not in response.request_excerpt
    assert response.request_excerpt


def test_a_response_that_is_not_json_is_refused() -> None:
    provider = FakeProvider(replies=["I think you should add a test. Good luck!"])

    with pytest.raises(LlmError, match="json"):
        _client(provider).complete_structured("intent", CharacterisationTest)


def test_a_response_that_breaks_the_schema_is_refused() -> None:
    provider = FakeProvider(replies=['{"name": "t"}'])

    with pytest.raises(LlmError, match="schema"):
        _client(provider).complete_structured("intent", CharacterisationTest)


def test_each_call_gets_its_own_id() -> None:
    provider = FakeProvider(replies=['{"name": "a", "body": "b"}', '{"name": "c", "body": "d"}'])
    client = _client(provider)

    first = client.complete_structured("one", CharacterisationTest)
    second = client.complete_structured("two", CharacterisationTest)

    assert first.call_id != second.call_id


def test_the_provider_records_every_request_it_received() -> None:
    provider = FakeProvider(replies=['{"name": "a", "body": "b"}'])

    _client(provider).complete_structured("only request", CharacterisationTest)

    assert [request.prompt for request in provider.requests] == [
        "only request",
    ]


def test_the_fake_provider_has_no_reply_left_when_the_script_runs_out() -> None:
    provider = FakeProvider(replies=[])

    with pytest.raises(LlmError, match="reply"):
        _client(provider).complete_structured("intent", CharacterisationTest)


def test_the_fake_provider_is_selected_by_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SONDA_LLM_PROVIDER", "fake")

    provider = provider_from_environment()

    assert isinstance(provider, FakeProvider)


def test_without_a_provider_the_client_refuses_rather_than_guessing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SONDA_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("SONDA_LLM_API_KEY", raising=False)

    with pytest.raises(LlmUnavailableError, match="provider"):
        provider_from_environment()


def test_an_openai_provider_without_a_key_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SONDA_LLM_PROVIDER", "openai")
    monkeypatch.delenv("SONDA_LLM_API_KEY", raising=False)

    with pytest.raises(LlmUnavailableError, match="SONDA_LLM_API_KEY"):
        provider_from_environment()
