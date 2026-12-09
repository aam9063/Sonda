"""Unit tests for the deterministic TypeScript and Angular rules (T6, S1).

Each rule gets one behavior-level test through the public interface
`find_typescript_claims`: observable claims, anchors and no-claim cases.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from sonda.models import Claim
from sonda.scan import FileInfo, ScanResult, StackDetection, capture_hash
from sonda.scan.rules.typescript_rules import find_typescript_claims

NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
HEAD = "f" * 40

ROUTES_TS = """\
import { Routes } from "@angular/router";

export const routes: Routes = [
  { path: "users", component: UsersComponent },
  { path: dynamic, component: Other },
  { path: "fake", component: "NotAComponent" },
];
"""

COMPONENT_TS = """\
import { Component } from "@angular/core";

@Component({
  selector: "app-users",
  standalone: true,
})
export class UsersComponent {
  readonly users = [];
}
"""

PLAIN_COMPONENT_TS = """\
import { Component, Directive } from "@angular/core";

@Component({ standalone: true })
export class PlainComponent {}

@Directive({ selector: "[appThing]" })
export class ThingDirective {}
"""

SERVICE_TS = """\
import { Injectable } from "@angular/core";

@Injectable({ providedIn: "root" })
export class UsersService {
  list() {
    return [];
  }
}
"""

ENTRY_FUNCTION_TS = """\
import { createServer } from "http";

export function main() {
  const server = createServer();
  server.listen(3000);
}

function internal() {
  createServer();
}
"""

ENTRY_ARROW_TS = """\
import { bootstrapApplication } from "@angular/platform-browser";
import { AppComponent } from "./app.component";

export const bootstrap = () => {
  bootstrapApplication(AppComponent);
};

export const quiet = () => {
  return 1;
};
"""

TWO_ENTRIES_TS = """\
export function first() {
  createServer();
}

export function second() {
  listen();
}
"""

NEGATIVE_TS = """\
function hidden() {
  createServer();
}

export function quiet() {
  return 1;
}
"""

SPEC_TS = """\
import { describe, it } from "vitest";

describe("users", () => {
  it("works", () => {});
});
"""


def write_file(repo: Path, relative: str, text: str) -> None:
    target = repo / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")


def scan_for(repo: Path, *relative: str) -> ScanResult:
    return ScanResult(
        repo_root=repo.as_posix(),
        head_commit=HEAD,
        stack=StackDetection(python=False, typescript=True, angular=True, manifests=[]),
        files=[FileInfo(path=path, language="typescript", generated=False) for path in relative],
    )


def claims_for(repo: Path, *sources: tuple[str, str]) -> list[Claim]:
    for relative, text in sources:
        write_file(repo, relative, text)
    scan = scan_for(repo, *(relative for relative, _ in sources))
    return find_typescript_claims(repo, scan, now=NOW)


def expected_id(rule_id: str, path: str, start_line: int, statement: str) -> str:
    seed = f"{rule_id}:{path}:{start_line}:{statement}"
    return "ts-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]


def test_route_rule_emits_one_claim_per_static_route(tmp_path: Path) -> None:
    claims = claims_for(tmp_path, ("routes.ts", ROUTES_TS))

    assert [(claim.statement, claim.anchors[0].start_line) for claim in claims] == [
        ('Angular route "users" renders UsersComponent', 4)
    ]
    assert claims[0].kind == "entry_point"
    assert claims[0].basis == "rule:ts:angular-route"


def test_route_claim_shape_is_deterministic_and_anchored(tmp_path: Path) -> None:
    claims = claims_for(tmp_path, ("routes.ts", ROUTES_TS))
    claim = claims[0]
    anchor = claim.anchors[0]

    assert claim.tag == "confirmed"
    assert claim.freshness == "fresh"
    assert claim.created_at == NOW
    assert claim.verified_at is None
    assert claim.id == expected_id("ts:angular-route", "routes.ts", 4, claim.statement)
    assert anchor.path == "routes.ts"
    assert anchor.start_line == 4
    assert anchor.end_line == 4
    assert anchor.commit == HEAD
    assert anchor.content_sha256 == capture_hash(tmp_path, "routes.ts", 4, 4)


def test_component_rule_names_selector_and_skips_non_components(tmp_path: Path) -> None:
    claims = claims_for(
        tmp_path,
        ("users.component.ts", COMPONENT_TS),
        ("plain.component.ts", PLAIN_COMPONENT_TS),
    )

    assert [claim.statement for claim in claims] == [
        "Angular component PlainComponent",
        'Angular component UsersComponent with selector "app-users"',
    ]
    first = claims[0]
    assert first.kind == "entry_point"
    assert first.basis == "rule:ts:angular-component"
    assert (first.anchors[0].start_line, first.anchors[0].end_line) == (3, 4)
    assert (claims[1].anchors[0].start_line, claims[1].anchors[0].end_line) == (3, 9)


def test_service_rule_emits_one_claim_per_injectable(tmp_path: Path) -> None:
    claims = claims_for(tmp_path, ("users.service.ts", SERVICE_TS))

    assert [claim.statement for claim in claims] == ["Angular injectable service UsersService"]
    assert claims[0].kind == "entry_point"
    assert claims[0].basis == "rule:ts:angular-service"
    assert (claims[0].anchors[0].start_line, claims[0].anchors[0].end_line) == (3, 8)


def test_entry_rule_emits_one_claim_per_exported_function(tmp_path: Path) -> None:
    claims = claims_for(tmp_path, ("server.ts", ENTRY_FUNCTION_TS))

    assert [claim.statement for claim in claims] == [
        'Entry point: exported function "main" references "createServer("'
    ]
    assert claims[0].kind == "entry_point"
    assert claims[0].basis == "rule:ts:exported-entry"
    assert (claims[0].anchors[0].start_line, claims[0].anchors[0].end_line) == (3, 6)


def test_entry_rule_one_claim_per_file_from_exported_arrow(tmp_path: Path) -> None:
    claims = claims_for(
        tmp_path,
        ("bootstrap.ts", ENTRY_ARROW_TS),
        ("two.ts", TWO_ENTRIES_TS),
    )

    assert [claim.statement for claim in claims] == [
        'Entry point: exported const arrow function "bootstrap" references "bootstrapApplication("',
        'Entry point: exported function "first" references "createServer("',
    ]
    assert claims[0].anchors[0].path == "bootstrap.ts"
    assert claims[0].anchors[0].start_line == 4
    assert claims[1].anchors[0].path == "two.ts"


def test_entry_rule_skips_unexported_and_triggerless_code(tmp_path: Path) -> None:
    claims = claims_for(tmp_path, ("negative.ts", NEGATIVE_TS))

    assert claims == []


def test_test_location_rule_anchors_first_hook(tmp_path: Path) -> None:
    claims = claims_for(
        tmp_path,
        ("users.spec.ts", SPEC_TS),
        ("plain.ts", "const describe = 1;\n"),
        ("empty.test.ts", "const value = 1;\n"),
    )

    assert [claim.statement for claim in claims] == ["Test location: first test case at line 3"]
    assert claims[0].kind == "test_location"
    assert claims[0].basis == "rule:ts:test-location"
    assert (claims[0].anchors[0].start_line, claims[0].anchors[0].end_line) == (3, 3)
    assert claims[0].anchors[0].path == "users.spec.ts"


def test_generated_and_unparsable_files_are_skipped(tmp_path: Path) -> None:
    write_file(tmp_path, "gen/generated.routes.ts", ROUTES_TS)
    write_file(tmp_path, "broken.ts", "const broken = [\n")
    write_file(tmp_path, "unlisted.ts", ROUTES_TS)
    scan = ScanResult(
        repo_root=tmp_path.as_posix(),
        head_commit=HEAD,
        stack=StackDetection(python=False, typescript=True, angular=True, manifests=[]),
        files=[
            FileInfo(path="gen/generated.routes.ts", language="typescript", generated=True),
            FileInfo(path="broken.ts", language="typescript", generated=False, parse_failed=True),
        ],
    )

    claims = find_typescript_claims(tmp_path, scan, now=NOW)

    assert claims == []


def test_no_patterns_means_no_claims_i8(tmp_path: Path) -> None:
    claims = claims_for(tmp_path, ("plain.ts", "export const value = 1;\n"))

    assert claims == []


def test_claims_are_sorted_by_path_then_start_line(tmp_path: Path) -> None:
    claims = claims_for(
        tmp_path,
        ("z.routes.ts", ROUTES_TS),
        ("a.component.ts", COMPONENT_TS),
    )

    keys = [(claim.anchors[0].path, claim.anchors[0].start_line) for claim in claims]
    assert keys == sorted(keys)
    assert keys[0][0] == "a.component.ts"
