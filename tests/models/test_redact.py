"""I-7 redaction: secrets never leave the machine, and never reach the ledger raw."""

from __future__ import annotations

import pytest

from sonda.models.redact import is_secret_path, redact

SECRETS: dict[str, str] = {
    "aws-access-key": "AKIAIOSFODNN7EXAMPLE",
    "github-token": "ghp_0123456789abcdefghijklmnopqrstuvwxyz",
    "github-pat": "github_pat_11ABCDEFG0123456789_abcdefghijklmnop",
    "openai-key": "sk-proj-0123456789abcdefghijklmnop",
    "slack-token": "xoxb-" + "-0123456789-" + "abcdefghijklmn",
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


def test_a_quoted_value_with_spaces_is_redacted_whole() -> None:
    text = 'PASSWORD="correct horse battery staple"\n'

    redacted = redact(text)

    assert "battery" not in redacted
    assert "staple" not in redacted
    assert "[redacted:generic-assignment]" in redacted


def test_a_password_containing_an_at_sign_is_redacted_whole() -> None:
    text = "postgresql://app:p@ssw0rd!@db.internal:5432/app\n"

    redacted = redact(text)

    assert "p@ssw0rd!" not in redacted
    assert "db.internal" not in redacted
    assert "[redacted:database-url]" in redacted


def test_a_bearer_token_keeps_its_own_marker() -> None:
    token = SECRETS["jwt"]

    redacted = redact(f"Authorization: Bearer {token}")

    assert token not in redacted
    assert "[redacted:bearer]" in redacted


def test_a_large_output_is_redacted_without_being_truncated() -> None:
    text = ("clean line\n" * 50_000) + SECRETS["aws-access-key"]

    redacted = redact(text)

    assert redacted.startswith("clean line\n")
    assert SECRETS["aws-access-key"] not in redacted


def test_the_assignment_separator_is_preserved() -> None:
    redacted = redact("password: hunter2\n")

    assert "hunter2" not in redacted
    assert redacted.startswith("password: [redacted:generic-assignment]")


def test_a_named_marker_is_never_overwritten_by_a_later_pattern() -> None:
    token = SECRETS["github-token"]

    redacted = redact(f"token: {token}")

    assert token not in redacted
    assert "[redacted:github-token]" in redacted
    assert "[redacted:generic-assignment]" not in redacted


@pytest.mark.parametrize("text", ["KEY=wJalrXUtnFEMI/K7MDENG", "ENCRYPTION_KEY=0f1e2d3c"])
def test_a_key_named_assignment_is_redacted(text: str) -> None:
    assert redact(text) == text.split("=", 1)[0] + "=[redacted:generic-assignment]"


def test_a_bare_stripe_key_is_redacted() -> None:
    key = "sk_" + "live_" + "51H8xYzAbCdEfGhIjKlMnOpQrStUv"
    assert key not in redact(f"charged with {key}")


def test_a_bare_google_api_key_is_redacted() -> None:
    key = "AIzaSyD-9tJkeKsFBREIQh0ZRnKLZshtHlthPmE"
    assert key not in redact(f"key: {key}")


def test_a_url_password_without_a_username_is_redacted() -> None:
    assert "hunter2" not in redact("postgres://:hunter2@db.internal:5432/app")


def test_a_private_key_block_cut_before_its_end_is_redacted() -> None:
    body = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG9vYg=="
    assert "b3BlbnNza" not in redact(body)


def test_a_bearer_token_split_across_lines_is_redacted() -> None:
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
    redacted = redact(f"Authorization: Bearer {jwt[:10]}\n{jwt[10:]}")
    assert jwt[:10] not in redacted
    assert jwt[10:] not in redacted


def test_an_assertion_comparison_does_not_leak_the_password() -> None:
    assert '"hunter2"' not in redact('assert user.password == "hunter2"')


def test_a_name_that_merely_contains_a_keyword_is_not_a_secret_name() -> None:
    text = 'token_type = "Bearer"'

    assert redact(text) == text


def test_a_token_wrapped_across_lines_is_fully_redacted() -> None:
    """A token split by a line break must not leave its continuation raw (I-7)."""
    wrapped_github = "token: ghp_0123456789abcdef\nghijklmnopqrstuvwxyz"
    assert "ghijklmnopqrstuvwxyz" not in redact(wrapped_github)
    assert "[redacted:github-token]" in redact(wrapped_github)


def test_a_key_wrapped_across_lines_is_fully_redacted() -> None:
    wrapped = "sk-proj-0123456789ab\ncdefghijklmnop"
    assert "cdefghijklmnop" not in redact(wrapped)
    assert "[redacted:openai-key]" in redact(wrapped)


def test_a_jwt_wrapped_across_lines_is_fully_redacted() -> None:
    wrapped = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0\n"
        ".dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
    )
    assert "dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U" not in redact(wrapped)
    assert "[redacted:jwt]" in redact(wrapped)


def test_an_ordinary_line_break_is_not_redacted() -> None:
    assert redact("first line\nsecond line") == "first line\nsecond line"


def test_a_token_wrapped_with_crlf_is_fully_redacted() -> None:
    """Windows-style wrapped tokens use the same redaction (R3-002)."""
    wrapped = "token: ghp_0123456789abcdef\r\nghijklmnopqrstuvwxyz"
    assert "ghijklmnopqrstuvwxyz" not in redact(wrapped)
    assert "[redacted:github-token]" in redact(wrapped)


def test_a_token_followed_by_a_short_code_keeps_the_next_line() -> None:
    """A line that is not entirely the token's alphabet is not swallowed."""
    redacted = redact("ghp_0123456789abcdefghijklmn\n200 OK")
    assert "200 OK" in redacted
    assert "[redacted:github-token]" in redacted


def test_a_token_split_right_after_the_prefix_is_a_known_residual() -> None:
    """A token broken before any 16-char run is a documented blind spot.

    The pattern needs at least 16 characters before the break to recognize the
    token, so a split immediately after the prefix leaves both fragments raw.
    This test pins the current behavior so a future fix flips it deliberately,
    not accidentally.
    """
    split_at_prefix = "ghp_\n0123456789abcdef"
    assert "0123456789abcdef" in redact(split_at_prefix)
