"""What breaks if this node changes: direct and indirect dependents, co-change, covering tests.

The report is data for the CLI, the API and the impact wave in the UI. This module never
confirms anything and never writes to the ledger: it reads the map the graph already built.
"""

from __future__ import annotations

from collections import deque

from pydantic import BaseModel, Field

from sonda.graph import RepositoryMap

__all__ = ["CoChangePartner", "ImpactNode", "ImpactReport", "impact_of"]


class ImpactNode(BaseModel):
    """One node the target reaches, with the tests that cover it."""

    id: str
    ring: int
    distance: int
    covering_tests: list[str] = Field(default_factory=list[str])

    @property
    def covered(self) -> bool:
        return bool(self.covering_tests)


class CoChangePartner(BaseModel):
    """A file that historically changes together with the target."""

    id: str
    count: int


class ImpactReport(BaseModel):
    """The blast radius of one node, grouped the way the wave draws it."""

    target: str
    direct: list[ImpactNode] = Field(default_factory=list[ImpactNode])
    indirect: list[ImpactNode] = Field(default_factory=list[ImpactNode])
    cochange: list[CoChangePartner] = Field(default_factory=list[CoChangePartner])
    ring_counts: dict[str, int] = Field(default_factory=dict[str, int])
    reason: str = ""

    @property
    def uncovered(self) -> list[str]:
        """Touched nodes with no covering test, which is the actionable part."""
        return sorted(node.id for node in [*self.direct, *self.indirect] if not node.covering_tests)


def impact_of(map: RepositoryMap, target: str) -> ImpactReport:
    """Report what depends on ``target`` directly, transitively and by co-change."""
    rings = {node.id: node.ring for node in map.nodes}
    if target not in rings:
        return ImpactReport(target=target, reason=f"unknown node: {target}")

    importers: dict[str, set[str]] = {}
    covered_by: dict[str, set[str]] = {}
    cochange: dict[str, int] = {}
    for edge in map.edges:
        if edge.kind == "import":
            importers.setdefault(edge.dst, set()).add(edge.src)
        elif edge.kind == "covers":
            covered_by.setdefault(edge.dst, set()).add(edge.src)
        elif edge.kind == "cochange":
            partner = edge.dst if edge.src == target else edge.src
            if edge.src == target or edge.dst == target:
                cochange[partner] = max(cochange.get(partner, 0), int(edge.weight))

    distances: dict[str, int] = {}
    queue: deque[str] = deque([target])
    seen = {target}
    while queue:
        current = queue.popleft()
        for dependent in sorted(importers.get(current, set())):
            if dependent in seen:
                continue
            seen.add(dependent)
            distances[dependent] = distances.get(current, 0) + 1
            queue.append(dependent)

    def node_of(identifier: str, distance: int) -> ImpactNode:
        return ImpactNode(
            id=identifier,
            ring=rings.get(identifier, 4),
            distance=distance,
            covering_tests=sorted(covered_by.get(identifier, set())),
        )

    direct = sorted(
        (node_of(item, 1) for item, distance in distances.items() if distance == 1),
        key=lambda node: node.id,
    )
    indirect = sorted(
        (node_of(item, distance) for item, distance in distances.items() if distance > 1),
        key=lambda node: (node.distance, node.id),
    )
    partners = sorted(
        (CoChangePartner(id=item, count=count) for item, count in cochange.items() if count > 0),
        key=lambda partner: (-partner.count, partner.id),
    )
    return ImpactReport(
        target=target,
        direct=direct,
        indirect=indirect,
        cochange=partners,
        ring_counts={
            "cochange": len(partners),
            "direct": len(direct),
            "indirect": len(indirect),
        },
    )
