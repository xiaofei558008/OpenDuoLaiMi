#!/usr/bin/env python3
"""check_lyrics.py — 歌词文件与时间戳检查（发布前 / 对齐后质检）。

检查一首歌的目录，或一个 songs 目录下的所有歌曲子目录：

1. 必需文件齐全：lyrics.txt、lyrics.json、lyrics.lrc、lyrics_v1.json；JSON / LRC 语法合法。
2. 已配时间戳的歌词行与 lyrics.txt 的演唱行一致（[verse]、[chorus]、[intro] 等段落标签不算演唱行），
   不允许多出来的行（invented）或缺失的行（dropped）。
3. 时间戳非负、单调（start <= end，各行 start 不递减）、不超过真实音频时长
   （目录里有 song.opus / song.mp3 / song.wav / song.flac / song.m4a 时用 ffprobe 读取），
   并识别明显伪造的时间戳：均匀切片、全部挤在 0.0s。
4. 质量指标：行覆盖率、时间轴覆盖比例（duration ratio）、可疑的大间隔 / 重叠、过短或过长的行。

输出结构化 JSON 摘要；发现 error 级问题时退出码为 1（--strict 时 warning 也算失败），
方便流水线在发布前拦截对不齐的歌词。只用 Python 标准库；读取音频时长需要 ffprobe。

用法：
  python3 check_lyrics.py SONG_DIR
  python3 check_lyrics.py SONGS_DIR --batch            # 或直接给 songs 根目录，会自动识别
  python3 check_lyrics.py SONGS_DIR --summary-out report.json --quiet
  python3 check_lyrics.py SONG_DIR --align-check        # 额外的对齐质量检查（更严格的覆盖率/间隔）
  python3 check_lyrics.py SONG_DIR --audio /path/song.opus

退出码：0 = 通过；1 = 有问题；2 = 用法或输入路径错误。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import unicodedata
from pathlib import Path

REQUIRED = ("lyrics.txt", "lyrics.json", "lyrics.lrc", "lyrics_v1.json")
AUDIO_NAMES = ("song.opus", "song.mp3", "song.wav", "song.flac", "song.m4a", "song.ogg")

# [verse] [chorus] [intro] [pre-chorus] [bridge] [outro] [主歌] ... 整行都是方括号内容即段落标签
SECTION_RE = re.compile(r"^[\[【][^\]】]*[\]】]$")
# LRC 时间标签 [mm:ss.xx] / [mm:ss.xxx] / [mm:ss]
LRC_TIME_RE = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
# LRC 元数据标签 [ti:] [ar:] [al:] [by:] [offset:] [length:] [re:] [ve:]
LRC_META_RE = re.compile(r"^\[(ti|ar|al|au|by|offset|length|re|ve|tool|#):[^\]]*\]\s*$", re.I)
# 行内逐字时间标签 <mm:ss.xx>（enhanced LRC）
LRC_WORD_RE = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")


def norm_text(s: str) -> str:
    """比较用的归一化：NFKC、去掉所有空白。标点和大小写保留，避免掩盖真实差异。"""
    s = unicodedata.normalize("NFKC", str(s))
    return re.sub(r"\s+", "", s)


def parse_lyrics_txt(text: str) -> list[str]:
    out = []
    for raw in text.splitlines():
        t = raw.strip().lstrip("\ufeff").strip()
        if not t or SECTION_RE.match(t):
            continue
        out.append(t)
    return out


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    if isinstance(v, str):
        try:
            f = float(v.strip())
            return f if math.isfinite(f) else None
        except ValueError:
            return None
    return None


class Report:
    def __init__(self, song_dir: Path):
        self.d = song_dir
        self.issues: list[dict] = []
        self.metrics: dict = {}
        self.files: dict = {}

    def add(self, level: str, code: str, message: str, **extra):
        item = {"level": level, "code": code, "message": message}
        item.update(extra)
        self.issues.append(item)

    def error(self, code, message, **extra):
        self.add("error", code, message, **extra)

    def warn(self, code, message, **extra):
        self.add("warning", code, message, **extra)


def probe_duration(path: Path) -> float | None:
    if not shutil.which("ffprobe"):
        return None
    try:
        p = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=60,
        )
        v = float((p.stdout or "").strip())
        return v if math.isfinite(v) and v > 0 else None
    except Exception:
        return None


def find_audio(song_dir: Path, override: str | None) -> Path | None:
    if override:
        p = Path(override)
        return p if p.is_file() else None
    for n in AUDIO_NAMES:
        p = song_dir / n
        if p.is_file():
            return p
    return None


def load_json(rep: Report, name: str):
    p = rep.d / name
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError:
        rep.error("bad_encoding", f"{name} 不是 UTF-8", file=name)
    except json.JSONDecodeError as e:
        rep.error("bad_json", f"{name} JSON 语法错误: 第{e.lineno}行 第{e.colno}列 {e.msg}", file=name)
    except OSError as e:
        rep.error("read_error", f"{name} 读取失败: {e}", file=name)
    return None


def parse_timed_json(rep: Report, data) -> list[dict] | None:
    """lyrics.json：[{"start","end","text",...}]，也接受 {"lines":[...]}。"""
    if isinstance(data, dict) and isinstance(data.get("lines"), list):
        data = data["lines"]
    if not isinstance(data, list):
        rep.error("bad_schema", "lyrics.json 应为数组 [{\"start\",\"end\",\"text\"}]", file="lyrics.json")
        return None
    out = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            rep.error("bad_schema", f"lyrics.json 第{i + 1}项不是对象", file="lyrics.json", line=i + 1)
            continue
        st = _num(item.get("start"))
        en = _num(item.get("end"))
        tx = item.get("text")
        if st is None or en is None or not isinstance(tx, str):
            rep.error("bad_schema", f"lyrics.json 第{i + 1}项缺少合法的 start/end/text", file="lyrics.json", line=i + 1)
            continue
        out.append({"start": st, "end": en, "text": tx})
    return out


def parse_v1(rep: Report, data) -> list[dict] | None:
    """lyrics_v1.json：{"lines":[{"t","text"}]}。"""
    if isinstance(data, dict):
        lines = data.get("lines")
    else:
        lines = data
    if not isinstance(lines, list):
        rep.error("bad_schema", "lyrics_v1.json 应为 {\"lines\":[{\"t\",\"text\"}]}", file="lyrics_v1.json")
        return None
    out = []
    for i, item in enumerate(lines):
        if not isinstance(item, dict):
            rep.error("bad_schema", f"lyrics_v1.json 第{i + 1}项不是对象", file="lyrics_v1.json", line=i + 1)
            continue
        t = _num(item.get("t", item.get("start")))
        tx = item.get("text")
        if t is None or not isinstance(tx, str):
            rep.error("bad_schema", f"lyrics_v1.json 第{i + 1}项缺少合法的 t/text", file="lyrics_v1.json", line=i + 1)
            continue
        out.append({"t": t, "text": tx})
    return out


def parse_lrc(rep: Report, text: str) -> list[dict]:
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip().lstrip("\ufeff").strip()
        if not line or LRC_META_RE.match(line):
            continue
        stamps = []
        pos = 0
        while True:
            m = LRC_TIME_RE.match(line, pos)
            if not m:
                break
            mm, ss, frac = m.group(1), m.group(2), m.group(3)
            if int(ss) >= 60:
                rep.error("bad_lrc", f"lyrics.lrc 第{n}行秒数 >= 60", file="lyrics.lrc", line=n)
            f = int(frac) / (10 ** len(frac)) if frac else 0.0
            stamps.append(int(mm) * 60 + int(ss) + f)
            pos = m.end()
        if not stamps:
            rep.error("bad_lrc", f"lyrics.lrc 第{n}行没有合法时间标签: {line[:60]}", file="lyrics.lrc", line=n)
            continue
        body = LRC_WORD_RE.sub("", line[pos:]).strip()
        if SECTION_RE.match(body):
            rep.warn("lrc_section_tag", f"lyrics.lrc 第{n}行是段落标签 {body}", file="lyrics.lrc", line=n)
        for t in stamps:
            out.append({"t": t, "text": body})
    out.sort(key=lambda x: x["t"])
    return out


def compare_lines(rep: Report, label: str, expected: list[str], got: list[str], allow_dropped: bool):
    import difflib
    e = [norm_text(x) for x in expected]
    g = [norm_text(x) for x in got]
    if e == g:
        return len(g), 0, 0
    dropped = invented = 0
    sm = difflib.SequenceMatcher(None, e, g, autojunk=False)
    details = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag in ("delete", "replace"):
            dropped += i2 - i1
        if tag in ("insert", "replace"):
            invented += j2 - j1
        if len(details) < 8:
            details.append({"op": tag, "expected": expected[i1:i2][:4], "got": got[j1:j2][:4]})
    if invented:
        rep.error("invented_lines", f"{label} 有 {invented} 行不在 lyrics.txt 中或顺序不一致", file=label, detail=details)
    if dropped:
        if allow_dropped and not invented:
            rep.warn("dropped_lines", f"{label} 比 lyrics.txt 少 {dropped} 行", file=label, detail=details)
        else:
            rep.error("dropped_lines", f"{label} 比 lyrics.txt 少 {dropped} 行（或内容被改写）", file=label, detail=details)
    matched = sum(b.size for b in sm.get_matching_blocks())
    return matched, dropped, invented


def check_timing(rep: Report, lines: list[dict], duration: float | None, args) -> None:
    n = len(lines)
    if n == 0:
        rep.error("no_timed_lines", "lyrics.json 没有任何带时间戳的歌词行")
        return
    starts = [l["start"] for l in lines]
    ends = [l["end"] for l in lines]
    tol = args.tolerance

    neg = [i + 1 for i, l in enumerate(lines) if l["start"] < 0 or l["end"] < 0]
    if neg:
        rep.error("negative_time", f"{len(neg)} 行时间戳为负数", lines=neg[:10])
    bad_order = [i + 1 for i, l in enumerate(lines) if l["end"] < l["start"] - tol]
    if bad_order:
        rep.error("end_before_start", f"{len(bad_order)} 行 end < start", lines=bad_order[:10])
    nonmono = [i + 2 for i in range(n - 1) if starts[i + 1] < starts[i] - tol]
    if nonmono:
        rep.error("non_monotonic", f"{len(nonmono)} 处后一行 start 早于前一行", lines=nonmono[:10])

    if duration:
        over = [i + 1 for i, l in enumerate(lines) if l["end"] > duration + args.duration_slack or l["start"] > duration + args.duration_slack]
        if over:
            rep.error("beyond_duration", f"{len(over)} 行超出音频时长 {duration:.2f}s", lines=over[:10])

    # 全部挤在 0.0s
    zero = sum(1 for s in starts if abs(s) < 0.05)
    if n >= 3 and zero >= max(3, math.ceil(0.5 * n)):
        rep.error("collapsed_at_zero", f"{zero}/{n} 行 start 为 0.0s，时间戳疑似未对齐")
    zero_len = sum(1 for l in lines if l["end"] - l["start"] <= 0.01)
    if n >= 3 and zero_len >= max(3, math.ceil(0.5 * n)):
        rep.error("zero_length_lines", f"{zero_len}/{n} 行 start == end，时间戳疑似无效")
    if n >= 3 and len(set(round(s, 2) for s in starts)) == 1:
        rep.error("identical_starts", "所有行 start 相同，时间戳疑似无效")

    # 均匀切片：相邻 start 间隔几乎完全一致
    gaps = [starts[i + 1] - starts[i] for i in range(n - 1)]
    pos_gaps = [g for g in gaps if g > 0]
    if len(pos_gaps) >= 5:
        mean = statistics.fmean(pos_gaps)
        sd = statistics.pstdev(pos_gaps)
        cv = sd / mean if mean > 0 else 0.0
        rep.metrics["start_gap_cv"] = round(cv, 4)
        if cv < args.uniform_cv:
            rep.error("uniform_slicing", f"相邻行间隔几乎完全一致 (CV={cv:.4f})，疑似均匀切片而非真实对齐")
        durs = [l["end"] - l["start"] for l in lines]
        if len(set(round(x, 2) for x in durs)) == 1 and cv < 0.05:
            rep.error("uniform_slicing", "所有行时长相同且间隔一致，疑似均匀切片")

    # 间隔 / 重叠
    overlaps = []
    big_gaps = []
    for i in range(n - 1):
        ov = ends[i] - starts[i + 1]
        if ov > args.overlap_slack:
            overlaps.append({"line": i + 1, "overlap_sec": round(ov, 3)})
        gap = starts[i + 1] - ends[i]
        if gap > args.max_gap:
            big_gaps.append({"after_line": i + 1, "gap_sec": round(gap, 2)})
    if overlaps:
        rep.warn("overlaps", f"{len(overlaps)} 处相邻行重叠", detail=overlaps[:8])
    if big_gaps:
        lvl = rep.error if args.align_check and len(big_gaps) > max(2, n // 4) else rep.warn
        lvl("suspicious_gaps", f"{len(big_gaps)} 处相邻行间隔超过 {args.max_gap}s", detail=big_gaps[:8])

    short = [i + 1 for i, l in enumerate(lines) if 0 < l["end"] - l["start"] < args.min_line_sec]
    if short and len(short) >= max(2, n // 5):
        rep.warn("very_short_lines", f"{len(short)} 行时长小于 {args.min_line_sec}s", lines=short[:10])
    long_ = [i + 1 for i, l in enumerate(lines) if l["end"] - l["start"] > args.max_line_sec]
    if long_:
        rep.warn("very_long_lines", f"{len(long_)} 行时长超过 {args.max_line_sec}s", lines=long_[:10])

    rep.metrics["first_start"] = round(starts[0], 3)
    rep.metrics["last_end"] = round(max(ends), 3)
    if duration:
        span = max(ends) - min(starts[0], max(ends))
        rep.metrics["audio_duration"] = round(duration, 3)
        rep.metrics["timeline_ratio"] = round(max(ends) / duration, 4)
        rep.metrics["sung_span_ratio"] = round(span / duration, 4)
        if max(ends) / duration < args.min_timeline_ratio:
            rep.warn("low_timeline_ratio", f"最后一行结束于 {max(ends):.1f}s，仅占音频时长 {duration:.1f}s 的 {max(ends) / duration:.0%}")
        if starts[0] > max(args.late_first_line, 0.35 * duration):
            rep.warn("late_first_line", f"第一行从 {starts[0]:.1f}s 才开始")


def check_song(song_dir: Path, args) -> dict:
    rep = Report(song_dir)
    d = song_dir

    for name in REQUIRED:
        p = d / name
        ok = p.is_file() and p.stat().st_size > 0
        rep.files[name] = "ok" if ok else ("empty" if p.is_file() else "missing")
        if not ok:
            rep.error("missing_file" if not p.is_file() else "empty_file", f"{name} {'缺失' if not p.is_file() else '为空'}", file=name)

    expected: list[str] | None = None
    if rep.files["lyrics.txt"] == "ok":
        try:
            expected = parse_lyrics_txt((d / "lyrics.txt").read_text(encoding="utf-8-sig"))
            rep.metrics["lyrics_txt_lines"] = len(expected)
            if not expected:
                rep.error("empty_lyrics_txt", "lyrics.txt 去掉段落标签后没有演唱行")
        except UnicodeDecodeError:
            rep.error("bad_encoding", "lyrics.txt 不是 UTF-8", file="lyrics.txt")

    timed = None
    if rep.files["lyrics.json"] == "ok":
        data = load_json(rep, "lyrics.json")
        if data is not None:
            timed = parse_timed_json(rep, data)
    v1 = None
    if rep.files["lyrics_v1.json"] == "ok":
        data = load_json(rep, "lyrics_v1.json")
        if data is not None:
            v1 = parse_v1(rep, data)
    lrc = None
    if rep.files["lyrics.lrc"] == "ok":
        try:
            lrc = parse_lrc(rep, (d / "lyrics.lrc").read_text(encoding="utf-8-sig"))
        except UnicodeDecodeError:
            rep.error("bad_encoding", "lyrics.lrc 不是 UTF-8", file="lyrics.lrc")

    # 文本一致性
    if expected:
        for label, seq in (("lyrics.json", timed), ("lyrics.lrc", lrc), ("lyrics_v1.json", v1)):
            if seq is None:
                continue
            got = [x["text"] for x in seq if norm_text(x["text"])]
            matched, dropped, invented = compare_lines(rep, label, expected, got, args.allow_dropped)
            cov = matched / len(expected)
            rep.metrics[f"coverage_{label}"] = round(cov, 4)
            if args.align_check and cov < args.min_coverage and not (dropped or invented):
                rep.error("low_coverage", f"{label} 行覆盖率 {cov:.0%} 低于 {args.min_coverage:.0%}")
        if timed is not None:
            blank = [i + 1 for i, x in enumerate(timed) if not norm_text(x["text"])]
            if blank:
                rep.warn("blank_timed_lines", f"lyrics.json 有 {len(blank)} 行文本为空", lines=blank[:10])

    # 三种时间文件互相一致
    if timed is not None and lrc is not None and len(lrc) == len(timed):
        diff = [i + 1 for i in range(len(timed)) if abs(lrc[i]["t"] - timed[i]["start"]) > args.cross_tolerance]
        if diff:
            rep.warn("lrc_json_mismatch", f"{len(diff)} 行 lyrics.lrc 时间与 lyrics.json start 不一致", lines=diff[:10])
    elif timed is not None and lrc is not None:
        rep.error("lrc_json_count", f"lyrics.lrc 有 {len(lrc)} 行，lyrics.json 有 {len(timed)} 行")
    if timed is not None and v1 is not None and len(v1) == len(timed):
        diff = [i + 1 for i in range(len(timed)) if abs(v1[i]["t"] - timed[i]["start"]) > max(args.cross_tolerance, 0.011)]
        if diff:
            rep.warn("v1_json_mismatch", f"{len(diff)} 行 lyrics_v1.json t 与 lyrics.json start 不一致", lines=diff[:10])
        tbad = [i + 2 for i in range(len(v1) - 1) if v1[i + 1]["t"] < v1[i]["t"] - args.tolerance]
        if tbad:
            rep.error("non_monotonic", f"lyrics_v1.json 有 {len(tbad)} 处时间递减", file="lyrics_v1.json", lines=tbad[:10])
    elif timed is not None and v1 is not None:
        rep.error("v1_json_count", f"lyrics_v1.json 有 {len(v1)} 行，lyrics.json 有 {len(timed)} 行")

    # 音频时长
    audio = find_audio(d, args.audio)
    duration = None
    if audio:
        duration = probe_duration(audio)
        rep.metrics["audio_file"] = str(audio)
        if duration is None:
            rep.warn("no_duration", f"无法读取音频时长: {audio}（ffprobe 不可用或文件损坏）")
    elif args.audio:
        rep.error("audio_missing", f"指定的音频不存在: {args.audio}")
    else:
        rep.metrics["audio_file"] = None
        if args.require_audio:
            rep.error("audio_missing", "目录中没有 song.opus / song.mp3 等音频，无法核对时长")

    if timed is not None:
        rep.metrics["timed_lines"] = len(timed)
        check_timing(rep, timed, duration, args)
        if len(timed) < 3 and timed:
            rep.warn("too_few_lines", f"只有 {len(timed)} 行带时间戳")

    errors = sum(1 for i in rep.issues if i["level"] == "error")
    warns = sum(1 for i in rep.issues if i["level"] == "warning")
    ok = errors == 0 and (warns == 0 or not args.strict)
    return {
        "id": d.name,
        "dir": str(d),
        "ok": ok,
        "errors": errors,
        "warnings": warns,
        "files": rep.files,
        "metrics": rep.metrics,
        "issues": rep.issues,
    }


def is_song_dir(p: Path) -> bool:
    return (p / "lyrics.txt").is_file() or any((p / n).is_file() for n in REQUIRED[1:])


def collect(paths: list[str], batch: bool) -> list[Path]:
    songs: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if not p.is_dir():
            raise FileNotFoundError(raw)
        if batch or not is_song_dir(p):
            subs = sorted(x for x in p.iterdir() if x.is_dir() and is_song_dir(x))
            if subs:
                songs.extend(subs)
                continue
            if batch:
                continue
        songs.append(p)
    return songs


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="检查歌曲目录中的歌词文件与时间戳（发布前质检）")
    ap.add_argument("paths", nargs="+", help="歌曲目录，或包含多个歌曲子目录的 songs 目录")
    ap.add_argument("--batch", action="store_true", help="把每个路径当作 songs 根目录，检查其所有歌曲子目录")
    ap.add_argument("--audio", default=None, help="指定音频文件（仅单曲模式）")
    ap.add_argument("--require-audio", action="store_true", help="没有音频文件时记为 error")
    ap.add_argument("--align-check", action="store_true", help="启用更严格的对齐质量检查（覆盖率、间隔）")
    ap.add_argument("--strict", action="store_true", help="warning 也视为失败")
    ap.add_argument("--allow-dropped", action="store_true", help="缺失的歌词行只记 warning")
    ap.add_argument("--summary-out", default=None, help="把 JSON 摘要写入文件")
    ap.add_argument("--quiet", action="store_true", help="不向 stdout 打印 JSON，只打印一行统计")
    ap.add_argument("--failed-list", default=None, help="把未通过的歌曲 id 写入文件（每行一个）")
    ap.add_argument("--tolerance", type=float, default=0.05, help="单调性容差（秒）")
    ap.add_argument("--cross-tolerance", type=float, default=0.06, help="lrc/v1 与 json 时间一致性容差（秒）")
    ap.add_argument("--duration-slack", type=float, default=1.0, help="允许超出音频时长的秒数")
    ap.add_argument("--overlap-slack", type=float, default=0.3, help="相邻行重叠超过该值记 warning")
    ap.add_argument("--max-gap", type=float, default=20.0, help="相邻行间隔超过该值记为可疑间隔")
    ap.add_argument("--min-line-sec", type=float, default=0.3)
    ap.add_argument("--max-line-sec", type=float, default=20.0)
    ap.add_argument("--uniform-cv", type=float, default=0.02, help="相邻 start 间隔变异系数低于该值判为均匀切片")
    ap.add_argument("--min-coverage", type=float, default=0.98)
    ap.add_argument("--min-timeline-ratio", type=float, default=0.5)
    ap.add_argument("--late-first-line", type=float, default=45.0)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.audio and (len(args.paths) != 1 or args.batch):
        print("--audio 只能用于单个歌曲目录", file=sys.stderr)
        return 2
    try:
        songs = collect(args.paths, args.batch)
    except FileNotFoundError as e:
        print(f"路径不存在或不是目录: {e}", file=sys.stderr)
        return 2
    if not songs:
        print("没有找到歌曲目录", file=sys.stderr)
        return 2
    results = [check_song(s, args) for s in songs]
    failed = [r for r in results if not r["ok"]]
    codes: dict[str, int] = {}
    for r in results:
        for i in r["issues"]:
            if i["level"] == "error" or args.strict:
                codes[i["code"]] = codes.get(i["code"], 0) + 1
    summary = {
        "total": len(results),
        "passed": len(results) - len(failed),
        "failed": len(failed),
        "failed_ids": [r["id"] for r in failed],
        "issue_counts": dict(sorted(codes.items(), key=lambda kv: -kv[1])),
        "songs": results,
    }
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    if args.summary_out:
        Path(args.summary_out).write_text(text + "\n", encoding="utf-8")
    if args.quiet:
        print(json.dumps({k: summary[k] for k in ("total", "passed", "failed", "issue_counts")}, ensure_ascii=False))
    else:
        print(text)
    if args.failed_list:
        Path(args.failed_list).write_text("".join(r["id"] + "\n" for r in failed), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
