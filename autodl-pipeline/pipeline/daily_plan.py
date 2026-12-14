"""每日计划：风格筛选、按天完成锁、超时关机决策。

风格关键词匹配 jobs[].caption（已有歌词任务），不编造歌词。
下列默认值是工程默认，不是 Tom 指定的。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SHANGHAI = timezone(timedelta(hours=8), name="Asia/Shanghai")

# 工程默认：按上海时区周一=0 … 周日=6 轮换；均取自现有 jobs caption 常见片段
DEFAULT_STYLE_BY_WEEKDAY: dict[int, list[str]] = {
    0: ["mandopop", "mandarin pop"],
    1: ["indie pop", "mandarin indie"],
    2: ["folk pop", "mandarin folk"],
    3: ["pop rock", "mandarin pop rock"],
    4: ["city pop", "mandarin city pop"],
    5: ["r&b", "mandarin r&b", "chinese r&b"],
    6: ["acoustic", "mandarin acoustic"],
}

DEFAULT_GENERATE_COUNT = 4
DEFAULT_PUBLISH_COUNT = 2
DEFAULT_TIMEOUT_HOURS = 6.0
DEFAULT_SCHEDULE_TIME = "02:30"  # Asia/Shanghai，每天一次


def now_shanghai(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(SHANGHAI)
    if now.tzinfo is None:
        return now.replace(tzinfo=SHANGHAI)
    return now.astimezone(SHANGHAI)


def date_key(now: datetime | None = None) -> str:
    return now_shanghai(now).strftime("%Y-%m-%d")


def daily_dir(base: str | Path) -> Path:
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


def daily_marker_path(base: str | Path, day: str | None = None) -> Path:
    return daily_dir(base) / f"{day or date_key()}.json"


def load_daily_marker(base: str | Path, day: str | None = None) -> dict[str, Any] | None:
    path = daily_marker_path(base, day)
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_daily_marker(base: str | Path, data: dict[str, Any], day: str | None = None) -> Path:
    path = daily_marker_path(base, day or data.get("date"))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(data)
    payload.setdefault("date", day or date_key())
    payload["updated_at"] = now_shanghai().strftime("%Y-%m-%dT%H:%M:%S+08:00")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def day_blocks_grab(marker: dict[str, Any] | None) -> bool:
    """同一天已抢到/计费/完成/超时 → 拒绝再次 create/power_on。

    status=started 仅表示已筛 jobs，尚未计费，允许继续抢卡。
    """
    if not marker:
        return False
    return marker.get("status") in {
        "grabbed",
        "running",
        "done",
        "timeout",
        "mismatch",
        "error_billed",
    }


def style_keywords_for_day(cfg_daily: dict[str, Any] | None, now: datetime | None = None) -> list[str]:
    cfg = cfg_daily or {}
    fixed = cfg.get("style_keywords") or []
    if fixed:
        return [str(x).strip().lower() for x in fixed if str(x).strip()]
    by_wd = cfg.get("style_by_weekday") or DEFAULT_STYLE_BY_WEEKDAY
    # YAML may stringify keys
    n = now_shanghai(now)
    wd = n.weekday()
    raw = by_wd.get(wd, by_wd.get(str(wd), DEFAULT_STYLE_BY_WEEKDAY[wd]))
    return [str(x).strip().lower() for x in (raw or []) if str(x).strip()]


def filter_jobs_by_style(
    jobs: list[dict[str, Any]],
    style_keywords: list[str],
    *,
    limit: int = 0,
) -> list[dict[str, Any]]:
    """按 caption 包含任一风格关键词筛选；无匹配时返回空列表（不编造）。"""
    if not style_keywords:
        selected = list(jobs)
    else:
        selected = []
        for j in jobs:
            cap = str(j.get("caption") or "").lower()
            if any(k in cap for k in style_keywords):
                selected.append(j)
    if limit and limit > 0:
        return selected[:limit]
    return selected


def caption_style_bucket(job: dict[str, Any]) -> str:
    cap = str(job.get("caption") or "").lower()
    first = cap.split(",")[0].strip()
    return first or "unknown"


def diversify_jobs(jobs: list[dict[str, Any]], limit: int = 0) -> list[dict[str, Any]]:
    """按 caption 首个风格标签轮询抽取，让同一批里的风格尽量不重复。"""
    buckets: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for j in jobs:
        b = caption_style_bucket(j)
        if b not in buckets:
            buckets[b] = []
            order.append(b)
        buckets[b].append(j)
    picked: list[dict[str, Any]] = []
    idx = {b: 0 for b in order}
    target = limit if limit and limit > 0 else len(jobs)
    while len(picked) < target and any(idx[b] < len(buckets[b]) for b in order):
        for b in order:
            if idx[b] < len(buckets[b]):
                picked.append(buckets[b][idx[b]])
                idx[b] += 1
                if len(picked) >= target:
                    break
    return picked


def parse_schedule_time(hhmm: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", (hhmm or "").strip())
    if not m:
        raise ValueError(f"非法 schedule_time: {hhmm!r}，期望 HH:MM")
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise ValueError(f"非法 schedule_time: {hhmm!r}")
    return h, mi


def decide_shutdown(
    *,
    pipeline_completed: bool,
    timed_out: bool,
    dry_run: bool,
    instance_uuid: str | None,
) -> str:
    """返回关机决策码（供编排与测试）。

    dry_run_power_off — 只记录「将调用 power_off」，不请求 API
    power_off — live 应调用 POST /api/v1/dev/instance/pro/power_off
    skip_no_instance — 无实例 uuid
    wait — 尚未完成且未超时
    """
    if not instance_uuid and not dry_run:
        # dry-run 允许无 uuid，仍记录计划关机
        if not (pipeline_completed or timed_out):
            return "wait"
        return "skip_no_instance"
    if not (pipeline_completed or timed_out):
        return "wait"
    if dry_run:
        return "dry_run_power_off"
    if not instance_uuid:
        return "skip_no_instance"
    return "power_off"


def daily_defaults_from_config(cfg: dict[str, Any]) -> dict[str, Any]:
    d = cfg.get("daily") or {}
    return {
        "generate_count": int(d.get("generate_count", DEFAULT_GENERATE_COUNT)),
        "publish_count": int(d.get("publish_count", DEFAULT_PUBLISH_COUNT)),
        "timeout_hours": float(d.get("timeout_hours", DEFAULT_TIMEOUT_HOURS)),
        "schedule_time": str(d.get("schedule_time", DEFAULT_SCHEDULE_TIME)),
        "style_keywords": style_keywords_for_day(d),
        "defaults_note": "工程默认，非 Tom 指定；请在 config.yaml 的 daily 段修改",
    }
