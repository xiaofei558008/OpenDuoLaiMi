#!/usr/bin/env python3
"""脚本1：在旧 Oracle 上轮询抢占 AutoDL 3090-48G（默认 dry-run）。

运行位置：旧 Oracle 129.158.235.58
成功后写 SUCCESS.lock，保存 SSH 密钥文件（0600），可选上传脚本2–5并启动部署。
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.autodl_client import AutoDLClient, AutoDLError, build_create_body, gpu_matches
from pipeline.config import autodl_token, is_dry_run, load_config, resolve_path
from pipeline.logging_util import setup_logger
from pipeline.state import lock_exists, load_state, save_state, update_section, write_lock, write_secrets_file

log = setup_logger("grab")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="抢占 AutoDL 3090-48G")
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true", default=False)
    p.add_argument("--live", action="store_true", default=False, help="显式允许真实 create/power_on")
    p.add_argument("--once", action="store_true", help="只尝试一次（测试用）")
    p.add_argument("--no-upload", action="store_true", help="抢到后不上传后续脚本")
    return p.parse_args()


def wait_running(client: AutoDLClient, uuid: str, timeout: int = 600) -> str:
    t0 = time.time()
    last = ""
    while time.time() - t0 < timeout:
        try:
            last = client.status(uuid)
            log.info("实例状态: %s", last)
            if last in ("running", "Running"):
                return last
        except AutoDLError as e:
            log.warning("查状态失败: %s", e)
        time.sleep(10)
    raise TimeoutError(f"等待 running 超时，最后状态={last}")


def persist_ssh(cfg, snap: dict, instance_uuid: str) -> Path:
    paths = cfg["paths"]
    sec = resolve_path(paths["ssh_secrets_file"])
    data = {
        "instance_uuid": instance_uuid,
        "proxy_host": snap.get("proxy_host"),
        "ssh_port": snap.get("ssh_port"),
        "root_password": snap.get("root_password"),
        "ssh_command": snap.get("ssh_command"),
        "gpu_alias": snap.get("snapshot_gpu_alias_name"),
    }
    write_secrets_file(sec, data)
    log.info("已写入 SSH 机密文件 %s (0600)，密码不打印", sec)
    return sec


def maybe_upload_and_start(cfg, snap: dict, dry: bool, no_upload: bool) -> None:
    if no_upload or not cfg.get("autodl", {}).get("upload_scripts_after_grab", True):
        log.info("跳过上传脚本2–5")
        return
    remote = cfg["autodl"]["remote_project_dir"]
    if dry:
        log.info("dry-run: 将 SCP 工程到 AutoDL %s 并启动 scripts/02_deploy_acestep.py", remote)
        return
    from pipeline.ssh_util import connect, run, upload_tree

    host = snap["proxy_host"]
    port = int(snap["ssh_port"])
    password = snap["root_password"]
    client = connect(host, port, "root", password=password)
    try:
        run(client, f"mkdir -p {remote}")
        uploaded = upload_tree(client, ROOT, remote)
        log.info("已上传 %d 个文件到 %s", len(uploaded), remote)
        # 启动部署（后台）
        cmd = (
            f"cd {remote} && nohup python3 scripts/02_deploy_acestep.py "
            f"--config {remote}/config.yaml > {remote}/state/02_deploy.log 2>&1 &"
        )
        code, out, err = run(client, cmd)
        log.info("远程启动部署 exit=%s out=%s err=%s", code, out[:200], err[:200])
    finally:
        client.close()


def attempt_grab(client: AutoDLClient | None, cfg: dict, dry: bool) -> tuple[str | None, dict | None, str | None]:
    """返回 (instance_uuid, snapshot, error_kind) error_kind in None|no_stock|error|dry_run."""
    ad = cfg["autodl"]
    mode = ad.get("mode", "create")
    if dry:
        if mode == "power_on":
            body = {"instance_uuid": ad.get("instance_uuid"), "payload": "gpu"}
            log.info("dry-run: 将调用 power_on %s", body)
        else:
            body = build_create_body(ad)
            log.info("dry-run: 将调用 create %s", body)
        return None, None, "dry_run"

    assert client is not None
    if mode == "power_on":
        uuid = ad.get("instance_uuid") or ""
        if not uuid:
            raise ValueError("power_on 模式需要 autodl.instance_uuid")
        client.power_on(uuid, payload="gpu")
        wait_running(client, uuid)
        snap = client.snapshot(uuid)
        return uuid, snap, None

    body = build_create_body(ad)
    if "REPLACE" in str(body.get("image_uuid", "")):
        raise ValueError("请先在 config.yaml 填入真实 image_uuid")
    uuid = client.create_instance(body)
    wait_running(client, uuid)
    snap = client.snapshot(uuid)
    return uuid, snap, None


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    paths = cfg["paths"]
    state_path = resolve_path(paths["state_file"])
    lock_path = resolve_path(paths["lock_file"])

    if lock_exists(lock_path):
        log.info("SUCCESS.lock 已存在，拒绝再次 create/power_on，避免重复计费")
        update_section(state_path, "grab", {"status": "locked"})
        return 0

    update_section(
        state_path,
        "grab",
        {"status": "waiting", "mode": cfg["autodl"].get("mode", "create"), "attempts": 0},
    )

    client = None
    if not dry:
        tok = autodl_token()
        if not tok:
            log.error("live 模式需要环境变量 AUTODL_TOKEN")
            return 2
        client = AutoDLClient(tok, base_url=cfg["autodl"].get("base_url", "https://api.autodl.com"))

    interval = float(cfg["autodl"].get("poll_interval_sec", 60))
    jitter = float(cfg["autodl"].get("poll_jitter_sec", 15))
    max_attempts = int(cfg["autodl"].get("max_attempts", 0))
    expected = cfg["autodl"].get("expected_gpu_substring", "3090")
    attempt = 0

    while True:
        attempt += 1
        st = load_state(state_path)
        st["grab"]["attempts"] = attempt
        save_state(state_path, st)
        log.info("抢卡尝试 #%d dry_run=%s", attempt, dry)
        try:
            uuid, snap, kind = attempt_grab(client, cfg, dry)
            if kind == "dry_run":
                update_section(state_path, "grab", {"status": "waiting", "last_error": None})
                log.info("dry-run 完成（未调用 create/power_on）")
                return 0
            assert uuid and snap
            alias = snap.get("snapshot_gpu_alias_name") or ""
            persist_ssh(cfg, snap, uuid)
            if not gpu_matches(alias, expected):
                reason = f"GPU 不匹配: alias={alias!r} 期望包含 {expected!r}"
                log.error(reason)
                update_section(
                    state_path,
                    "grab",
                    {
                        "status": "mismatch",
                        "instance_uuid": uuid,
                        "gpu_alias": alias,
                        "billing_started": True,
                        "mismatch_reason": reason,
                        "proxy_host": snap.get("proxy_host"),
                        "ssh_port": snap.get("ssh_port"),
                    },
                )
                # 仍写锁，避免继续狂创实例烧钱；人工处理
                write_lock(lock_path, f"mismatch:{uuid}:{alias}")
                return 3

            write_lock(lock_path, uuid)
            update_section(
                state_path,
                "grab",
                {
                    "status": "grabbed",
                    "instance_uuid": uuid,
                    "gpu_alias": alias,
                    "billing_started": True,
                    "proxy_host": snap.get("proxy_host"),
                    "ssh_port": snap.get("ssh_port"),
                    "last_error": None,
                    "mismatch_reason": None,
                },
            )
            log.info("抢卡成功 uuid=%s gpu=%s 已开始按量计费", uuid, alias)
            maybe_upload_and_start(cfg, snap, dry=False, no_upload=args.no_upload)
            return 0
        except AutoDLError as e:
            log.warning("AutoDL 错误: %s", e)
            update_section(state_path, "grab", {"last_error": str(e), "status": "waiting" if e.is_no_stock else "error"})
            if not e.is_no_stock and args.once:
                return 1
        except Exception as e:
            log.exception("意外错误: %s", e)
            update_section(state_path, "grab", {"last_error": str(e), "status": "error"})
            if args.once:
                return 1

        if args.once or (max_attempts and attempt >= max_attempts):
            log.info("停止重试 once=%s attempts=%s", args.once, attempt)
            return 1 if not dry else 0
        if lock_exists(lock_path):
            return 0
        sleep_s = interval + random.uniform(0, jitter)
        log.info("休眠 %.1fs 后重试", sleep_s)
        time.sleep(sleep_s)


if __name__ == "__main__":
    raise SystemExit(main())
