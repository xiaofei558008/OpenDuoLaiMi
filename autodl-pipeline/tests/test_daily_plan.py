from __future__ import annotations

from datetime import datetime

from pipeline.daily_plan import (
    SHANGHAI,
    day_blocks_grab,
    decide_shutdown,
    filter_jobs_by_style,
    load_daily_marker,
    style_keywords_for_day,
    write_daily_marker,
)


def test_filter_jobs_by_style_matches_caption():
    jobs = [
        {"id": "a", "caption": "mandopop, autumn acoustic pop", "lyrics": "x"},
        {"id": "b", "caption": "indie pop, dreamy guitars", "lyrics": "y"},
        {"id": "c", "caption": "chinese r&b, soft pads", "lyrics": "z"},
    ]
    got = filter_jobs_by_style(jobs, ["indie pop"], limit=10)
    assert [j["id"] for j in got] == ["b"]
    got2 = filter_jobs_by_style(jobs, ["mandopop", "r&b"], limit=1)
    assert len(got2) == 1
    assert got2[0]["id"] in {"a", "c"}


def test_style_by_weekday_defaults():
    monday = datetime(2026, 12, 7, 12, 0, tzinfo=SHANGHAI)  # Monday
    keys = style_keywords_for_day({}, now=monday)
    assert any("pop" in k for k in keys)
    fixed = style_keywords_for_day({"style_keywords": ["guofeng pop"]}, now=monday)
    assert fixed == ["guofeng pop"]


def test_daily_marker_blocks_second_grab_same_day(tmp_path):
    base = tmp_path / "daily"
    assert day_blocks_grab(None) is False
    write_daily_marker(base, {"date": "2026-12-09", "status": "started"}, "2026-12-09")
    assert day_blocks_grab(load_daily_marker(base, "2026-12-09")) is False
    write_daily_marker(base, {"date": "2026-12-09", "status": "done"}, "2026-12-09")
    assert day_blocks_grab(load_daily_marker(base, "2026-12-09")) is True
    # next day ok
    assert day_blocks_grab(load_daily_marker(base, "2026-12-10")) is False


def test_decide_shutdown_dry_run_and_timeout():
    assert (
        decide_shutdown(pipeline_completed=True, timed_out=False, dry_run=True, instance_uuid=None)
        == "dry_run_power_off"
    )
    assert (
        decide_shutdown(pipeline_completed=False, timed_out=True, dry_run=True, instance_uuid="pro-x")
        == "dry_run_power_off"
    )
    assert (
        decide_shutdown(pipeline_completed=False, timed_out=False, dry_run=False, instance_uuid="pro-x")
        == "wait"
    )
    assert (
        decide_shutdown(pipeline_completed=True, timed_out=False, dry_run=False, instance_uuid="pro-x")
        == "power_off"
    )
