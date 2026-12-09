from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from pipeline.autodl_client import AutoDLClient
from pipeline.state import write_lock


def test_success_lock_prevents_second_create(tmp_project, monkeypatch):
    write_lock(tmp_project / "state" / "SUCCESS.lock", "pro-already")

    create_calls = {"n": 0}

    class Boom(AutoDLClient):
        def __init__(self, *a, **k):
            pass

        def create_instance(self, body):
            create_calls["n"] += 1
            return "pro-should-not"

    monkeypatch.setenv("AUTODL_TOKEN", "x")
    monkeypatch.setenv("DRY_RUN", "0")
    monkeypatch.setenv("OPENDORMI_LIVE", "1")
    # Patch client used inside script via import path
    import pipeline.autodl_client as ac

    monkeypatch.setattr(ac, "AutoDLClient", Boom)

    env = os.environ.copy()
    env["OPENDORMI_CONFIG"] = str(tmp_project / "config.yaml")
    env["AUTODL_TOKEN"] = "x"
    env["DRY_RUN"] = "0"
    # script checks lock before live client; --live should still respect lock
    r = subprocess.run(
        [sys.executable, "scripts/01_grab_3090.py", "--live", "--once"],
        cwd=str(tmp_project),
        capture_output=True,
        text=True,
        env=env,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SUCCESS.lock" in (r.stdout + r.stderr) or "拒绝再次" in (r.stdout + r.stderr)
    assert create_calls["n"] == 0
