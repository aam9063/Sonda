"""Unit tests for the line-range hashing helper."""

from __future__ import annotations

import hashlib

import pytest

from sonda.models import hash_lines


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_hash_covers_the_selected_lines() -> None:
    text = "alpha\nbeta\ngamma\n"
    assert hash_lines(text, 2, 3) == digest("beta\ngamma\n")


def test_hash_of_a_single_line() -> None:
    text = "alpha\nbeta\ngamma\n"
    assert hash_lines(text, 1, 1) == digest("alpha\n")


def test_full_range_hashes_the_whole_text() -> None:
    text = "alpha\nbeta\n"
    assert hash_lines(text, 1, 3) == digest("alpha\nbeta\n")


def test_last_line_may_end_without_a_newline() -> None:
    text = "alpha\nbeta"
    assert hash_lines(text, 1, 2) == digest("alpha\nbeta")


def test_out_of_range_or_inverted_ranges_are_rejected() -> None:
    with pytest.raises(ValueError, match="line range"):
        hash_lines("one", 1, 2)
    with pytest.raises(ValueError, match="line range"):
        hash_lines("one\ntwo", 0, 1)
    with pytest.raises(ValueError, match="line range"):
        hash_lines("one\ntwo", 2, 1)
