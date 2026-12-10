"""Impact of a node: direct and indirect dependents, co-change and covering tests."""

from __future__ import annotations

from sonda.graph import RepositoryMap
from sonda.impact import ImpactReport, impact_of
from sonda.models import Edge, Node


def build_map(nodes: list[str], edges: list[tuple[str, str, str, float]]) -> RepositoryMap:
    return RepositoryMap(
        root="/repo",
        head_commit="0" * 40,
        nodes=[Node(id=path, path=path, lang="python", ring=2) for path in nodes],
        edges=[
            Edge(src=src, dst=dst, kind=kind, weight=weight)  # type: ignore[arg-type]
            for src, dst, kind, weight in edges
        ],
    )


def test_direct_and_indirect_dependents_carry_their_distance() -> None:
    repository = build_map(
        ["app/repositories/user_repository.py", "app/services/user_service.py", "app/api/users.py"],
        [
            ("app/services/user_service.py", "app/repositories/user_repository.py", "import", 1.0),
            ("app/api/users.py", "app/services/user_service.py", "import", 1.0),
        ],
    )

    report = impact_of(repository, "app/repositories/user_repository.py")

    assert [node.id for node in report.direct] == ["app/services/user_service.py"]
    assert [(node.id, node.distance) for node in report.indirect] == [("app/api/users.py", 2)]
    assert report.ring_counts == {"direct": 1, "indirect": 1, "cochange": 0}


def test_covering_tests_are_listed_and_absence_is_visible() -> None:
    repository = build_map(
        ["app/main.py", "app/other.py", "tests/test_main.py"],
        [
            ("tests/test_main.py", "app/main.py", "covers", 1.0),
            ("app/other.py", "app/main.py", "import", 1.0),
        ],
    )

    report = impact_of(repository, "app/main.py")

    dependent = next(node for node in report.direct if node.id == "app/other.py")
    assert dependent.covering_tests == []
    assert report.uncovered == ["app/other.py"]


def test_cochange_partners_are_sorted_by_count() -> None:
    repository = build_map(
        ["app/a.py", "app/b.py", "app/c.py"],
        [
            ("app/a.py", "app/b.py", "cochange", 3.0),
            ("app/a.py", "app/c.py", "cochange", 5.0),
        ],
    )

    report = impact_of(repository, "app/a.py")

    assert [(partner.id, partner.count) for partner in report.cochange] == [
        ("app/c.py", 5),
        ("app/b.py", 3),
    ]


def test_an_unknown_target_reports_a_reason_instead_of_raising() -> None:
    report = impact_of(build_map(["app/a.py"], []), "app/nope.py")

    assert isinstance(report, ImpactReport)
    assert report.reason == "unknown node: app/nope.py"
    assert report.direct == []
