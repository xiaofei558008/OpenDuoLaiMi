from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

from pipeline.autodl_client import AutoDLClient


def test_power_off_client_posts_correct_path():
    sess = MagicMock()
    resp = MagicMock()
    resp.json.return_value = {"code": "Success", "data": None, "msg": ""}
    resp.status_code = 200
    sess.request.return_value = resp
    c = AutoDLClient("tok", session=sess)
    c.power_off("pro-abc")
    args, kwargs = sess.request.call_args
    assert args[0] == "POST"
    assert args[1].endswith("/api/v1/dev/instance/pro/power_off")
    assert kwargs["json"] == {"instance_uuid": "pro-abc"}


def test_orchestrator_dry_run_logs_power_off_no_api(tmp_project):
    # clear any same-day marker from parallel tests by using isolated daily_dir already in tmp
    env = os.environ.copy()
    env["OPENDORMI_CONFIG"] = str(tmp_project / "config.yaml")
    env["DRY_RUN"] = "1"
    env.pop("AUTODL_TOKEN", None)
    r = subprocess.run(
        [
            sys.executable,
            "scripts/00_daily_orchestrator.py",
            "--dry-run",
            "--once",
            "--skip-grab",
            "--simulate-timeout",
        ],
        cwd=str(tmp_project),
        capture_output=True,
        text=True,
        env=env,
    )
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert "power_off" in out
    assert "不真实关机" in out or "dry-run" in out.lower()
    # ensure no token needed / no accidental success claim of executed shutdown
    st = (tmp_project / "state" / "pipeline_state.json").read_text(encoding="utf-8")
    assert "dry_run_power_off" in st
    assert '"executed": false' in st or '"executed": false'.replace(" ", "") in st.replace(" ", "")
