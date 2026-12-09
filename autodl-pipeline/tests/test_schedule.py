from __future__ import annotations

from datetime import datetime, timedelta

from pipeline.schedule import SHANGHAI, due, next_slot, seconds_until_next


def test_four_hour_schedule():
    t0 = datetime(2026, 12, 9, 12, 0, 0, tzinfo=SHANGHAI)
    assert due(None, 4, now=t0) is True
    assert next_slot(None, 4, now=t0) == t0

    last = t0
    assert due(last, 4, now=t0 + timedelta(hours=3, minutes=59)) is False
    assert due(last, 4, now=t0 + timedelta(hours=4)) is True
    assert due(last, 4, now=t0 + timedelta(hours=4, minutes=1)) is True

    nxt = next_slot(last, 4, now=t0)
    assert nxt == t0 + timedelta(hours=4)
    remain = seconds_until_next(last, 4, now=t0 + timedelta(hours=2))
    assert abs(remain - 2 * 3600) < 1
