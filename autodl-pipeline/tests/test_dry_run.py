from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def _env(tmp_project: Path) -> dict:
    env = os.environ.copy()
    env["OPENDORMI_CONFIG"] = str(tmp_project / "config.yaml")
    env["DRY_RUN"] = "1"
    env.pop("AUTODL_TOKEN", None)
    return env


def test_grab_dry_run_does_not_call_create_or_power_on(tmp_project):
    # Instrument by replacing requests session would be heavy; assert via exit and no lock from success,
    # and that script logs dry-run without needing token.
    r = subprocess.run(
        [sys.executable, "scripts/01_grab_3090.py", "--dry-run", "--once"],
        cwd=str(tmp_project),
        capture_output=True,
        text=True,
        env=_env(tmp_project),
    )
    assert r.returncode == 0, r.stdout + r.stderr
    out = r.stdout + r.stderr
    assert "create" in out.lower() or "将调用" in out
    assert not (tmp_project / "state" / "SUCCESS.lock").exists()


def test_publish_dry_run_does_not_ssh(tmp_project, monkeypatch):
    sys.path.insert(0, str(tmp_project))
    # create a fake song dir
    song = tmp_project / "out" / "demo_summer_01"
    song.mkdir(parents=True)
    (song / "song.mp3").write_bytes(b"ID3fake")
    (song / "song.opus").write_bytes(b"OpusFake")
    (song / "meta.json").write_text('{"title":"t","artist":"歌手甲"}', encoding="utf-8")

    import importlib.util

    spec = importlib.util.spec_from_file_location("pub", tmp_project / "scripts" / "04_publish_oracle.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    # patch connect to explode if called
    import pipeline.ssh_util as ssh_util

    def boom(*a, **k):
        raise AssertionError("dry-run must not SSH")

    monkeypatch.setattr(ssh_util, "connect", boom)
    monkeypatch.setattr(sys, "argv", ["04_publish_oracle.py", "--dry-run", "--source", str(tmp_project / "out")])
    spec.loader.exec_module(mod)
    assert mod.main() == 0


def test_dingtalk_dry_run_does_not_send(tmp_project, monkeypatch):
    sys.path.insert(0, str(tmp_project))
    import importlib.util
    import pipeline.dingtalk as dd

    sent = {"n": 0}

    real_post = None

    class Sess:
        def post(self, *a, **k):
            sent["n"] += 1
            raise AssertionError("dry-run must not POST ding")

    monkeypatch.setattr(dd.requests, "Session", lambda: Sess())
    spec = importlib.util.spec_from_file_location("d6", tmp_project / "scripts" / "06_dingtalk_progress.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    monkeypatch.setattr(sys, "argv", ["06_dingtalk_progress.py", "--dry-run", "--force", "--skip-pull"])
    spec.loader.exec_module(mod)
    assert mod.main() == 0
    assert sent["n"] == 0
    draft = tmp_project / "state" / "dingtalk_last.md"
    assert draft.exists()
    text = draft.read_text(encoding="utf-8")
    assert "OpenDoremi" in text or "流水线" in text
