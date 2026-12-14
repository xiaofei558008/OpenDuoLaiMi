#!/usr/bin/env python3
"""在 AutoDL 上串行执行 02 部署 → 03 生成 → 03b 封面 → 04 发布。

由旧 Oracle 抢卡成功后 remote nohup 启动。默认 dry-run（不加载模型、不 SSH 发布）。
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import is_dry_run, load_config, resolve_path
from pipeline.logging_util import setup_logger
from pipeline.state import update_section

log = setup_logger("chain")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="AutoDL 流水线串联 02→03→03b→04")
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--skip-deploy", action="store_true")
    p.add_argument("--skip-generate", action="store_true")
    p.add_argument("--skip-publish", action="store_true")
    return p.parse_args()


def run_step(script: str, cfg_path: str, live: bool, extra: list[str] | None = None) -> int:
    cmd = [sys.executable, str(ROOT / "scripts" / script), "--config", cfg_path]
    cmd.append("--live" if live else "--dry-run")
    if extra:
        cmd.extend(extra)
    log.info("启动步骤 %s live=%s", script, live)
    r = subprocess.run(cmd, cwd=str(ROOT))
    return int(r.returncode)


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    live = not dry
    cfg_path = cfg.get("_config_path") or str(ROOT / "config.yaml")
    state_path = resolve_path(cfg["paths"]["state_file"])
    daily = cfg.get("daily") or {}
    gen_n = int(daily.get("generate_count", 4))
    pub_n = int(daily.get("publish_count", 2))

    update_section(state_path, "daily", {"status": "running"})

    if not args.skip_deploy:
        rc = run_step("02_deploy_acestep.py", cfg_path, live)
        if rc != 0:
            update_section(state_path, "daily", {"status": "error"})
            return rc

    if not args.skip_generate:
        jobs_today = cfg["paths"].get("jobs_today_file") or cfg["paths"].get("jobs_file")
        extra = ["--jobs", str(resolve_path(jobs_today)), "--limit", str(gen_n)]
        rc = run_step("03_generate_pop.py", cfg_path, live, extra)
        if rc != 0:
            update_section(state_path, "daily", {"status": "error"})
            return rc

    # 03b: per-song content covers after audio, before publish
    if not args.skip_generate:
        out_dir = resolve_path(cfg["paths"].get("generate_out", "out"))
        # Prefer staged song folders if present; else generate_out meta siblings handled by caller.
        covers_script = ROOT / "scripts" / "03b_generate_covers.py"
        if covers_script.exists():
            staging = resolve_path(cfg["paths"].get("publish_staging", "staging/publish"))
            songs_dir = staging / "songs"
            if not songs_dir.is_dir():
                songs_dir = out_dir
            jobs_today = cfg["paths"].get("jobs_today_file") or cfg["paths"].get("jobs_file")
            cmd = [
                sys.executable,
                str(covers_script),
                "--songs-dir",
                str(songs_dir),
                "--jobs",
                str(resolve_path(jobs_today)),
                "--live" if live else "--dry-run",
            ]
            log.info("启动步骤 03b_generate_covers.py live=%s songs_dir=%s", live, songs_dir)
            rc = int(subprocess.run(cmd, cwd=str(ROOT)).returncode)
            if rc != 0:
                update_section(state_path, "daily", {"status": "error"})
                return rc

    if not args.skip_publish:
        extra = ["--publish-limit", str(pub_n)]
        rc = run_step("04_publish_oracle.py", cfg_path, live, extra)
        if rc != 0:
            update_section(state_path, "daily", {"status": "error"})
            return rc

    update_section(state_path, "daily", {"status": "done"})
    log.info("链路 02→03→03b→04 结束 dry=%s", dry)
    # 关机由旧 Oracle 编排脚本负责（完成或超时）
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
