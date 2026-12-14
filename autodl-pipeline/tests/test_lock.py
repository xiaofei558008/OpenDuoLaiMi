from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from pipeline.autodl_client import AutoDLClient
from pipeline.daily_plan import date_key, write_daily_marker


def test_daily_done_prevents_second_create(tmp_project, monkeypatch):
    day = date_key()
    write_daily_marker(tmp_project / "state" / "daily", {"date": day, "status": "done", "instance_uuid": "pro-already"}, day)

    create_calls = {"n": 0}

    class Boom(AutoDLClient):
        def __init__(self, *a, **k):
            pass

        def create_instance(self, body):
            create_calls["n"] += 1
            return "pro-should-not"

    import pipeline.autodl_client as ac

    monkeypatch.setattr(ac, "AutoDLClient", Boom)

    env = os.environ.copy()
    env["OPENDORMI_CONFIG"] = str(tmp_project / "config.yaml")
    env["AUTODL_TOKEN"] = "x"
    env["DRY_RUN"] = "0"
    r = subprocess.run(
        [sys.executable, "scripts/01_grab_3090.py", "--live", "--once"],
        cwd=str(tmp_project),
        capture_output=True,
        text=True,
        env=env,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    out = r.stdout + r.stderr
    assert "拒绝再次" in out or "按天标记" in out
    assert create_calls["n"] == 0
