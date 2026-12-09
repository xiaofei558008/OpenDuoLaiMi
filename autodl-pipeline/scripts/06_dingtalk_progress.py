#!/usr/bin/env python3
"""脚本6：在旧 Oracle 上每 4 小时汇总进展并发钉钉群（默认 dry-run 只写草稿）。

通过 SSH/SCP 从 AutoDL 拉取 pipeline_state.json；拉不到则在报告里标明不可达，不编造数字。
凭证：secrets/dingtalk.json（不入库），支持加签 webhook。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import is_dry_run, load_config, resolve_path
from pipeline.dingtalk import load_dingtalk_secrets, send_markdown
from pipeline.logging_util import setup_logger
from pipeline.schedule import due, parse_iso_shanghai, seconds_until_next
from pipeline.state import load_state, update_section

log = setup_logger("dingtalk_progress")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="钉钉进展（4 小时）")
    p.add_argument("--config", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--force", action="store_true", help="忽略 4 小时间隔")
    p.add_argument("--skip-pull", action="store_true", help="不拉取 AutoDL，只用本地状态")
    return p.parse_args()


def pull_autodl_state(cfg: dict, dry: bool) -> tuple[dict | None, str]:
    """返回 (state_or_None, note)."""
    if dry:
        return None, "dry-run：未 SSH 拉取 AutoDL 状态"
    secrets_path = resolve_path(cfg["paths"]["ssh_secrets_file"])
    if not secrets_path.exists():
        return None, "无 AutoDL SSH 机密文件，无法拉取远端状态"
    try:
        sec = json.loads(secrets_path.read_text(encoding="utf-8"))
    except Exception as e:
        return None, f"读取 SSH 机密失败: {e}"
    host, port, password = sec.get("proxy_host"), sec.get("ssh_port"), sec.get("root_password")
    if not host or not port or not password:
        return None, "SSH 机密缺 host/port/password"
    remote_state = f"{cfg['autodl']['remote_project_dir'].rstrip('/')}/state/pipeline_state.json"
    pull_dir = resolve_path(cfg["paths"].get("status_pull_dir", "state/pulled"))
    pull_dir.mkdir(parents=True, exist_ok=True)
    local_copy = pull_dir / "pipeline_state.json"
    try:
        from pipeline.ssh_util import connect

        import paramiko

        client = connect(host, int(port), "root", password=password)
        try:
            sftp = client.open_sftp()
            sftp.get(remote_state, str(local_copy))
            sftp.close()
        finally:
            client.close()
        return load_state(local_copy), f"已从 AutoDL 拉取 {remote_state}"
    except Exception as e:
        return None, f"AutoDL 不可达或拉取失败: {e}"


def render_markdown(local_st: dict, remote_st: dict | None, pull_note: str) -> str:
    st = remote_st or local_st
    grab = st.get("grab", {})
    deploy = st.get("deploy", {})
    gen = st.get("generate", {})
    pub = st.get("publish", {})
    wd = st.get("watchdog", {})
    lines = [
        "### OpenDoremi AutoDL 流水线进展",
        "",
        f"- 状态更新时间: `{st.get('updated_at') or '未知'}`（Asia/Shanghai）",
        f"- 远端状态: {pull_note}",
        "",
        "#### 抢卡",
        f"- 状态: **{grab.get('status')}**",
        f"- 模式: {grab.get('mode')}",
        f"- 实例: `{grab.get('instance_uuid') or '-'}`",
        f"- GPU: {grab.get('gpu_alias') or '-'}",
        f"- 计费已开始: {grab.get('billing_started')}",
        f"- 尝试次数: {grab.get('attempts')}",
    ]
    if grab.get("mismatch_reason"):
        lines.append(f"- ⚠ 不匹配: {grab['mismatch_reason']}")
    if grab.get("last_error"):
        lines.append(f"- 最近错误: {grab['last_error']}")
    lines += [
        "",
        "#### 部署 ACE-Step",
        f"- 状态: **{deploy.get('status')}**",
        f"- profile: {deploy.get('profile')}",
        f"- VRAM: {deploy.get('vram_gb')}",
        f"- 说明: {deploy.get('message') or '-'}",
        "",
        "#### 生成",
        f"- 状态: **{gen.get('status')}**",
        f"- 进度: {gen.get('jobs_done', 0)} / {gen.get('jobs_total', 0)}",
        f"- 当前: {gen.get('current_id') or '-'}",
        f"- 错误: {gen.get('last_error') or '-'}",
        "",
        "#### 发布",
    ]
    for sid in ("opendoremi", "openduolaimi"):
        site = pub.get(sid) or {}
        lines.append(
            f"- {sid}: **{site.get('status', 'pending')}** uploaded={site.get('uploaded', 0)} {site.get('message') or ''}"
        )
    lines += [
        "",
        "#### 看护",
        f"- 状态: **{wd.get('status')}**",
        f"- 磁盘: {wd.get('disk_percent')}%",
        f"- GPU 利用率: {wd.get('gpu_util')}",
        f"- 告警: {', '.join(wd.get('alerts') or []) or '无'}",
        f"- 生成重启次数: {wd.get('generate_restarts', 0)}",
        "",
        "> 本消息由脚本6定时汇总；默认 dry-run 时只写本地草稿不发送。",
    ]
    if remote_st is None and "不可达" in pull_note:
        lines.insert(4, "- ⚠ **AutoDL 状态不可达，下列数字可能过期或仅来自旧 Oracle 本地状态**")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    state_path = resolve_path(cfg["paths"]["state_file"])
    local_st = load_state(state_path)
    interval = float(cfg.get("dingtalk", {}).get("interval_hours", 4))

    last = parse_iso_shanghai((local_st.get("dingtalk") or {}).get("last_sent_at"))
    if not args.force and not due(last, interval):
        remain = seconds_until_next(last, interval)
        log.info("未到发送间隔，还需 %.0f 秒（间隔 %sh）", remain, interval)
        return 0

    remote_st = None
    pull_note = "使用本地状态（--skip-pull）"
    if not args.skip_pull:
        remote_st, pull_note = pull_autodl_state(cfg, dry=dry)
        if dry:
            # in dry-run prefer local state which tests/scripts already updated
            pull_note = "dry-run：未拉取 AutoDL，使用本地 pipeline_state.json"

    md = render_markdown(local_st, remote_st, pull_note)
    draft = resolve_path(cfg["paths"].get("dingtalk_draft", "state/dingtalk_last.md"))
    title = cfg.get("dingtalk", {}).get("title", "OpenDoremi AutoDL 流水线进展")

    secrets = None
    secrets_file = resolve_path(cfg.get("dingtalk", {}).get("secrets_file", "secrets/dingtalk.json"))
    if not dry:
        try:
            secrets = load_dingtalk_secrets(secrets_file)
        except Exception as e:
            log.error("无法加载钉钉凭证: %s", e)
            update_section(state_path, "dingtalk", {"last_ok": False, "last_draft_path": str(draft)})
            draft.write_text(md, encoding="utf-8")
            return 2
    else:
        # still write draft without loading secrets if missing
        if secrets_file.exists():
            try:
                secrets = load_dingtalk_secrets(secrets_file)
            except Exception:
                secrets = {"webhook": "https://example.invalid/dry-run"}
        else:
            secrets = {"webhook": "https://example.invalid/dry-run", "keyword": "OpenDoremi"}

    result = send_markdown(secrets, title, md, dry_run=dry, draft_path=draft)
    update_section(
        state_path,
        "dingtalk",
        {
            "last_sent_at": time_stamp() if result.get("ok") and not dry else (local_st.get("dingtalk") or {}).get("last_sent_at"),
            "last_draft_path": str(draft),
            "last_ok": bool(result.get("ok")),
        },
    )
    # dry-run also records draft time for schedule tests via separate field
    if dry and result.get("ok"):
        update_section(state_path, "dingtalk", {"last_draft_path": str(draft)})
    log.info("进展处理完成 dry_run=%s ok=%s draft=%s", dry, result.get("ok"), draft)
    return 0 if result.get("ok") else 1


def time_stamp() -> str:
    import time

    return time.strftime("%Y-%m-%dT%H:%M:%S+08:00")


if __name__ == "__main__":
    raise SystemExit(main())
