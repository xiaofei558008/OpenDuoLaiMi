"""4 小时钉钉进度调度辅助。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

SHANGHAI = timezone(timedelta(hours=8), name="Asia/Shanghai")


def now_shanghai(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(SHANGHAI)
    if now.tzinfo is None:
        return now.replace(tzinfo=SHANGHAI)
    return now.astimezone(SHANGHAI)


def next_slot(last_sent: datetime | None, interval_hours: float = 4.0, now: datetime | None = None) -> datetime:
    """若从未发送，返回 now；否则返回 last_sent + interval。"""
    n = now_shanghai(now)
    if last_sent is None:
        return n
    ls = now_shanghai(last_sent)
    return ls + timedelta(hours=interval_hours)


def due(last_sent: datetime | None, interval_hours: float = 4.0, now: datetime | None = None) -> bool:
    n = now_shanghai(now)
    return n >= next_slot(last_sent, interval_hours, n)


def parse_iso_shanghai(s: str | None) -> datetime | None:
    if not s:
        return None
    text = s.strip()
    # accept ...+08:00
    try:
        if text.endswith("Z"):
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        else:
            dt = datetime.fromisoformat(text)
        return now_shanghai(dt)
    except ValueError:
        return None


def seconds_until_next(last_sent: datetime | None, interval_hours: float = 4.0, now: datetime | None = None) -> float:
    n = now_shanghai(now)
    nxt = next_slot(last_sent, interval_hours, n)
    return max(0.0, (nxt - n).total_seconds())
