"""I-10 (AGENTS.md 5.1): the local API binds only to 127.0.0.1.

Proved by construction: the app factory rejects every non-loopback host with a
clear error, and the uvicorn server the CLI builds carries 127.0.0.1 as its
bound host. No test here binds a real port.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sonda.api import DEFAULT_HOST, create_app
from sonda.cli import open as open_logic


def test_create_app_rejects_0_0_0_0(git_repo: Path) -> None:
    with pytest.raises(ValueError, match="loopback"):
        create_app(git_repo, host="0.0.0.0")  # noqa: S104  # the forbidden host is the test subject


def test_create_app_rejects_every_non_loopback_address(git_repo: Path) -> None:
    for host in ("192.168.1.10", "10.0.0.2", "172.16.0.3", "::"):
        with pytest.raises(ValueError, match="loopback"):
            create_app(git_repo, host=host)


def test_cli_builds_the_server_on_the_loopback_host(git_repo: Path) -> None:
    server = open_logic.build_server(git_repo)

    assert server.config.host == DEFAULT_HOST
    assert server.config.host == "127.0.0.1"
    assert server.config.port == 7777


def test_cli_server_config_carries_the_requested_port(git_repo: Path) -> None:
    server = open_logic.build_server(git_repo, port=9001)

    assert server.config.port == 9001
    assert server.config.host == "127.0.0.1"
