"""Property tests for hash_lines: line-range hashing is local and deterministic."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from hypothesis.strategies import DrawFn, composite

from sonda.models import hash_lines

LINE = st.text(
    alphabet=st.characters(min_codepoint=32, blacklist_categories=("Cs",)),
    min_size=1,
    max_size=20,
)


@composite
def line_range(draw: DrawFn) -> tuple[list[str], int, int]:
    lines = draw(st.lists(LINE, min_size=2, max_size=10))
    start = draw(st.integers(1, len(lines)))
    end = draw(st.integers(start, len(lines)))
    return lines, start, end


def mutate(lines: list[str], index: int) -> list[str]:
    mutated = list(lines)
    mutated[index] = mutated[index] + "!"
    return mutated


@given(case=line_range())
def test_same_lines_always_produce_the_same_hash(case: tuple[list[str], int, int]) -> None:
    lines, start, end = case
    text = "\n".join(lines)
    assert hash_lines(text, start, end) == hash_lines(text, start, end)


@given(case=line_range())
def test_a_changed_line_inside_the_range_changes_the_hash(
    case: tuple[list[str], int, int],
) -> None:
    lines, start, end = case
    text = "\n".join(lines)
    changed = "\n".join(mutate(lines, start - 1))
    assert hash_lines(changed, start, end) != hash_lines(text, start, end)


@given(case=line_range())
def test_a_subrange_is_independent_of_lines_outside_it(
    case: tuple[list[str], int, int],
) -> None:
    lines, start, end = case
    outside = [index for index in range(len(lines)) if not (start - 1 <= index <= end - 1)]
    if not outside:
        return
    text = "\n".join(lines)
    changed = "\n".join(mutate(lines, outside[0]))
    assert hash_lines(changed, start, end) == hash_lines(text, start, end)
