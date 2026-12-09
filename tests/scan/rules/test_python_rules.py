"""Unit tests for the deterministic Python rules: one RED case per requested rule."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from sonda.scan import FileInfo, ScanResult, StackDetection, capture_hash
from sonda.scan.rules.python_rules import find_python_claims

NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
HEAD_COMMIT = "a" * 40


def make_scan(
    tmp_path: Path,
    files: dict[str, str],
    *,
    generated: frozenset[str] = frozenset(),
    parse_failed: frozenset[str] = frozenset(),
) -> tuple[Path, ScanResult]:
    """Write the given sources and build a ScanResult describing them."""
    repo = tmp_path / "repo"
    for relative, content in files.items():
        target = repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    infos = [
        FileInfo(
            path=relative,
            language="python",
            generated=relative in generated,
            parse_failed=relative in parse_failed,
        )
        for relative in sorted(files)
    ]
    scan = ScanResult(
        repo_root=repo.as_posix(),
        head_commit=HEAD_COMMIT,
        stack=StackDetection(python=True, typescript=False, angular=False),
        files=infos,
    )
    return repo, scan


def line_of(source: str, needle: str) -> int:
    """Return the 1-based index of the first line containing ``needle``."""
    for number, line in enumerate(source.splitlines(), start=1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} not found in source")


FASTAPI_USERS = """\
from fastapi import APIRouter

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/", response_model=list[dict[str, str]])
def list_users() -> list[dict[str, str]]:
    return []


@router.post("/", status_code=201)
def create_user() -> dict[str, str]:
    return {"created": "true"}
"""


def test_fastapi_route_emits_confirmed_claims_with_prefix(tmp_path: Path) -> None:
    repo, scan = make_scan(tmp_path, {"app/api/users.py": FASTAPI_USERS})

    claims = find_python_claims(repo, scan, now=NOW)

    assert [(claim.statement, claim.kind) for claim in claims] == [
        ("FastAPI route GET /users/", "entry_point"),
        ("FastAPI route POST /users/", "entry_point"),
    ]
    first = claims[0]
    assert first.tag == "confirmed"
    assert first.basis == "rule:py:fastapi-route"
    assert first.freshness == "fresh"
    assert first.created_at == NOW
    assert first.id.startswith("py-")
    assert len(first.id) == len("py-") + 16
    anchor = first.anchors[0]
    get_decorator = line_of(FASTAPI_USERS, "@router.get")
    assert (anchor.start_line, anchor.end_line) == (get_decorator, get_decorator + 2)
    assert anchor.path == "app/api/users.py"
    assert anchor.commit == HEAD_COMMIT
    assert anchor.content_sha256 == capture_hash(
        repo, "app/api/users.py", anchor.start_line, anchor.end_line
    )


FLASK_APP = """\
from flask import Flask

app = Flask(__name__)


@app.route("/ping", methods=["POST", "GET"])
def ping() -> str:
    return "pong"


@app.get("/status")
def status() -> str:
    return "ok"
"""

FLASK_BLUEPRINT = """\
from flask import Blueprint

bp = Blueprint("legacy", __name__)


@bp.route("/legacy/ping")
def ping() -> dict[str, str]:
    return {"pong": "true"}
"""


def test_flask_route_uses_methods_list_and_defaults_to_get(tmp_path: Path) -> None:
    repo, scan = make_scan(tmp_path, {"app/web.py": FLASK_APP, "app/legacy.py": FLASK_BLUEPRINT})

    claims = find_python_claims(repo, scan, now=NOW)

    assert [(claim.statement, claim.basis) for claim in claims] == [
        ("Flask route GET /legacy/ping", "rule:py:flask-route"),
        ("Flask route GET /ping", "rule:py:flask-route"),
        ("Flask route POST /ping", "rule:py:flask-route"),
        ("Flask route GET /status", "rule:py:flask-route"),
    ]


DJANGO_URLS = """\
from django.urls import include, path, re_path

from app import views

urlpatterns = [
    path("users/", views.user_list),
    re_path(r"^api/v1/", include("api.urls")),
]
"""

DJANGO_WITHOUT_URLPATTERNS = """\
from django.urls import path

from app import views

routes = [path("users/", views.user_list)]
"""


def test_django_url_entries_require_urlpatterns(tmp_path: Path) -> None:
    repo, scan = make_scan(
        tmp_path,
        {"app/urls.py": DJANGO_URLS, "app/other.py": DJANGO_WITHOUT_URLPATTERNS},
    )

    claims = find_python_claims(repo, scan, now=NOW)

    assert [(claim.statement, claim.basis, claim.kind) for claim in claims] == [
        ("Django URL users/", "rule:py:django-url", "entry_point"),
        ("Django URL ^api/v1/", "rule:py:django-url", "entry_point"),
    ]


TYPER_CLI = """\
import typer

app = typer.Typer()


@app.command()
def greet(name: str) -> None:
    print(name)


@app.command
def farewell() -> None:
    print("bye")
"""

CLICK_CLI = """\
import click


@click.group()
def cli() -> None:
    pass


@click.command()
def serve() -> None:
    pass
"""

ARGPARSE_CLI = """\
import argparse

parser = argparse.ArgumentParser(description="sonda")
arguments = parser.parse_args()
"""


def test_cli_commands_from_typer_click_and_argparse(tmp_path: Path) -> None:
    repo, scan = make_scan(
        tmp_path,
        {
            "cli/argparse_app.py": ARGPARSE_CLI,
            "cli/click_app.py": CLICK_CLI,
            "cli/typer_app.py": TYPER_CLI,
        },
    )

    claims = find_python_claims(repo, scan, now=NOW)

    assert [(claim.statement, claim.basis, claim.kind) for claim in claims] == [
        ("CLI argument parser parser", "rule:py:cli-command", "entry_point"),
        ("CLI group cli", "rule:py:cli-command", "entry_point"),
        ("CLI command serve", "rule:py:cli-command", "entry_point"),
        ("CLI command greet", "rule:py:cli-command", "entry_point"),
        ("CLI command farewell", "rule:py:cli-command", "entry_point"),
    ]


TEST_USERS = """\
def test_first() -> None:
    pass


def helper() -> None:
    pass


def test_second() -> None:
    pass
"""


def test_test_location_one_claim_per_file_anchored_to_first_test(tmp_path: Path) -> None:
    repo, scan = make_scan(
        tmp_path,
        {
            "app/plain.py": "VALUE = 1\n",
            "test_root.py": "def test_root() -> None:\n    pass\n",
            "tests/helpers.py": "def helper() -> None:\n    pass\n",
            "tests/test_users.py": TEST_USERS,
        },
    )

    claims = [
        claim for claim in find_python_claims(repo, scan, now=NOW) if claim.kind == "test_location"
    ]

    assert [(claim.anchors[0].path, claim.statement, claim.basis) for claim in claims] == [
        ("test_root.py", "pytest test file test_root.py", "rule:py:test-location"),
        ("tests/test_users.py", "pytest test file tests/test_users.py", "rule:py:test-location"),
    ]
    users = claims[1]
    first_test = line_of(TEST_USERS, "def test_first")
    assert (users.anchors[0].start_line, users.anchors[0].end_line) == (first_test, first_test + 1)


CUSTOM_DECORATOR = """\
from collections.abc import Callable

from fastapi import APIRouter

legacy_router = APIRouter(prefix="/legacy", tags=["legacy"])

Handler = Callable[[], dict[str, str]]


def json_endpoint(path: str) -> Callable[[Handler], Handler]:
    def decorator(handler: Handler) -> Handler:
        legacy_router.get(path)(handler)
        return handler

    return decorator


@json_endpoint("/ping")
def ping() -> dict[str, str]:
    return {"pong": "true"}
"""


def test_custom_route_decorator_resolves_the_router_prefix(tmp_path: Path) -> None:
    repo, scan = make_scan(tmp_path, {"app/routes_custom.py": CUSTOM_DECORATOR})

    claims = find_python_claims(repo, scan, now=NOW)

    assert [(claim.statement, claim.basis, claim.kind) for claim in claims] == [
        (
            "Custom decorated route GET /legacy/ping",
            "rule:py:custom-route-decorator",
            "entry_point",
        ),
    ]
    anchor = claims[0].anchors[0]
    decorator_line = line_of(CUSTOM_DECORATOR, "@json_endpoint")
    assert (anchor.start_line, anchor.end_line) == (decorator_line, decorator_line + 2)


EXCLUDED_DECORATORS = """\
import functools

import pytest

from fastapi import FastAPI

app = FastAPI()


@app.get("/known")
def known() -> dict[str, str]:
    return {}


@functools.cache
def cached() -> dict[str, str]:
    return {}


@pytest.fixture
def data() -> dict[str, str]:
    return {}


class Thing:
    @staticmethod
    def build() -> dict[str, str]:
        return {}
"""


def test_known_decorators_never_become_custom_routes(tmp_path: Path) -> None:
    repo, scan = make_scan(tmp_path, {"app/excluded.py": EXCLUDED_DECORATORS})

    claims = find_python_claims(repo, scan, now=NOW)

    assert [claim.basis for claim in claims] == ["rule:py:fastapi-route"]
    assert claims[0].statement == "FastAPI route GET /known"


def test_generated_and_unparsable_files_are_skipped(tmp_path: Path) -> None:
    repo, scan = make_scan(
        tmp_path,
        {"app/generated/schema.py": FASTAPI_USERS, "app/broken.py": FASTAPI_USERS},
        generated=frozenset({"app/generated/schema.py"}),
        parse_failed=frozenset({"app/broken.py"}),
    )

    claims = find_python_claims(repo, scan, now=NOW)

    assert claims == []


def test_file_with_syntax_error_is_skipped(tmp_path: Path) -> None:
    repo, scan = make_scan(tmp_path, {"app/broken.py": "def broken(:\n"})

    claims = find_python_claims(repo, scan, now=NOW)

    assert claims == []


def test_empty_search_returns_no_claims(tmp_path: Path) -> None:
    repo, scan = make_scan(tmp_path, {"app/plain.py": "VALUE = 1\n"})

    claims = find_python_claims(repo, scan, now=NOW)

    assert claims == []


def test_claims_are_deterministic_and_sorted(tmp_path: Path) -> None:
    repo, scan = make_scan(
        tmp_path, {"app/b_second.py": FASTAPI_USERS, "app/a_first.py": FLASK_APP}
    )

    first = find_python_claims(repo, scan, now=NOW)
    second = find_python_claims(repo, scan, now=NOW)

    assert first == second
    keys = [(claim.anchors[0].path, claim.anchors[0].start_line) for claim in first]
    assert keys == sorted(keys)
