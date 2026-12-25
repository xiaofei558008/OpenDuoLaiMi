#!/usr/bin/env python3
"""脚本5：在 AutoDL 上看护生成进程、GPU、磁盘与流水线状态。默认不自动关机。"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import is_dry_run, load_config, resolve_path
from pipeline.logging_util import setup_logger
from pipeline.state import load_state, save_state, update_section

log = setup_logger("watchdog")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="流水线看护")
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--once", action="store_true", help="只检查一轮")
    return p.parse_args()


def disk_percent(path: str | Path) -> float | None:
    try:
        u = shutil.disk_usage(path)
        return round(100.0 * u.used / u.total, 1)
    except Exception:
        return None


def gpu_util() -> float | None:
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=False,
        )
        if r.returncode != 0:
            return None
        return float(r.stdout.strip().split("\n")[0])
    except Exception:
        return None


def generate_running(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def pgrep_generate() -> list[int]:
    try:
        r = subprocess.run(["pgrep", "-f", "03_generate_pop.py"], capture_output=True, text=True)
        return [int(x) for x in r.stdout.split() if x.strip().isdigit()]
    except Exception:
        return []


def maybe_restart(cfg: dict, state: dict, dry: bool) -> int:
    wd = cfg.get("watchdog", {})
    if not wd.get("restart_generate_on_crash"):
        return state.get("watchdog", {}).get("generate_restarts", 0)
    limit = int(wd.get("restart_limit", 2))
    restarts = int(state.get("watchdog", {}).get("generate_restarts", 0))
    gen = state.get("generate", {})
    if gen.get("status") != "running":
        return restarts
    pid = gen.get("pid")
    if generate_running(pid) or pgrep_generate():
        return restarts
    if restarts >= limit:
        log.error("生成进程已挂且达到重启上限 %d", limit)
        return restarts
    if dry:
        log.info("dry-run: 将重启 scripts/03_generate_pop.py (restarts=%d)", restarts)
        return restarts + 1
    log.warning("重启生成脚本 restarts=%d", restarts)
    log_path = resolve_path("state/03_generate_restart.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(
        [sys.executable, str(ROOT / "scripts" / "03_generate_pop.py"), "--live"],
        cwd=str(ROOT),
        stdout=open(log_path, "a"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    return restarts + 1


def one_check(cfg: dict, dry: bool) -> dict:
    state_path = resolve_path(cfg["paths"]["state_file"])
    st = load_state(state_path)
    alerts: list[str] = []
    # prefer autodl-tmp if present
    disk_path = Path("/root/autodl-tmp") if Path("/root/autodl-tmp").exists() else ROOT
    dp = disk_percent(disk_path)
    warn = float(cfg.get("watchdog", {}).get("disk_warn_percent", 85))
    crit = float(cfg.get("watchdog", {}).get("disk_crit_percent", 95))
    if dp is not None:
        if dp >= crit:
            alerts.append(f"磁盘危急 {dp}% @ {disk_path}")
        elif dp >= warn:
            alerts.append(f"磁盘告警 {dp}% @ {disk_path}")

    gu = gpu_util()
    if gu is None and not dry:
        # only alert when we expect a GPU machine
        if st.get("grab", {}).get("status") == "grabbed":
            alerts.append("无法读取 GPU 利用率 / nvidia-smi 失败")

    if st.get("grab", {}).get("status") == "mismatch":
        alerts.append(f"GPU 不匹配: {st['grab'].get('mismatch_reason')}")

    restarts = maybe_restart(cfg, st, dry)
    patch = {
        "status": "ok" if not alerts else "alert",
        "alerts": alerts,
        "disk_percent": dp,
        "gpu_util": gu,
        "generate_restarts": restarts,
        "last_check_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
    }
    if cfg.get("watchdog", {}).get("auto_shutdown_instance") and not dry:
        alerts.append("auto_shutdown_instance=true 但本脚本拒绝擅自关机；请人工确认")
        patch["alerts"] = alerts
        patch["status"] = "alert"
    update_section(state_path, "watchdog", patch)
    # also refresh a copy path used by script6 pull
    st2 = load_state(state_path)
    save_state(state_path, st2)
    log.info("看护 disk=%s gpu_util=%s alerts=%s dry=%s", dp, gu, alerts, dry)
    return patch


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    interval = int(cfg.get("watchdog", {}).get("check_interval_sec", 120))
    while True:
        one_check(cfg, dry)
        if args.once or dry:
            # dry-run 默认只跑一轮，避免空转
            return 0
        time.sleep(interval)


if __name__ == "__main__":
    raise SystemExit(main())
