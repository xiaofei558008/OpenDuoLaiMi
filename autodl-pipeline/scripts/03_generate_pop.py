#!/usr/bin/env python3
"""脚本3：在 AutoDL 上按 jobs JSON 生成流行歌曲（可 resume）。不编造歌词。

默认 dry-run：只校验 jobs、更新状态，不加载模型、不写音频。
参考：/workspace/adl/ace-new/batch_hq.py 与 /workspace/acestep/PARAMS.md
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import threading
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import is_dry_run, load_config, resolve_path
from pipeline.logging_util import setup_logger
from pipeline.state import load_state, save_state, update_section

log = setup_logger("generate")

REQUIRED_JOB_KEYS = ("id", "title", "lang", "caption", "lyrics", "duration")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="ACE-Step 生成流行歌曲")
    p.add_argument("--config", default=None)
    p.add_argument("--jobs", default=None, help="jobs JSON 路径")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--limit", type=int, default=0, help="最多处理 N 首（0=全部）")
    return p.parse_args()


def load_jobs(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"jobs 文件不存在: {path}（禁止编造歌词，请提供 jobs JSON）")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("jobs 必须是 list")
    jobs = []
    seen = set()
    for j in data:
        for k in REQUIRED_JOB_KEYS:
            if k not in j:
                raise ValueError(f"job 缺少字段 {k}: {j.get('id')}")
        if not str(j.get("lyrics") or "").strip():
            raise ValueError(f"job {j['id']} 歌词为空")
        if j["id"] in seen:
            continue
        seen.add(j["id"])
        jobs.append(j)
    return jobs


def encode_audio(wav: Path, mp3: Path, opus: Path, mp3_br: str, opus_br: str) -> None:
    # mp3 and opus are independent CPU encodes; run them together.
    errs = []
    def _run(cmd):
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except Exception as e:
            errs.append(e)
    t1 = threading.Thread(target=_run, args=(["ffmpeg", "-y", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", mp3_br, str(mp3)],))
    t2 = threading.Thread(target=_run, args=(["ffmpeg", "-y", "-i", str(wav), "-codec:a", "libopus", "-b:a", opus_br, str(opus)],))
    t1.start(); t2.start(); t1.join(); t2.join()
    if errs:
        raise errs[0]


# Background encodes so the GPU can start the next song while ffmpeg runs.
_ENCODE_LOCK = threading.Lock()
_PENDING: list[threading.Thread] = []
_ENCODE_ERRORS: list[str] = []


def _encode_job(job: dict, takes_files: list, meta: dict, out_dir: Path) -> None:
    try:
        for wav, mp3, opus, mp3_br, opus_br in takes_files:
            encode_audio(wav, mp3, opus, mp3_br, opus_br)
            try:
                wav.unlink(missing_ok=True)
            except Exception:
                pass
        tmp_meta = out_dir / f".{job['id']}.meta.json.tmp"
        tmp_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_meta.replace(out_dir / f"{job['id']}.meta.json")
        log.info("ENCODED %s", job["id"])
    except Exception as e:
        with _ENCODE_LOCK:
            _ENCODE_ERRORS.append(f"{job['id']}: {e}")
        log.exception("ENCODE_ERR %s", job["id"])


def wait_encodes() -> None:
    while True:
        with _ENCODE_LOCK:
            threads = list(_PENDING)
            _PENDING.clear()
        if not threads:
            break
        for t in threads:
            t.join()


def job_done(out_dir: Path, job_id: str) -> bool:
    return (out_dir / f"{job_id}.meta.json").exists()


def run_one_live(job: dict, cfg: dict, out_dir: Path, tmp_dir: Path) -> None:
    ace_root = Path(os.environ.get("ACE_ROOT", cfg["autodl"].get("remote_ace_root", "/root/autodl-tmp/ACE-Step-1.5")))
    profile_name = cfg["ace"].get("profile", "hq_48g")
    profile = cfg["ace"]["profiles"][profile_name]
    sys.path.insert(0, str(ace_root))
    os.chdir(ace_root)
    os.environ.setdefault("HF_ENDPOINT", cfg["ace"].get("hf_endpoint", "https://hf-mirror.com"))

    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music

    # handlers cached on module for multi-job runs
    global _DIT, _LLM  # noqa: PLW0603
    if "_DIT" not in globals() or _DIT is None:
        _DIT = AceStepHandler()
        st, ok = _DIT.initialize_service(project_root=str(ace_root), config_path=profile["dit"], device="auto")
        if not ok:
            raise RuntimeError(f"DiT init failed: {st}")
        _LLM = LLMHandler()
        st, ok = _LLM.initialize(
            checkpoint_dir=str(ace_root / "checkpoints"),
            lm_model_path=profile["lm"],
            backend="pt",
            device="auto",
        )
        if not ok:
            raise RuntimeError(f"LM init failed: {st}")

    params = GenerationParams(
        caption=job["caption"],
        lyrics=job["lyrics"],
        duration=float(job["duration"]),
        vocal_language=job.get("lang", "zh"),
        bpm=job.get("bpm") or None,
        inference_steps=int(profile.get("inference_steps", 64)),
        guidance_scale=float(profile.get("guidance_scale", 7.0)),
        shift=float(profile.get("shift", 3.0)),
        use_adg=bool(profile.get("use_adg", True)),
        thinking=True,
        use_cot_metas=True,
        use_cot_caption=False,
        use_cot_language=False,
        use_cot_lyrics=False,
    )
    # 使用配置档 batch_size（hq_48g 默认 4）。此前误写成 min(2, …) 会把 hq 压成 2。
    takes = cfg.get("generate", {}).get("takes", ["a", "b"])
    gcfg = GenerationConfig(
        batch_size=max(1, len(takes)),
        audio_format="wav",
        use_random_seed=True,
        allow_lm_batch=True,
    )
    tmp_dir.mkdir(parents=True, exist_ok=True)
    result = generate_music(_DIT, _LLM, params, gcfg, save_dir=str(tmp_dir))
    if not result.success or not result.audios:
        raise RuntimeError(result.error or "generate_music failed")
    takes = cfg.get("generate", {}).get("takes", ["a", "b"])
    takes_files = []
    for take, audio in zip(takes, result.audios):
        wav = out_dir / f"{job['id']}_{take}.wav"
        shutil.move(audio["path"], wav)
        mp3 = out_dir / f"{job['id']}_{take}.mp3"
        opus = out_dir / f"{job['id']}_{take}.opus"
        takes_files.append((
            wav, mp3, opus,
            cfg["generate"].get("encode_mp3_bitrate", "320k"),
            cfg["generate"].get("encode_opus_bitrate", "128k"),
        ))
    meta = {"job": job, "seeds": [a.get("params", {}).get("seed") for a in result.audios], "profile": profile_name}
    th = threading.Thread(target=_encode_job, args=(job, takes_files, meta, out_dir), daemon=False)
    with _ENCODE_LOCK:
        _PENDING.append(th)
    th.start()
    # free disk: remove leftover tmp wavs from unused batch slots
    for leftover in tmp_dir.glob("*.wav"):
        try:
            leftover.unlink()
        except Exception:
            pass


_DIT = None
_LLM = None


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    dry = is_dry_run(cfg, cli_dry_run=args.dry_run or None, cli_live=args.live or None)
    jobs_path = resolve_path(args.jobs or cfg["paths"]["jobs_file"])
    out_dir = resolve_path(cfg["paths"].get("generate_out", "out"))
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "tmp"
    state_path = resolve_path(cfg["paths"]["state_file"])

    jobs = load_jobs(jobs_path)
    todo = [j for j in jobs if not (cfg.get("generate", {}).get("skip_finished", True) and job_done(out_dir, j["id"]))]
    if args.limit:
        todo = todo[: args.limit]

    update_section(
        state_path,
        "generate",
        {
            "status": "running" if not dry else "pending",
            "jobs_total": len(jobs),
            "jobs_done": len(jobs) - len([j for j in jobs if not job_done(out_dir, j["id"])]),
            "pid": os.getpid(),
            "current_id": None,
        },
    )

    if dry:
        log.info("dry-run: jobs=%d todo=%d file=%s（不加载模型、不生成音频）", len(jobs), len(todo), jobs_path)
        for j in todo[:5]:
            log.info("  将生成 id=%s title=%s duration=%s", j["id"], j["title"], j["duration"])
        if len(todo) > 5:
            log.info("  ... 另有 %d 首", len(todo) - 5)
        update_section(state_path, "generate", {"status": "pending", "last_error": None})
        return 0

    if not todo:
        log.info("全部已完成")
        update_section(state_path, "generate", {"status": "done", "current_id": None})
        return 0

    done = len(jobs) - len(todo)
    for j in todo:
        t0 = time.time()
        update_section(state_path, "generate", {"current_id": j["id"], "status": "running"})
        try:
            run_one_live(j, cfg, out_dir, tmp_dir)
            done += 1
            log.info("OK %s %.0fs", j["id"], time.time() - t0)
            update_section(state_path, "generate", {"jobs_done": done, "last_error": None})
        except Exception as e:
            log.exception("ERR %s", j["id"])
            wait_encodes()
            update_section(state_path, "generate", {"last_error": str(e), "status": "error"})
            return 1

    wait_encodes()
    if _ENCODE_ERRORS:
        update_section(state_path, "generate", {"status": "error", "last_error": "; ".join(_ENCODE_ERRORS), "jobs_done": done})
        return 1
    update_section(state_path, "generate", {"status": "done", "current_id": None, "jobs_done": done})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
