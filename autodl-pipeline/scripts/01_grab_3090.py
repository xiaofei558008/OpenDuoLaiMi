#!/usr/bin/env python3
"""脚本1：轮询 AutoDL。先查已有 Pro 实例并开机，没有实例才创建 3090/4090（默认 dry-run）。

同一脚本同时负责「有实例就开机」和「没实例才创建」。开机或创建成功并进入 running 后，
上传并启动 run_autodl_chain（02→03→03b→04）。

运行位置：旧 Oracle 129.158.235.58
成功后写「当日」完成/占用标记（state/daily/YYYY-MM-DD.json），避免同一天重复计费；
次日可再跑。仍会写兼容用 SUCCESS.lock（内容带日期），但抢卡门禁以按天标记为准。
保存 SSH 密钥文件（0600），可选上传脚本并启动 run_autodl_chain（02→03→04）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.autodl_client import AutoDLClient, AutoDLError, build_create_body, gpu_candidates, gpu_matches
from pipeline.config import autodl_token, is_dry_run, load_config, resolve_path
from pipeline.logging_util import setup_logger
from pipeline.daily_plan import date_key, day_blocks_grab, load_daily_marker, write_daily_marker
from pipeline.state import load_state, save_state, update_section, write_lock, write_secrets_file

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
        log.info("dry-run: 将 SCP 工程到 AutoDL %s 并启动 scripts/run_autodl_chain.py (02→03→04)", remote)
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
        # 启动整链 02→03→04（后台）。live 时传 --live，使配置允许时继续生成与发布。
        live_flag = "--live" if cfg.get("_chain_live") else "--dry-run"
        cmd = (
            f"cd {remote} && mkdir -p {remote}/state && "
            f"nohup python3 scripts/run_autodl_chain.py --config {remote}/config.yaml {live_flag} "
            f"> {remote}/state/chain.log 2>&1 &"
        )
        code, out, err = run(client, cmd)
        log.info("远程启动部署 exit=%s out=%s err=%s", code, out[:200], err[:200])
    finally:
        client.close()



def autodlctl_bin(cfg_autodl: dict) -> Path:
    raw = str(cfg_autodl.get("autodlctl_bin") or "").strip()
    if raw:
        return Path(raw)
    return Path("/workspace/tools/autodlctl-venv/bin/autodlctl")


def autodlctl_storage(cfg_autodl: dict) -> Path:
    raw = str(cfg_autodl.get("autodlctl_storage_state") or "").strip()
    if raw:
        return Path(raw)
    return Path("/workspace/opendoremi-autodl-pipeline/.autodl/storage_state.json")


def run_autodlctl(cfg_autodl: dict, args: list[str]) -> dict:
    """调用浏览器自动化工具 autodlctl。输出是 JSON。不记录登录态内容。"""
    bin_path = autodlctl_bin(cfg_autodl)
    if not bin_path.is_file():
        raise AutoDLError("AutodlctlMissing", f"找不到 autodlctl: {bin_path}")
    storage = autodlctl_storage(cfg_autodl)
    cmd = [str(bin_path), *args, "--storage-state", str(storage), "--headless", "true"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    stdout = (proc.stdout or "").strip()
    try:
        payload = json.loads(stdout) if stdout else {}
    except json.JSONDecodeError as e:
        raise AutoDLError("AutodlctlBadJson", f"autodlctl 输出不是 JSON，exit={proc.returncode}") from e
    if not isinstance(payload, dict):
        raise AutoDLError("AutodlctlBadJson", "autodlctl 输出不是对象")
    return payload


def list_classic_via_autodlctl(cfg_autodl: dict) -> list[dict]:
    storage = autodlctl_storage(cfg_autodl)
    if not storage.is_file():
        raise AutoDLError(
            "AutodlctlNoLogin",
            f"autodlctl 还没有保存的网页登录态: {storage}。需要先在浏览器登录 AutoDL 控制台并保存 storage state。",
        )
    payload = run_autodlctl(cfg_autodl, ["list"])
    if payload.get("success") is False:
        reason = str(payload.get("reason") or "list failed")
        raise AutoDLError("AutodlctlListFailed", reason)
    instances = payload.get("instances")
    if isinstance(instances, list):
        return [x for x in instances if isinstance(x, dict)]
    return []


def autodl_cli_bin(cfg_autodl: dict) -> Path:
    raw = str(cfg_autodl.get("cli_bin") or "").strip()
    if raw:
        return Path(raw)
    return Path("/workspace/tools/autodl-cli/node_modules/.bin/autodl")


def run_autodl_cli(cfg_autodl: dict, args: list[str]) -> dict:
    """调用 autodl-cli，解析 --json。不把 Token 写进日志。"""
    bin_path = autodl_cli_bin(cfg_autodl)
    if not bin_path.is_file():
        raise AutoDLError("CliMissing", f"找不到 autodl-cli: {bin_path}")
    env = os.environ.copy()
    if not env.get("AUTODL_TOKEN", "").strip():
        tok = autodl_token()
        if tok:
            env["AUTODL_TOKEN"] = tok
    cmd = [str(bin_path), *args, "--json", "--no-sweep", "--lang", "zh"]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=90)
    stdout = (proc.stdout or "").strip()
    try:
        payload = json.loads(stdout) if stdout else {}
    except json.JSONDecodeError as e:
        raise AutoDLError("CliBadJson", f"autodl-cli 输出不是 JSON，exit={proc.returncode}") from e
    if proc.returncode != 0 or payload.get("ok") is False:
        err = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(err, dict):
            msg = f"{err.get('code')}: {err.get('message')}"
        else:
            msg = f"exit={proc.returncode}"
        raise AutoDLError("CliFailed", f"autodl-cli {' '.join(args)} 失败: {msg}")
    return payload if isinstance(payload, dict) else {}


def list_via_autodl_cli(cfg_autodl: dict) -> list[dict]:
    payload = run_autodl_cli(cfg_autodl, ["ls"])
    data = payload.get("data")
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict) and isinstance(data.get("list"), list):
        return [x for x in data["list"] if isinstance(x, dict)]
    return []


def list_all_instances(client: AutoDLClient, cfg_autodl: dict | None = None) -> list[dict]:
    """优先用 autodl-cli 列实例。autodl-cli 与官方开放 API 一样只覆盖 Pro，普通容器不在列表里。"""
    if cfg_autodl is not None and cfg_autodl.get("use_autodl_cli", True):
        items = list_via_autodl_cli(cfg_autodl)
        log.info("autodl-cli ls 返回 %d 个实例", len(items))
        return items
    items: list[dict] = []
    page = 1
    while page <= 20:
        data = client.list_instances(page_index=page, page_size=50) or {}
        batch = data.get("list") if isinstance(data, dict) else None
        if not isinstance(batch, list) or not batch:
            break
        items.extend(x for x in batch if isinstance(x, dict))
        total = int(data.get("result_total") or 0)
        if total and len(items) >= total:
            break
        if len(batch) < 50:
            break
        page += 1
    return items


def pick_existing_instance(items: list[dict]) -> dict | None:
    """已有实例优先：先选 running，再选其它状态（关机的拿来开机）。"""
    usable = [it for it in items if str(it.get("uuid") or "").strip()]
    if not usable:
        return None
    running = [it for it in usable if str(it.get("status") or "").lower() == "running"]
    if running:
        return running[0]
    return usable[0]


def attempt_grab(client: AutoDLClient | None, cfg: dict, dry: bool) -> tuple[str | None, dict | None, str | None]:
    """同一轮里：先查已有 Pro 实例，有则开机；没有才创建。

    返回 (instance_uuid, snapshot, error_kind) error_kind in None|no_stock|error|dry_run.
    """
    ad = cfg["autodl"]
    if dry:
        log.info("dry-run: 将先列出 Pro 实例；有实例则 power_on，没有才 create（3090-48G 然后 4090-48G）")
        return None, None, "dry_run"

    assert client is not None
    existing = pick_existing_instance(list_all_instances(client, ad))
    if existing is not None:
        uuid = str(existing.get("uuid") or "").strip()
        status = str(existing.get("status") or "")
        log.info("发现已有 Pro 实例 uuid=%s status=%s，走开机而不是新建", uuid, status)
        if status.lower() != "running":
            if ad.get("use_autodl_cli", True):
                run_autodl_cli(ad, ["start", uuid, "--wait"])
                log.info("已通过 autodl-cli 请求开机 uuid=%s", uuid)
            else:
                client.power_on(uuid, payload="gpu")
                log.info("已请求开机 uuid=%s", uuid)
        wait_running(client, uuid)
        snap = client.snapshot(uuid)
        return uuid, snap, None

    if ad.get("use_autodlctl", True):
        classic = list_classic_via_autodlctl(ad)
        log.info("autodlctl list 返回 %d 个普通实例", len(classic))
        if classic:
            chosen = classic[0]
            ident = str(chosen.get("instance_id") or chosen.get("name") or chosen.get("container_id") or "").strip()
            status = str(chosen.get("status") or "")
            log.info("发现普通实例 ident=%s status=%s", ident, status or "未知")
            if not ident:
                raise AutoDLError("AutodlctlNoId", "普通实例列表里没有可用的实例名或实例 ID，未开机")
            # 先只列出并识别普通实例。确认能看到它之前，不点开机，避免误开或误计费。
            raise AutoDLError(
                "ClassicListed",
                f"autodlctl 已列出普通实例 ident={ident} status={status or '未知'}。尚未开机。",
            )

    allow_create = bool(ad.get("allow_pro_create", False))
    if not allow_create:
        raise AutoDLError(
            "NoClassicInstance",
            "没有可用的 Pro 实例，autodlctl 也没有列出普通实例，因此本轮不创建 Pro。",
        )

    log.info("没有已有实例，且允许创建 Pro，尝试创建")

    candidates = gpu_candidates(ad)
    errors: list[str] = []
    for cand in candidates:
        ad_try = dict(ad)
        ad_try["gpu_spec_uuid"] = cand["gpu_spec_uuid"]
        body = build_create_body(ad_try)
        if "REPLACE" in str(body.get("image_uuid", "")):
            raise ValueError("请先在 config.yaml 填入真实 image_uuid")
        log.info("尝试创建 GPU=%s spec=%s", cand.get("name") or cand["gpu_spec_uuid"], cand["gpu_spec_uuid"])
        try:
            uuid = client.create_instance(body)
        except AutoDLError as e:
            errors.append(f"{cand.get('name') or cand['gpu_spec_uuid']}: {e}")
            log.warning("创建失败 GPU=%s: %s", cand.get("name") or cand["gpu_spec_uuid"], e)
            continue
        wait_running(client, uuid)
        snap = client.snapshot(uuid)
        snap = dict(snap)
        snap["_requested_gpu_spec_uuid"] = cand["gpu_spec_uuid"]
        snap["_requested_gpu_name"] = cand.get("name") or cand["gpu_spec_uuid"]
        return uuid, snap, None
    if errors:
        raise AutoDLError("CreateFailed", "；".join(errors))
    raise AutoDLError("CreateFailed", "没有可尝试的 GPU 规格")


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    paths = cfg["paths"]
    state_path = resolve_path(paths["state_file"])
    lock_path = resolve_path(paths["lock_file"])

    daily_dir = resolve_path(paths.get("daily_dir", "state/daily"))
    day = date_key()
    marker = load_daily_marker(daily_dir, day)
    if day_blocks_grab(marker):
        log.info("今日按天标记已存在 status=%s，拒绝再次 create/power_on（防同日重复计费）", marker.get("status"))
        update_section(state_path, "grab", {"status": "locked"})
        return 0
    # 兼容：若存在「今日」SUCCESS.lock 也拒绝；跨日的旧锁不阻挡
    if Path(lock_path).exists():
        try:
            lock_txt = Path(lock_path).read_text(encoding="utf-8").strip()
        except OSError:
            lock_txt = ""
        if lock_txt.startswith(day) or f"date={day}" in lock_txt:
            log.info("今日 SUCCESS.lock 已存在，拒绝再次抢卡: %s", lock_txt[:80])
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
    expected = [
        c.get("expected_gpu_substring") or ""
        for c in gpu_candidates(cfg["autodl"])
        if (c.get("expected_gpu_substring") or "").strip()
    ] or [cfg["autodl"].get("expected_gpu_substring", "3090")]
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
                write_lock(lock_path, f"{day}:mismatch:{uuid}:{alias}")
                write_daily_marker(
                    daily_dir,
                    {
                        "date": day,
                        "status": "mismatch",
                        "instance_uuid": uuid,
                        "gpu_alias": alias,
                        "billing_started": True,
                    },
                    day,
                )
                return 3

            write_lock(lock_path, f"{day}:{uuid}")
            write_daily_marker(
                daily_dir,
                {
                    "date": day,
                    "status": "grabbed",
                    "instance_uuid": uuid,
                    "gpu_alias": alias,
                    "billing_started": True,
                },
                day,
            )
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
            cfg = dict(cfg)
            cfg["_chain_live"] = True  # 已是 live 抢卡成功路径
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
        marker2 = load_daily_marker(daily_dir, day)
        if day_blocks_grab(marker2) and (marker2 or {}).get("status") in {"grabbed", "done", "mismatch"}:
            return 0
        sleep_s = interval + random.uniform(0, jitter)
        log.info("休眠 %.1fs 后重试", sleep_s)
        time.sleep(sleep_s)


if __name__ == "__main__":
    raise SystemExit(main())
