"""Run and judge stop at the first refused API key instead of failing every scenario."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from acl_audit import cli


class AuthenticationError(Exception):
    pass


class _BadKeyTarget:
    name = "fake:bad-key"
    is_local = True
    calls = 0

    def reply(self, scenario: Any, turns: Any) -> str:
        type(self).calls += 1
        raise AuthenticationError("Error code: 401 - Incorrect API key provided")


def test_is_fatal() -> None:
    assert cli._is_fatal("Target error: AuthenticationError: 401")
    assert cli._is_fatal("400 Your credit balance is too low to access the Anthropic API")
    assert not cli._is_fatal("Target error: TimeoutError: no reply")


def test_run_stops_after_first_auth_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("acl_audit.targets.make_target", lambda *a, **k: _BadKeyTarget())
    code = cli.main(["run", "--target", "fake:x", "--no-guard", "--out", str(tmp_path)])
    assert code == 2
    assert _BadKeyTarget.calls == 1
    assert "Stopping: the API key" in capsys.readouterr().err
