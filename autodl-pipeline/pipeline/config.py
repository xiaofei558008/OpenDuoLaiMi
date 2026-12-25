"""加载 YAML 配置；敏感项只从环境变量或工程外密钥文件读取。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config.example.yaml"


def project_root() -> Path:
    return ROOT


def resolve_path(path: str | Path, base: Path | None = None) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    return (base or ROOT) / p


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else Path(os.environ.get("OPENDORMI_CONFIG", ROOT / "config.yaml"))
    if not cfg_path.exists():
        cfg_path = DEFAULT_CONFIG
    with open(cfg_path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    data["_config_path"] = str(cfg_path)
    data["_root"] = str(ROOT)
    if os.environ.get("DRY_RUN") == "1":
        data["dry_run"] = True
    if os.environ.get("DRY_RUN") == "0" and os.environ.get("OPENDORMI_LIVE") == "1":
        data["dry_run"] = False
    return data


def is_dry_run(cfg: dict[str, Any], cli_dry_run: bool | None = None, cli_live: bool | None = None) -> bool:
    """默认 dry-run。仅当显式 --live（且未传 --dry-run）时才 live。"""
    if cli_dry_run is True:
        return True
    if cli_live is True and cli_dry_run is not True:
        return False
    if os.environ.get("DRY_RUN") == "1":
        return True
    return bool(cfg.get("dry_run", True))


def autodl_token() -> str:
    """优先 AUTODL_TOKEN；其次 AUTODL_TOKEN_FILE 指向的工程外文件。绝不从仓库内读取。"""
    tok = os.environ.get("AUTODL_TOKEN", "").strip()
    if tok:
        return tok
    path = os.environ.get("AUTODL_TOKEN_FILE", "").strip()
    if path:
        p = Path(path)
        if p.is_file():
            return p.read_text(encoding="utf-8").strip()
    return ""
