"""Failures a command reports as one clear line on stderr, without a traceback."""

from __future__ import annotations

__all__ = ["CliError"]


class CliError(RuntimeError):
    """A command failed for a reason worth reporting: exit code 1, one message."""
