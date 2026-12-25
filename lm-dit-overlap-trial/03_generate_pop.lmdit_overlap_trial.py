#!/usr/bin/env python3
"""LM/DiT overlap TRIAL generator. NOT for production publishing.

Same-process pipeline: while DiT(+VAE decode/save) of song N runs on the main
thread, the LM phase of song N+1 runs in a worker thread ("prefetch"). Song N+1
then re-enters acestep.inference.generate_music unchanged, but its LM call is
served from the prefetched LM result, so seed preparation, LM metadata updates,
DiT inputs and file saving stay exactly as in the live script. The background
mp3/opus encoding of the live overlap script is kept.

Assumes the live settings: takes ["a"] (batch_size 1 => one LM call per song).

Safety guards:
- refuses to run if any other 03_generate_pop*.py process is alive
- refuses output dirs that are not a separate *trial* directory
- never writes state/pipeline_state.json
- --mode baseline runs the identical sequential path (A/B timing)

Usage (cwd = pipeline root):
  python -u scripts/03_generate_pop.lmdit_overlap_trial.py --config config.lit500.yaml \
     --jobs data/jobs.lit500.json --out-dir out_lmdit_trial_overlap --mode overlap --limit 3
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.config import load_config, resolve_path  # noqa: E402
from pipeline.logging_util import setup_logger  # noqa: E402

log = setup_logger("generate_trial")
REQUIRED_JOB_KEYS = ("id", "title", "lang", "caption", "lyrics", "duration")
T0 = time.time()


def tl(msg: str) -> None:
    log.info("TL %8.2f [%s] %s", time.time() - T0, threading.current_thread().name, msg)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--jobs", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--mode", choices=["baseline", "overlap"], default="overlap")
    p.add_argument("--limit", type=int, default=3)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--ids", default="")
    return p.parse_args()


def other_generators_running() -> list[str]:
    out = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True).stdout
    me = os.getpid()
    hits = []
    for ln in out.splitlines()[1:]:
        parts = ln.split(None, 1)
        if len(parts) < 2:
            continue
        pid, args = int(parts[0]), parts[1]
        if pid == me:
            continue
        if "python" in args and "03_generate_pop" in args:
            hits.append(ln.strip())
    return hits


def load_jobs(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    jobs, seen = [], set()
    for j in data:
        for k in REQUIRED_JOB_KEYS:
            if k not in j:
                raise ValueError(f"job missing {k}: {j.get('id')}")
        if j["id"] in seen:
            continue
        seen.add(j["id"])
        jobs.append(j)
    return jobs


# ---------------- encoding (copied from live overlap script) ----------------
def encode_audio(wav: Path, mp3: Path, opus: Path, mp3_br: str, opus_br: str) -> None:
    errs = []

    def _run(cmd):
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except Exception as e:  # noqa: BLE001
            errs.append(e)

    t1 = threading.Thread(target=_run, args=(["ffmpeg", "-y", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", mp3_br, str(mp3)],))
    t2 = threading.Thread(target=_run, args=(["ffmpeg", "-y", "-i", str(wav), "-codec:a", "libopus", "-b:a", opus_br, str(opus)],))
    t1.start(); t2.start(); t1.join(); t2.join()
    if errs:
        raise errs[0]


_ENCODE_LOCK = threading.Lock()
_PENDING: list[threading.Thread] = []
_ENCODE_ERRORS: list[str] = []


def _encode_job(job, takes_files, meta, out_dir):
    try:
        for wav, mp3, opus, mp3_br, opus_br in takes_files:
            encode_audio(wav, mp3, opus, mp3_br, opus_br)
            try:
                wav.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
        tmp_meta = out_dir / f".{job['id']}.meta.json.tmp"
        tmp_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_meta.replace(out_dir / f"{job['id']}.meta.json")
        tl(f"ENCODED {job['id']}")
    except Exception as e:  # noqa: BLE001
        with _ENCODE_LOCK:
            _ENCODE_ERRORS.append(f"{job['id']}: {e}")
        log.exception("ENCODE_ERR %s", job["id"])


def wait_encodes():
    while True:
        with _ENCODE_LOCK:
            threads = list(_PENDING)
            _PENDING.clear()
        if not threads:
            break
        for t in threads:
            t.join()


# ---------------- LM/DiT hooks ----------------
class Hooks:
    def __init__(self):
        self.tls = threading.local()
        self.prefetch_results: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.next_job_for_prefetch = None
        self.prefetch_thread: threading.Thread | None = None
        self.events: list[tuple[float, str]] = []
        self.overlap_enabled = False
        self.build_call = None
        self.dit = None
        self.llm = None
        self.generate_music = None
        self.tmp_dir = None
        self.lm_calls_main = 0


H = Hooks()


def _mark(ev: str):
    with H.lock:
        H.events.append((round(time.time() - T0, 2), f"{threading.current_thread().name}:{ev}"))
    tl(ev)


def install_hooks(dit, llm, generate_music):
    H.dit, H.llm, H.generate_music = dit, llm, generate_music
    orig_lm = llm.generate_with_stop_condition
    orig_dit = dit.generate_music

    def lm_wrapped(*a, **k):
        jid = getattr(H.tls, "job_id", "?")
        replay = getattr(H.tls, "replay", None)
        if replay is not None and not getattr(H.tls, "prefetch", False):
            H.tls.replay = None
            _mark(f"LM_REPLAY {jid}")
            return copy.deepcopy(replay)
        _mark(f"LM_START {jid}")
        r = orig_lm(*a, **k)
        _mark(f"LM_END {jid}")
        if getattr(H.tls, "prefetch", False):
            H.tls.prefetch_lm = r
            H.tls.prefetch_lm_calls = getattr(H.tls, "prefetch_lm_calls", 0) + 1
        return r

    def dit_wrapped(*a, **k):
        if getattr(H.tls, "prefetch", False):
            # Prefetch run: LM already done and captured; do not run DiT.
            return {"success": False, "error": "prefetch-skip-dit", "audios": [], "status_message": "prefetch"}
        jid = getattr(H.tls, "job_id", "?")
        _mark(f"DIT_START {jid}")
        if H.overlap_enabled and H.next_job_for_prefetch is not None and H.prefetch_thread is None:
            start_prefetch(H.next_job_for_prefetch)
        try:
            return orig_dit(*a, **k)
        finally:
            _mark(f"DIT_END {jid}")

    llm.generate_with_stop_condition = lm_wrapped
    dit.generate_music = dit_wrapped


def _prefetch_worker(job: dict):
    H.tls.prefetch = True
    H.tls.prefetch_lm = None
    H.tls.prefetch_lm_calls = 0
    H.tls.job_id = job["id"]
    try:
        params, gcfg = H.build_call(job)
        pdir = H.tmp_dir / f"prefetch_{job['id']}"
        pdir.mkdir(parents=True, exist_ok=True)
        H.generate_music(H.dit, H.llm, params, gcfg, save_dir=str(pdir))
        r = H.tls.prefetch_lm
        if r is not None and H.tls.prefetch_lm_calls == 1 and r.get("success", False):
            with H.lock:
                H.prefetch_results[job["id"]] = r
            _mark(f"PREFETCH_OK {job['id']}")
        else:
            _mark(f"PREFETCH_UNUSABLE {job['id']} calls={H.tls.prefetch_lm_calls}")
    except Exception:  # noqa: BLE001
        log.exception("PREFETCH_ERR %s", job["id"])
    finally:
        H.tls.prefetch = False


def start_prefetch(job: dict):
    t = threading.Thread(target=_prefetch_worker, args=(job,), name=f"prefetch-{job['id']}", daemon=True)
    H.prefetch_thread = t
    _mark(f"PREFETCH_LAUNCH {job['id']}")
    t.start()


def join_prefetch():
    t = H.prefetch_thread
    if t is not None:
        t.join()
        H.prefetch_thread = None


_DIT = None
_LLM = None


def init_models(cfg):
    global _DIT, _LLM
    ace_root = Path(os.environ.get("ACE_ROOT", cfg["autodl"].get("remote_ace_root", "/root/autodl-tmp/ACE-Step-1.5")))
    profile = cfg["ace"]["profiles"][cfg["ace"].get("profile", "hq_48g")]
    sys.path.insert(0, str(ace_root))
    os.chdir(ace_root)
    os.environ.setdefault("HF_ENDPOINT", cfg["ace"].get("hf_endpoint", "https://hf-mirror.com"))
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music
    t = time.time()
    _DIT = AceStepHandler()
    st, ok = _DIT.initialize_service(project_root=str(ace_root), config_path=profile["dit"], device="auto")
    if not ok:
        raise RuntimeError(f"DiT init failed: {st}")
    _LLM = LLMHandler()
    st, ok = _LLM.initialize(checkpoint_dir=str(ace_root / "checkpoints"), lm_model_path=profile["lm"], backend="pt", device="auto")
    if not ok:
        raise RuntimeError(f"LM init failed: {st}")
    tl(f"MODELS_LOADED {time.time()-t:.1f}s")
    return profile, GenerationParams, GenerationConfig, generate_music


def run_song(job, cfg, out_dir, tmp_dir):
    params, gcfg = H.build_call(job)
    H.tls.job_id = job["id"]
    with H.lock:
        cached = H.prefetch_results.pop(job["id"], None)
    H.tls.replay = cached
    stmp = tmp_dir / job["id"]
    stmp.mkdir(parents=True, exist_ok=True)
    _mark(f"SONG_START {job['id']} cached={cached is not None}")
    result = H.generate_music(_DIT, _LLM, params, gcfg, save_dir=str(stmp))
    _mark(f"SONG_GEN_END {job['id']}")
    H.tls.replay = None
    if not result.success or not result.audios:
        raise RuntimeError(result.error or "generate_music failed")
    takes = cfg.get("generate", {}).get("takes", ["a", "b"])
    takes_files = []
    for take, audio in zip(takes, result.audios):
        wav = out_dir / f"{job['id']}_{take}.wav"
        shutil.move(audio["path"], wav)
        takes_files.append((wav, out_dir / f"{job['id']}_{take}.mp3", out_dir / f"{job['id']}_{take}.opus",
                            cfg["generate"].get("encode_mp3_bitrate", "320k"),
                            cfg["generate"].get("encode_opus_bitrate", "128k")))
    meta = {"job": job, "seeds": [a.get("params", {}).get("seed") for a in result.audios],
            "trial": True, "lm_replayed": cached is not None}
    th = threading.Thread(target=_encode_job, args=(job, takes_files, meta, out_dir), name=f"encode-{job['id']}")
    with _ENCODE_LOCK:
        _PENDING.append(th)
    th.start()
    for leftover in stmp.glob("*.wav"):
        leftover.unlink(missing_ok=True)


def main() -> int:
    args = parse_args()
    running = other_generators_running()
    if running:
        print("REFUSE: another generator is running:\n" + "\n".join(running))
        return 3
    cfg = load_config(args.config)
    out_dir = resolve_path(args.out_dir)
    prod_out = resolve_path(cfg["paths"].get("generate_out", "out"))
    if out_dir.resolve() == Path(prod_out).resolve() or "trial" not in out_dir.name:
        print(f"REFUSE: out dir must be a separate *trial* directory, got {out_dir}")
        return 3
    takes = cfg.get("generate", {}).get("takes", ["a", "b"])
    if len(takes) != 1:
        print(f"REFUSE: trial assumes a single take, config takes={takes}")
        return 3
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    jobs = load_jobs(resolve_path(args.jobs))
    if args.ids:
        byid = {j["id"]: j for j in jobs}
        todo = [byid[w.strip()] for w in args.ids.split(",") if w.strip()]
    else:
        todo = jobs[args.offset: args.offset + args.limit]
    log.info("TRIAL mode=%s out=%s songs=%s", args.mode, out_dir, [j["id"] for j in todo])

    profile, GenerationParams, GenerationConfig, generate_music = init_models(cfg)

    def build_call(job):
        params = GenerationParams(
            caption=job["caption"], lyrics=job["lyrics"], duration=float(job["duration"]),
            vocal_language=job.get("lang", "zh"), bpm=job.get("bpm") or None,
            inference_steps=int(profile.get("inference_steps", 64)),
            guidance_scale=float(profile.get("guidance_scale", 7.0)),
            shift=float(profile.get("shift", 3.0)), use_adg=bool(profile.get("use_adg", True)),
            thinking=True, use_cot_metas=True, use_cot_caption=False, use_cot_language=False, use_cot_lyrics=False,
        )
        gcfg = GenerationConfig(batch_size=1, audio_format="wav", use_random_seed=True, allow_lm_batch=True)
        return params, gcfg

    H.build_call = build_call
    H.tmp_dir = tmp_dir
    install_hooks(_DIT, _LLM, generate_music)
    H.overlap_enabled = args.mode == "overlap"

    t_gen0 = time.time()
    per_song = []
    for i, j in enumerate(todo):
        join_prefetch()
        H.next_job_for_prefetch = todo[i + 1] if i + 1 < len(todo) else None
        t = time.time()
        try:
            run_song(j, cfg, out_dir, tmp_dir)
        except Exception as e:  # noqa: BLE001
            log.exception("ERR %s", j["id"])
            join_prefetch(); wait_encodes()
            print("TRIAL_FAILED", j["id"], e)
            return 1
        per_song.append((j["id"], round(time.time() - t, 1)))
        log.info("OK %s %.1fs", j["id"], time.time() - t)
    join_prefetch()
    t_gen1 = time.time()
    wait_encodes()
    t_all = time.time()
    try:
        import torch
        peak = torch.cuda.max_memory_allocated() / 2**20
        peak_r = torch.cuda.max_memory_reserved() / 2**20
    except Exception:  # noqa: BLE001
        peak = peak_r = -1
    n = max(1, len(todo))
    summary = {
        "mode": args.mode,
        "songs": [j["id"] for j in todo],
        "gen_wall_s": round(t_gen1 - t_gen0, 1),
        "gen_plus_encode_wall_s": round(t_all - t_gen0, 1),
        "s_per_song_gen": round((t_gen1 - t_gen0) / n, 1),
        "songs_per_hour_gen": round(3600 * len(todo) / max(1e-6, t_gen1 - t_gen0), 1),
        "per_song_loop_s": per_song,
        "replayed": None,
        "encode_errors": _ENCODE_ERRORS,
        "torch_peak_alloc_mib": round(peak), "torch_peak_reserved_mib": round(peak_r),
        "events": H.events,
    }
    (out_dir / f"trial_summary_{args.mode}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TRIAL_SUMMARY", json.dumps({k: v for k, v in summary.items() if k != "events"}, ensure_ascii=False))
    return 1 if _ENCODE_ERRORS else 0


if __name__ == "__main__":
    raise SystemExit(main())
