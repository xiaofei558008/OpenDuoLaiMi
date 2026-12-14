from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def tmp_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy minimal project files into tmp and point config/state there."""
    for name in ("pipeline", "scripts", "data"):
        shutil.copytree(ROOT / name, tmp_path / name)
    cfg = yaml.safe_load((ROOT / "config.example.yaml").read_text(encoding="utf-8"))
    cfg["dry_run"] = True
    cfg["paths"]["state_file"] = str(tmp_path / "state" / "pipeline_state.json")
    cfg["paths"]["lock_file"] = str(tmp_path / "state" / "SUCCESS.lock")
    cfg["paths"]["daily_dir"] = str(tmp_path / "state" / "daily")
    cfg["paths"]["jobs_today_file"] = str(tmp_path / "data" / "jobs.today.json")
    cfg["paths"]["ssh_secrets_file"] = str(tmp_path / "secrets" / "autodl_ssh.json")
    # 测试用固定风格，匹配 data/jobs.example.json（工程默认 weekday 轮换不保证命中示例）
    cfg.setdefault("daily", {})
    cfg["daily"]["style_keywords"] = ["mandopop", "acoustic"]
    cfg["daily"]["generate_count"] = 2
    cfg["daily"]["publish_count"] = 1
    cfg["daily"]["timeout_hours"] = 1
    cfg["paths"]["status_pull_dir"] = str(tmp_path / "state" / "pulled")
    cfg["paths"]["jobs_file"] = str(tmp_path / "data" / "jobs.example.json")
    cfg["paths"]["generate_out"] = str(tmp_path / "out")
    cfg["paths"]["publish_staging"] = str(tmp_path / "staging" / "publish")
    cfg["paths"]["dingtalk_draft"] = str(tmp_path / "state" / "dingtalk_last.md")
    cfg["dingtalk"]["secrets_file"] = str(tmp_path / "secrets" / "dingtalk.json")
    cfg["autodl"]["image_uuid"] = "image-test-uuid"
    cfg["autodl"]["poll_interval_sec"] = 0
    cfg["autodl"]["poll_jitter_sec"] = 0
    cfg["autodl"]["max_attempts"] = 1
    (tmp_path / "state").mkdir(parents=True, exist_ok=True)
    (tmp_path / "secrets").mkdir(parents=True, exist_ok=True)
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.dump(cfg, allow_unicode=True), encoding="utf-8")
    (tmp_path / "secrets" / "dingtalk.json").write_text(
        json.dumps(
            {
                "webhook": "https://oapi.dingtalk.com/robot/send?access_token=test-token",
                "secret": "SECtest",
                "keyword": "OpenDoremi",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENDORMI_CONFIG", str(cfg_path))
    monkeypatch.setenv("DRY_RUN", "1")
    monkeypatch.delenv("AUTODL_TOKEN", raising=False)
    monkeypatch.delenv("AUTODL_TOKEN_FILE", raising=False)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.chdir(tmp_path)
    return tmp_path
