from __future__ import annotations

import os
import sys
from pathlib import Path

from pipeline.autodl_client import gpu_matches


def test_gpu_matches_helper():
    assert gpu_matches("RTX 3090", "3090")
    assert gpu_matches("NVIDIA GeForce RTX 3090", "3090")
    assert not gpu_matches("RTX 4090", "3090")
    assert not gpu_matches(None, "3090")


def test_mismatch_stops_chain(tmp_project, monkeypatch):
    """Live grab with wrong GPU alias writes mismatch status + lock, does not upload/start deploy."""
    sys.path.insert(0, str(tmp_project))
    import importlib.util
    import pipeline.autodl_client as ac

    class Fake(ac.AutoDLClient):
        def __init__(self, *a, **k):
            pass

        def create_instance(self, body):
            return "pro-mismatch-1"

        def status(self, uuid):
            return "running"

        def snapshot(self, uuid):
            return {
                "snapshot_gpu_alias_name": "NVIDIA RTX 4090",
                "proxy_host": "connect.example.autodl.com",
                "ssh_port": 12345,
                "root_password": "secret-pass",
                "ssh_command": "ssh -p 12345 root@connect.example.autodl.com",
            }

        def power_on(self, *a, **k):
            raise AssertionError("should use create mode")

    monkeypatch.setattr(ac, "AutoDLClient", Fake)
    monkeypatch.setenv("AUTODL_TOKEN", "x")

    uploaded = {"n": 0}

    def no_upload(*a, **k):
        uploaded["n"] += 1
        raise AssertionError("mismatch must not upload deploy scripts")

    spec = importlib.util.spec_from_file_location("grab", tmp_project / "scripts" / "01_grab_3090.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    monkeypatch.setattr(mod, "maybe_upload_and_start", no_upload) if False else None
    # patch before exec
    monkeypatch.setattr(sys, "argv", ["01_grab_3090.py", "--live", "--once", "--no-upload"])
    # need to inject Fake before module loads AutoDLClient usage — patch module after load
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "AutoDLClient", Fake)
    monkeypatch.setattr(mod, "maybe_upload_and_start", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no upload")))
    # force not dry
    monkeypatch.setattr(mod, "is_dry_run", lambda *a, **k: False)
    rc = mod.main()
    assert rc == 3
    lock = (tmp_project / "state" / "SUCCESS.lock").read_text(encoding="utf-8")
    assert "mismatch" in lock
    # 按天标记也应记录 mismatch，阻止同日再抢
    from pipeline.daily_plan import date_key, load_daily_marker
    m = load_daily_marker(tmp_project / "state" / "daily", date_key())
    assert m and m.get("status") == "mismatch"
    st = (tmp_project / "state" / "pipeline_state.json").read_text(encoding="utf-8")
    assert "mismatch" in st
    assert "4090" in st
    # password file exists but we don't print it; ensure file mode-ish content has password key only on disk
    sec = tmp_project / "secrets" / "autodl_ssh.json"
    assert sec.exists()
    assert "secret-pass" in sec.read_text(encoding="utf-8")
