"""Model access for explanations, characterisation tests and proposals.

Three rules shape this module:

- Everything that leaves is redacted first (I-7). The redaction happens here, in
  the one place that builds a request, so no caller can forget it.
- Model output is never evidence. A response comes back tagged `inferred`, and
  the tag is frozen: it cannot be promoted to `confirmed` by a caller (I-1).
- A response must satisfy a pydantic schema or it is refused. Nothing is
  guessed from prose.

This module deliberately does not import the ledger: model output reaches
evidence only through orchestration, which writes it with an `llm:` basis.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import TYPE_CHECKING, Literal, Protocol
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict

from sonda.models.redact import redact

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "FakeProvider",
    "LlmClient",
    "LlmError",
    "LlmRequest",
    "LlmResponse",
    "LlmUnavailableError",
    "OpenAiCompatibleProvider",
    "Provider",
    "provider_from_environment",
]

_EXCERPT_LIMIT = 1_000
_REDACT_WINDOW = 16_000
_DEFAULT_TIMEOUT_S = 60.0
_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)

PROVIDER_VARIABLE = "SONDA_LLM_PROVIDER"
API_KEY_VARIABLE = "SONDA_LLM_API_KEY"
BASE_URL_VARIABLE = "SONDA_LLM_BASE_URL"
MODEL_VARIABLE = "SONDA_LLM_MODEL"
_FAKE_REPLIES_VARIABLE = "SONDA_LLM_FAKE_REPLIES"
_DEFAULT_BASE_URL = "https://api.openai.com/v1"
_DEFAULT_MODEL = "gpt-4o-mini"


class LlmError(RuntimeError):
    """The model did not produce a usable answer, or the call failed."""


class LlmUnavailableError(LlmError):
    """No usable provider is configured, so nothing may be sent."""


class LlmRequest(BaseModel):
    """One prompt as a provider receives it, already redacted."""

    model_config = ConfigDict(frozen=True)

    model: str
    prompt: str


class LlmResponse[Schema: BaseModel](BaseModel):
    """A validated model answer and the evidence of the call that produced it.

    ``tag`` is fixed at construction: model output is `inferred` and nothing in
    this module can change that (I-1).
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    call_id: str
    tag: Literal["inferred"] = "inferred"
    value: Schema
    request_excerpt: str
    response_excerpt: str
    duration_ms: int
    provider: str


class Provider(Protocol):
    """A chat completion backend."""

    def complete(self, request: LlmRequest) -> str:
        """Return the raw text answer to ``request``."""
        ...


class FakeProvider:
    """Scripted provider that records every request it receives.

    Tests use it to assert what would have left the machine without talking to
    any network, which is how I-7 is checked for real.
    """

    def __init__(self, replies: Sequence[str]) -> None:
        self._replies = list(replies)
        self.requests: list[LlmRequest] = []

    @property
    def name(self) -> str:
        """Identifier of this provider in recorded evidence."""
        return "fake"

    def complete(self, request: LlmRequest) -> str:
        self.requests.append(request)
        if not self._replies:
            message = "the fake provider has no reply left to return"
            raise LlmError(message)
        return self._replies.pop(0)


class OpenAiCompatibleProvider:
    """A provider speaking the OpenAI chat completions format."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = _DEFAULT_BASE_URL,
        model: str = _DEFAULT_MODEL,
        timeout_s: float = _DEFAULT_TIMEOUT_S,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_s = timeout_s

    @property
    def name(self) -> str:
        """Identifier of this provider in recorded evidence."""
        return "openai-compatible"

    def complete(self, request: LlmRequest) -> str:
        payload = {
            "model": request.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "temperature": 0,
        }
        try:
            response = httpx.post(
                f"{self._base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout_s,
            )
        except httpx.HTTPError as error:
            raise LlmError(f"the model provider could not be reached: {error}") from error
        if response.status_code != 200:
            raise LlmError(
                f"the model provider answered {response.status_code}: {response.text[:200]}"
            )
        try:
            body = response.json()
            return str(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise LlmError(f"the model provider sent an unexpected body: {error}") from error


class LlmClient:
    """Bounded access to one provider, with redaction and schema validation."""

    def __init__(self, *, provider: Provider, model: str) -> None:
        self._provider = provider
        self._model = model

    @property
    def provider_name(self) -> str:
        """Identifier of the provider, for recorded evidence."""
        return getattr(self._provider, "name", type(self._provider).__name__)

    def complete_structured[Schema: BaseModel](
        self, prompt: str, schema: type[Schema]
    ) -> LlmResponse[Schema]:
        """Send ``prompt`` redacted and return the answer validated against ``schema``."""
        if not prompt.strip():
            message = "refusing to send an empty prompt to the model"
            raise LlmError(message)
        request = LlmRequest(model=self._model, prompt=redact(prompt)[:_REDACT_WINDOW])
        monotonic = time.monotonic()
        raw = self._provider.complete(request)
        duration_ms = int((time.monotonic() - monotonic) * 1_000)
        value = _validated(raw, schema)
        return LlmResponse(
            call_id=uuid4().hex,
            tag="inferred",
            value=value,
            request_excerpt=request.prompt[:_EXCERPT_LIMIT],
            response_excerpt=redact(raw)[:_EXCERPT_LIMIT],
            duration_ms=duration_ms,
            provider=self.provider_name,
        )


def _validated[Schema: BaseModel](raw: str, schema: type[Schema]) -> Schema:
    block = _JSON_BLOCK.search(raw)
    if block is None:
        message = f"the model did not answer with json: {raw[:200]!r}"
        raise LlmError(message)
    try:
        payload = json.loads(block.group(0))
    except json.JSONDecodeError as error:
        message = f"the model answer is not valid json: {error}"
        raise LlmError(message) from error
    try:
        return schema.model_validate(payload)
    except ValueError as error:
        message = f"the model answer does not match the schema {schema.__name__}: {error}"
        raise LlmError(message) from error


def provider_from_environment() -> Provider:
    """Build the provider named by `SONDA_LLM_PROVIDER`.

    With no provider configured the client refuses instead of guessing: a
    missing variable is not a reason to try a default endpoint with someone's
    code in the prompt.
    """
    name = os.environ.get(PROVIDER_VARIABLE, "").strip().lower()
    if not name:
        message = f"no llm provider configured: set {PROVIDER_VARIABLE} to use the model"
        raise LlmUnavailableError(message)
    if name == "fake":
        scripted = os.environ.get(_FAKE_REPLIES_VARIABLE, "")
        replies = [item for item in scripted.split("\x1f") if item] if scripted else []
        return FakeProvider(replies=replies)
    if name in {"openai", "openai-compatible"}:
        api_key = os.environ.get(API_KEY_VARIABLE, "").strip()
        if not api_key:
            message = f"{API_KEY_VARIABLE} is not set, so the openai provider cannot be used"
            raise LlmUnavailableError(message)
        return OpenAiCompatibleProvider(
            api_key=api_key,
            base_url=os.environ.get(BASE_URL_VARIABLE, _DEFAULT_BASE_URL),
            model=os.environ.get(MODEL_VARIABLE, _DEFAULT_MODEL),
        )
    message = f"unknown llm provider {name!r}: set {PROVIDER_VARIABLE} to fake or openai"
    raise LlmUnavailableError(message)
