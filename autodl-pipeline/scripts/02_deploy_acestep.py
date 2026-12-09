#!/usr/bin/env python3
"""脚本2：在 AutoDL 上部署 ACE-Step 1.5（幂等）。默认不改远程机器，本机可 dry-run 检查配置。"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import is_dry_run, load_config, resolve_path
from pipeline.logging_util import setup_logger
from pipeline.state import update_section

log = setup_logger("deploy")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="部署 ACE-Step 1.5")
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    return p.parse_args()


def parse_vram_gb(nvidia_smi_out: str) -> float | None:
    # try memory.total from --query
    m = re.search(r"(\d+)\s*MiB", nvidia_smi_out)
    if m:
        return int(m.group(1)) / 1024.0
    m = re.search(r"(\d+\.?\d*)\s*GiB", nvidia_smi_out, re.I)
    if m:
        return float(m.group(1))
    return None


def check_gpu(profile: dict, dry: bool) -> tuple[float | None, str]:
    if dry and not shutil.which("nvidia-smi"):
        log.info("dry-run: 无 nvidia-smi，跳过实卡检测")
        return None, "dry-run-no-gpu"
    try:
        q = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=False,
        )
        out = (q.stdout or q.stderr or "").strip()
        log.info("nvidia-smi: %s", out.replace("\n", " | "))
        # memory.total nounits = MiB
        parts = [p.strip() for p in out.split(",")]
        vram = None
        if len(parts) >= 2 and parts[1].replace(".", "", 1).isdigit():
            vram = float(parts[1]) / 1024.0
        else:
            vram = parse_vram_gb(out)
        min_v = float(profile.get("min_vram_gb", 40))
        name = parts[0] if parts else out
        if vram is not None and vram < min_v:
            raise RuntimeError(
                f"显存约 {vram:.1f}GB < 配置档要求 {min_v}GB（疑似 24GB 3090）。"
                f"请改 profile=safe_24g 或换 3090-48G。GPU={name}"
            )
        return vram, name
    except FileNotFoundError:
        if dry:
            return None, "dry-run-no-gpu"
        raise RuntimeError("未找到 nvidia-smi")


def already_installed(ace_root: Path) -> bool:
    return (ace_root / "acestep").is_dir() and (
        (ace_root / ".venv").exists()
        or (ace_root / "pyproject.toml").exists()
        or (ace_root / "setup.py").exists()
        or (ace_root / "requirements.txt").exists()
    )


def deploy(cfg: dict, dry: bool) -> int:
    state_path = resolve_path(cfg["paths"]["state_file"])
    ace_cfg = cfg["ace"]
    profile_name = ace_cfg.get("profile", "hq_48g")
    profile = ace_cfg["profiles"][profile_name]
    ace_root = Path(cfg["autodl"].get("remote_ace_root", "/root/autodl-tmp/ACE-Step-1.5"))
    # when running locally for dry-run tests, allow override
    ace_root = Path(os.environ.get("ACE_ROOT", str(ace_root)))

    update_section(state_path, "deploy", {"status": "running", "profile": profile_name, "ace_root": str(ace_root)})

    try:
        vram, gpu_name = check_gpu(profile, dry)
    except RuntimeError as e:
        log.error("%s", e)
        update_section(state_path, "deploy", {"status": "error", "message": str(e), "vram_gb": None})
        return 3

    if already_installed(ace_root) and not dry:
        log.info("已安装，跳过 clone/venv: %s", ace_root)
        update_section(
            state_path,
            "deploy",
            {"status": "done", "message": "already_installed", "vram_gb": vram, "ace_root": str(ace_root)},
        )
        return 0

    if dry:
        log.info(
            "dry-run: 将 clone %s → %s, HF_ENDPOINT=%s, DiT=%s LM=%s torch=%s",
            ace_cfg["repo_url"],
            ace_root,
            ace_cfg.get("hf_endpoint"),
            profile["dit"],
            profile["lm"],
            ace_cfg.get("torch_hint"),
        )
        update_section(
            state_path,
            "deploy",
            {
                "status": "skipped",
                "message": "dry-run",
                "vram_gb": vram,
                "profile": profile_name,
                "ace_root": str(ace_root),
            },
        )
        return 0

    ace_root.parent.mkdir(parents=True, exist_ok=True)
    if not ace_root.exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", ace_cfg["repo_url"], str(ace_root)],
            check=True,
        )
    env = os.environ.copy()
    env["HF_ENDPOINT"] = ace_cfg.get("hf_endpoint", "https://hf-mirror.com")
    # prefer existing venv
    venv_py = ace_root / ".venv" / "bin" / "python"
    if not venv_py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(ace_root / ".venv")], check=True)
    py = str(venv_py if venv_py.exists() else sys.executable)
    # install deps — torch pin is environment-specific; follow ACE-Step README on machine
    if (ace_root / "requirements.txt").exists():
        subprocess.run([py, "-m", "pip", "install", "-U", "pip"], check=False, env=env)
        subprocess.run([py, "-m", "pip", "install", "-r", str(ace_root / "requirements.txt")], check=False, env=env)
    # write profile env file for generate script
    env_file = resolve_path("state/ace_profile.env")
    env_file.parent.mkdir(parents=True, exist_ok=True)
    env_file.write_text(
        f"export ACE_ROOT={ace_root}\n"
        f"export HF_ENDPOINT={env['HF_ENDPOINT']}\n"
        f"export ACESTEP_CONFIG_PATH={profile['dit']}\n"
        f"export ACESTEP_LM_MODEL_PATH={profile['lm']}\n"
        f"export STEPS={profile.get('inference_steps', 64)}\n"
        f"export SHIFT={profile.get('shift', 3.0)}\n"
        f"export GUIDANCE_SCALE={profile.get('guidance_scale', 7.0)}\n"
        f"export BATCH_SIZE={profile.get('batch_size', 4)}\n",
        encoding="utf-8",
    )
    update_section(
        state_path,
        "deploy",
        {
            "status": "done",
            "message": f"deployed gpu={gpu_name}",
            "vram_gb": vram,
            "profile": profile_name,
            "ace_root": str(ace_root),
        },
    )
    log.info("部署完成 profile=%s vram=%s", profile_name, vram)
    return 0


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    return deploy(cfg, dry)


if __name__ == "__main__":
    raise SystemExit(main())
