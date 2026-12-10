"""Deterministic secret redaction (I-7).

Two surfaces need the same rules: the excerpt of a recorded `Run` and anything
built for an LLM request. Both share this one implementation, next to
`hash_lines`, so the two surfaces can never drift apart.

The patterns are deliberately literal and deterministic. Nothing here asks a
model what looks like a secret, because a wrong answer leaks.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

__all__ = ["REDACTION_PATTERNS", "is_secret_path", "redact"]

_PRIVATE_KEY = re.compile(
    r"-----BEGIN[ A-Z]*PRIVATE KEY-----.*?-----END[ A-Z]*PRIVATE KEY-----",
    re.DOTALL,
)
_DATABASE_URL = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|amqp|mssql)"
    r"://[^:\s/@]+:[^@\s]+@\S*",
    re.IGNORECASE,
)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}")
_AWS_ACCESS_KEY = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_GITHUB_TOKEN = re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}")
_GITHUB_PAT = re.compile(r"\bgithub_pat_[A-Za-z0-9_]{16,}")
_OPENAI_KEY = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")
_SLACK_TOKEN = re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")
_ASSIGNMENT = re.compile(
    r"(?im)\b([A-Za-z0-9_]*(?:api[_-]?key|secret|token|passw(?:or)?d|pwd|credential)"
    r"[A-Za-z0-9_]*)\s*([:=]\s*)(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s,;]+)"
)

REDACTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "private-key": _PRIVATE_KEY,
    "database-url": _DATABASE_URL,
    "bearer": _BEARER,
    "jwt": _JWT,
    "aws-access-key": _AWS_ACCESS_KEY,
    "github-token": _GITHUB_TOKEN,
    "github-pat": _GITHUB_PAT,
    "openai-key": _OPENAI_KEY,
    "slack-token": _SLACK_TOKEN,
    "generic-assignment": _ASSIGNMENT,
}
"""Pattern name to regex, in the order they are applied."""

_SECRET_FILE_NAMES = frozenset({"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"})
_SECRET_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"})
_ENV_PREFIX = ".env"


def redact(text: str) -> str:
    """Return ``text`` with every recognized secret replaced by a named marker.

    The marker keeps the kind of secret, so a reader knows what was removed
    without seeing it. Text without secrets comes back byte for byte.
    """
    if not text:
        return text
    redacted = text
    for name, pattern in REDACTION_PATTERNS.items():
        marker = f"[redacted:{name}]"
        if name == "generic-assignment":
            redacted = pattern.sub(
                lambda match, kept=marker: f"{match.group(1)}{match.group(2)}{kept}",
                redacted,
            )
        else:
            redacted = pattern.sub(marker, redacted)
    return redacted


def is_secret_path(relative_path: str) -> bool:
    """Return whether a repository-relative path names a file of secrets.

    Matching is by base name only: a `.env` in any directory, a private key
    name, or a key store suffix. It never reads the file.
    """
    name = PurePosixPath(relative_path.replace("\\", "/")).name
    if name.startswith(_ENV_PREFIX):
        return True
    if name in _SECRET_FILE_NAMES:
        return True
    return PurePosixPath(name).suffix in _SECRET_SUFFIXES
