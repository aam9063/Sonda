"""I-7 redaction: secrets never leave the machine, and never reach the ledger raw."""

from __future__ import annotations

import pytest

from sonda.models.redact import is_secret_path, redact

SECRETS: dict[str, str] = {
    "aws-access-key": "AKIAIOSFODNN7EXAMPLE",
    "github-token": "ghp_0123456789abcdefghijklmnopqrstuvwxyz",
    "github-pat": "github_pat_11ABCDEFG0123456789_abcdefghijklmnop",
    "openai-key": "sk-proj-0123456789abcdefghijklmnop",
    "slack-token": "xoxb-" "-0123456789-" "abcdefghijklmn",
    "private-key": (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEowIBAAKCAQEA1234567890abcdef\n"
        "-----END RSA PRIVATE KEY-----"
    ),
    "jwt": (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
        ".eyJzdWIiOiIxMjM0NTY3ODkwIn0"
        ".dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
    ),
    "database-url": "postgresql://sonda:hunter2@db.internal:5432/app",
    "generic-assignment": "API_KEY=super-secret-value-123",
    "bearer": "Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456",
}


@pytest.mark.parametrize(("pattern", "secret"), sorted(SECRETS.items()))
def test_each_secret_pattern_is_removed_from_the_text(pattern: str, secret: str) -> None:
    redacted = redact(f"line before\n{secret}\nline after")

    assert secret not in redacted
    assert pattern in redacted.lower()
    assert "line before" in redacted
    assert "line after" in redacted


def test_text_without_secrets_is_returned_unchanged() -> None:
    clean = "def test_ok() -> None:\n    assert True\n\n3 passed in 0.12s\n"

    assert redact(clean) == clean


def test_redaction_is_idempotent() -> None:
    once = redact(SECRETS["github-token"])

    assert redact(once) == once


def test_an_empty_text_stays_empty() -> None:
    assert redact("") == ""


def test_a_secret_repeated_many_times_is_redacted_every_time() -> None:
    secret = SECRETS["aws-access-key"]

    redacted = redact(" ".join([secret] * 5))

    assert secret not in redacted
    assert redacted.count("[redacted:aws-access-key]") == 5


@pytest.mark.parametrize(
    "relative",
    [".env", ".env.local", ".env.production", "secrets.pem", "id_rsa", "server.key", "cert.p12"],
)
def test_secret_paths_are_recognized(relative: str) -> None:
    assert is_secret_path(relative) is True


@pytest.mark.parametrize(
    "relative",
    ["env.ts", "src/environment.py", "README.md", "src/settings/env.local.ts", "keyboard.py"],
)
def test_ordinary_paths_are_not_secret_paths(relative: str) -> None:
    assert is_secret_path(relative) is False


def test_a_dotenv_path_in_a_subdirectory_is_a_secret_path() -> None:
    assert is_secret_path("app/config/.env.staging") is True
