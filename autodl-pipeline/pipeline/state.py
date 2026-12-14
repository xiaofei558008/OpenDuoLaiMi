"""共享 pipeline_state.json 读写。"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

DEFAULT_STATE: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "updated_at": None,
    "timezone": "Asia/Shanghai",
    "grab": {
        "status": "idle",  # idle|waiting|grabbed|mismatch|error|locked
        "mode": None,  # create|power_on
        "instance_uuid": None,
        "gpu_alias": None,
        "billing_started": False,
        "proxy_host": None,
        "ssh_port": None,
        "attempts": 0,
        "last_error": None,
        "mismatch_reason": None,
    },
    "deploy": {
        "status": "pending",  # pending|running|done|skipped|error
        "ace_root": None,
        "profile": None,
        "vram_gb": None,
        "message": None,
    },
    "generate": {
        "status": "pending",  # pending|running|done|error
        "jobs_total": 0,
        "jobs_done": 0,
        "current_id": None,
        "pid": None,
        "last_error": None,
    },
    "publish": {
        "opendoremi": {"status": "pending", "uploaded": 0, "message": None},
        "openduolaimi": {"status": "pending", "uploaded": 0, "message": None},
    },
    "watchdog": {
        "status": "idle",
        "alerts": [],
        "disk_percent": None,
        "gpu_util": None,
        "generate_restarts": 0,
        "last_check_at": None,
    },
    "dingtalk": {
        "last_sent_at": None,
        "last_draft_path": None,
        "last_ok": None,
    },
    "daily": {
        "date": None,
        "status": "idle",  # idle|started|running|done|timeout|error
        "style_keywords": [],
        "generate_count": 0,
        "publish_count": 0,
        "jobs_selected": 0,
        "timeout_hours": None,
        "marker_path": None,
    },
    "shutdown": {
        "decision": None,  # wait|dry_run_power_off|power_off|skip_no_instance
        "instance_uuid": None,
        "reason": None,  # completed|timeout
        "api": "POST /api/v1/dev/instance/pro/power_off",
        "executed": False,
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def empty_state() -> dict[str, Any]:
    return json.loads(json.dumps(DEFAULT_STATE))


def load_state(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        st = empty_state()
        st["updated_at"] = _now()
        return st
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    return _deep_merge(empty_state(), data)


def save_state(path: str | Path, state: dict[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    state = dict(state)
    state["updated_at"] = _now()
    state["schema_version"] = SCHEMA_VERSION
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".state_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def update_section(path: str | Path, section: str, patch: dict[str, Any]) -> dict[str, Any]:
    st = load_state(path)
    cur = st.get(section) or {}
    if isinstance(cur, dict):
        st[section] = _deep_merge(cur, patch)
    else:
        st[section] = patch
    save_state(path, st)
    return st


def _now() -> str:
    # box clock is Asia/Shanghai; store ISO-like local stamp with zone label
    return time.strftime("%Y-%m-%dT%H:%M:%S+08:00")


def write_lock(lock_path: str | Path, content: str) -> None:
    p = Path(lock_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(content.strip() + "\n")


def lock_exists(lock_path: str | Path) -> bool:
    return Path(lock_path).exists()


def write_secrets_file(path: str | Path, data: dict[str, Any]) -> None:
    """写入 SSH 等敏感文件，权限 0600。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.chmod(p, 0o600)


def read_json(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)
