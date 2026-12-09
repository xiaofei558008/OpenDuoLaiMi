"""检测并剪掉音频末尾「当前音乐由AI生成」类口播。检测不到则原样返回（no-op）。

逻辑对齐 /workspace/aimusic/aitrim.py：静音+短语音特征；ACE-Step 通常不含该提示。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import Any


def _dur(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True,
        text=True,
        check=False,
    )
    return float(out.stdout.strip() or 0)


def _silences(path: str, noise: str = "-35dB", d: float = 0.4) -> list[tuple[float, float | None]]:
    err = subprocess.run(
        ["ffmpeg", "-i", path, "-af", f"silencedetect=n={noise}:d={d}", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return list(zip(st, en + [None] * (len(st) - len(en))))


def find_notice(path: str) -> tuple[float, float] | None:
    try:
        D = _dur(path)
        sil = _silences(path)
    except Exception:
        return None
    for i in range(len(sil) - 1, -1, -1):
        s, e = sil[i]
        if e is None or e < D - 8:
            continue
        if e - s < 2.0:
            continue
        nxt = sil[i + 1][0] if i + 1 < len(sil) else D
        if 0.8 <= nxt - e <= 4.0 and D - e <= 6.0:
            return s, e
    return None


def strip_ai_notice(path: str, keep_orig: bool = True, fade: float = 0.3, bitrate: str = "320k") -> dict[str, Any] | None:
    """若无提示则返回 None（调用方可视为 no-op）。"""
    found = find_notice(path)
    if not found:
        return None
    cut, nstart = found
    end = cut + fade
    root, ext = os.path.splitext(path)
    orig = root + ".orig" + ext
    if keep_orig and not os.path.exists(orig):
        shutil.copy2(path, orig)
    src = orig if os.path.exists(orig) else path
    tmp = path + ".tmp" + ext
    codec = "libmp3lame" if ext.lower() == ".mp3" else "libopus"
    br_arg = ["-b:a", bitrate]
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", src, "-t", f"{end:.3f}", "-af", f"afade=t=out:st={end-fade:.3f}:d={fade}", "-c:a", codec, *br_arg, "-map_metadata", "0", tmp],
        check=True,
    )
    os.replace(tmp, path)
    return {"cut_from": round(end, 3), "notice_start": round(nstart, 3), "new_duration": round(_dur(path), 3)}
