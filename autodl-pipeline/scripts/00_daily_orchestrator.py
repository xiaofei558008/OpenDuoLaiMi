#!/usr/bin/env python3
"""脚本0：旧 Oracle 每日编排（默认 dry-run）。

一轮：按天锁检查 → 筛当日风格 jobs → 抢/开 AutoDL → 上传并启动 02→03→04
→ 等待完成或超时 → power_off AutoDL（默认只记录，不真实调用）。

不关闭、不重启旧 Oracle；不影响本机网站进程。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.autodl_client import AutoDLClient
from pipeline.config import autodl_token, is_dry_run, load_config, resolve_path
from pipeline.daily_plan import (
    daily_defaults_from_config,
    date_key,
    day_blocks_grab,
    decide_shutdown,
    diversify_jobs,
    filter_jobs_by_style,
    load_daily_marker,
    now_shanghai,
    style_keywords_for_day,
    write_daily_marker,
)
from pipeline.logging_util import setup_logger
from pipeline.state import load_state, update_section

log = setup_logger("daily")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="旧 Oracle 每日 AutoDL 歌曲流水线编排")
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--once", action="store_true", help="编排只跑一轮（默认即如此）")
    p.add_argument("--skip-grab", action="store_true", help="不调用脚本1（测试筛选/关机决策）")
    p.add_argument("--assume-uuid", default="", help="测试用：假定已有实例 uuid（仍受 dry-run 约束）")
    p.add_argument("--simulate-timeout", action="store_true", help="测试：直接走超时关机决策")
    p.add_argument("--simulate-complete", action="store_true", help="测试：直接走完成关机决策")
    p.add_argument("--poll-sec", type=float, default=30.0, help="等待远端完成时的轮询间隔")
    return p.parse_args()


def prepare_today_jobs(cfg: dict) -> tuple[list[dict], list[str], Path]:
    paths = cfg["paths"]
    jobs_path = resolve_path(paths.get("jobs_file", "data/jobs.example.json"))
    out_path = resolve_path(paths.get("jobs_today_file", "data/jobs.today.json"))
    raw = json.loads(jobs_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("jobs 必须是 list")
    daily_cfg = cfg.get("daily") or {}
    gen_n = int(daily_cfg.get("generate_count", 4))
    mode = str(daily_cfg.get("style_mode") or "").strip().lower()
    if mode == "diverse_pop":
        # 流行歌曲，并按 caption 首个风格标签轮询，避免整批挤在同一种风格
        styles = ["pop"]
        matched = filter_jobs_by_style(raw, styles, limit=0)
        selected = diversify_jobs(matched, limit=gen_n)
    else:
        styles = style_keywords_for_day(daily_cfg)
        selected = filter_jobs_by_style(raw, styles, limit=gen_n)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(selected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.info(
        "当日风格=%s 候选匹配后写入 %d 首 → %s（从 %s，默认值见 config daily）",
        styles,
        len(selected),
        out_path,
        jobs_path,
    )
    return selected, styles, out_path


def run_grab_subprocess(cfg_path: str, dry: bool) -> int:
    import subprocess

    cmd = [sys.executable, str(ROOT / "scripts" / "01_grab_3090.py"), "--config", cfg_path, "--once"]
    cmd.append("--dry-run" if dry else "--live")
    log.info("调用脚本1 dry=%s", dry)
    return int(subprocess.run(cmd, cwd=str(ROOT)).returncode)


def power_off_instance(cfg: dict, uuid: str | None, dry: bool, reason: str) -> str:
    decision = decide_shutdown(
        pipeline_completed=(reason == "completed"),
        timed_out=(reason == "timeout"),
        dry_run=dry,
        instance_uuid=uuid,
    )
    state_path = resolve_path(cfg["paths"]["state_file"])
    api = "POST /api/v1/dev/instance/pro/power_off"
    update_section(
        state_path,
        "shutdown",
        {
            "decision": decision,
            "instance_uuid": uuid,
            "reason": reason,
            "api": api,
            "executed": False,
        },
    )
    if decision == "wait":
        return decision
    if decision == "dry_run_power_off":
        log.info("dry-run: 将调用 %s body={\"instance_uuid\": %r} reason=%s（不真实关机）", api, uuid or "pro-unknown", reason)
        return decision
    if decision == "skip_no_instance":
        log.warning("无 instance_uuid，跳过关机")
        return decision
    # live power_off
    tok = autodl_token()
    if not tok:
        raise RuntimeError("live power_off 需要 AUTODL_TOKEN")
    client = AutoDLClient(tok, base_url=cfg["autodl"].get("base_url", "https://api.autodl.com"))
    assert uuid
    client.power_off(uuid)
    update_section(state_path, "shutdown", {"executed": True})
    log.info("已请求 power_off uuid=%s（请随后用 status 确认；本脚本默认不 release）", uuid)
    return decision


def wait_remote_or_timeout(cfg: dict, dry: bool, timeout_hours: float, poll_sec: float) -> str:
    """返回 completed|timeout|dry_skipped。dry-run 不真等。"""
    if dry:
        log.info("dry-run: 跳过等待远端；将按完成路径记录关机计划（timeout_hours=%s）", timeout_hours)
        return "completed"
    state_path = resolve_path(cfg["paths"]["state_file"])
    deadline = time.time() + max(60.0, timeout_hours * 3600.0)
    while time.time() < deadline:
        st = load_state(state_path)
        # 优先读本地；live 时也可扩展为 scp 拉取 AutoDL 状态（此处读已同步的 state）
        daily = st.get("daily") or {}
        gen = st.get("generate") or {}
        pub = st.get("publish") or {}
        if daily.get("status") == "done":
            return "completed"
        if gen.get("status") == "done":
            # 发布可能仍在进行
            statuses = [v.get("status") for v in pub.values() if isinstance(v, dict)]
            if statuses and all(s in {"done", "dry_run"} for s in statuses):
                return "completed"
        time.sleep(poll_sec)
    return "timeout"


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    cfg_path = cfg.get("_config_path") or str(ROOT / "config.example.yaml")
    defaults = daily_defaults_from_config(cfg)
    log.info("每日默认(可改): %s dry_run=%s", defaults, dry)

    daily_dir = resolve_path(cfg["paths"].get("daily_dir", "state/daily"))
    day = date_key()
    marker = load_daily_marker(daily_dir, day)
    if day_blocks_grab(marker):
        log.info("今日 %s 已有标记 status=%s，拒绝再次抢卡/开机（防重复计费）", day, marker.get("status"))
        update_section(resolve_path(cfg["paths"]["state_file"]), "daily", {"status": "locked", "date": day})
        return 0

    selected, styles, jobs_today = prepare_today_jobs(cfg)
    gen_n = defaults["generate_count"]
    pub_n = defaults["publish_count"]
    timeout_h = defaults["timeout_hours"]

    write_daily_marker(
        daily_dir,
        {
            "date": day,
            "status": "started",
            "style_keywords": styles,
            "generate_count": gen_n,
            "publish_count": pub_n,
            "jobs_selected": len(selected),
            "jobs_today_file": str(jobs_today),
            "timeout_hours": timeout_h,
            "dry_run": dry,
            "defaults_note": defaults["defaults_note"],
        },
        day,
    )
    update_section(
        resolve_path(cfg["paths"]["state_file"]),
        "daily",
        {
            "date": day,
            "status": "started",
            "style_keywords": styles,
            "generate_count": gen_n,
            "publish_count": pub_n,
            "jobs_selected": len(selected),
            "timeout_hours": timeout_h,
            "marker_path": str(daily_dir / f"{day}.json"),
        },
    )

    if not selected:
        log.error("当日风格 %s 未匹配到任何 jobs；不开机。请改 daily.style_keywords 或补充 jobs。", styles)
        write_daily_marker(
            daily_dir,
            {**(load_daily_marker(daily_dir, day) or {}), "status": "error", "error": "no_jobs_for_style"},
            day,
        )
        return 2

    instance_uuid = args.assume_uuid or None
    if not args.skip_grab:
        rc = run_grab_subprocess(cfg_path, dry=dry)
        if rc not in (0,):
            # dry-run grab 返回 0；live 失败则记录
            if not dry:
                write_daily_marker(
                    daily_dir,
                    {**(load_daily_marker(daily_dir, day) or {}), "status": "error", "grab_rc": rc},
                    day,
                )
                return rc
        st = load_state(resolve_path(cfg["paths"]["state_file"]))
        instance_uuid = instance_uuid or (st.get("grab") or {}).get("instance_uuid")
    else:
        log.info("跳过脚本1（--skip-grab）")

    # dry-run：不 SSH AutoDL；仍演示完成/超时关机决策
    if args.simulate_timeout:
        outcome = "timeout"
    elif args.simulate_complete:
        outcome = "completed"
    else:
        outcome = wait_remote_or_timeout(cfg, dry=dry, timeout_hours=timeout_h, poll_sec=args.poll_sec)

    reason = "timeout" if outcome == "timeout" else "completed"
    decision = power_off_instance(cfg, instance_uuid, dry=dry, reason=reason)

    final_status = "timeout" if reason == "timeout" else "done"
    write_daily_marker(
        daily_dir,
        {
            **(load_daily_marker(daily_dir, day) or {}),
            "status": final_status,
            "instance_uuid": instance_uuid,
            "shutdown_decision": decision,
            "finished_at": now_shanghai().strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        },
        day,
    )
    update_section(
        resolve_path(cfg["paths"]["state_file"]),
        "daily",
        {"status": final_status, "date": day},
    )
    log.info("编排结束 day=%s status=%s shutdown=%s dry=%s", day, final_status, decision, dry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
