# LM/DiT overlap trial — prepared, NOT run (literary 500 still generating)

Prepared 2026-12-12 ~12:07 (UTC+8). Tom agreed (t461u): after literary 500 finishes and before
popular 1000 starts, trial overlapping LM(N+1) with DiT(N); keep only if songs/hour improves.

## Status at preparation
- Live generator pid 459713 still running (scripts/03_generate_pop.py --config config.lit500.yaml --jobs data/jobs.lit500.json --live).
- out_lit500 meta count 456/500 at 12:07. ~70 s/song => literary generation ends roughly 12:55-13:05.
- Live script untouched, md5 82964baa8a8b9a1b9c2afb5e2cb12f1c.
- hold_shutdown.flag still present. No trial audio produced. Popular 1000 not started. No DingTalk.

## Files (AutoDL westc:46837, /root/autodl-tmp/opendoremi-autodl-pipeline)
- scripts/03_generate_pop.lmdit_overlap_trial.py  — trial generator (baseline + overlap modes)
- scripts/run_lmdit_trial.sh                      — runs baseline then overlap, validates, summarizes GPU
- scripts/03_generate_pop.py.bak-before-lmdit-overlap — rollback copy of current live (encode-overlap) script
- scripts/03_generate_pop.py.bak-before-overlap   — older pre-encode-overlap copy (unchanged)
Box copies: /workspace/lm-dit-overlap-trial/

## Design
- Hooks on the loaded handlers in one process (no second model copy):
  - AceStepHandler.generate_music (DiT entry): on the main thread, when DiT(N) starts, launch a worker
    thread that runs acestep.inference.generate_music for song N+1; in that worker the DiT entry returns
    a failure right after the LM call, and the LM result is captured.
  - LLMHandler.generate_with_stop_condition: for song N+1 on the main thread, return the captured LM
    result (deep copy) instead of running the LM again.
- Song N+1 still goes through generate_music normally, so seed prep, LM metadata updates, DiT inputs,
  normalization and saving are unchanged. Background mp3/opus encoding kept.
- Assumes takes ["a"] (batch 1, one LM call per song); script refuses otherwise.
- Guards: refuses if any python 03_generate_pop.py process is alive; refuses output dirs without "trial"
  in the name; never writes state/pipeline_state.json.
- RNG check: live batch is single-item, so the LM (pt backend) does not apply seeds and samples from the
  global RNG; DiT xl-sft noise uses its own seeded torch.Generator; ODE sampler, no DCW randomness found.
  So concurrent LM should not alter DiT noise, but outputs are random anyway; validity is checked by
  file sizes, durations and distinct md5.

## Condition to start the trial
All of:
1. pid 459713 (or any python 03_generate_pop.py) has exited, AND
2. out_lit500 has 500 *.meta.json (literary generation complete), AND
3. popular 1000 generation has not been started.
Then on AutoDL:
  cd /root/autodl-tmp/opendoremi-autodl-pipeline && bash scripts/run_lmdit_trial.sh
(defaults to leo_201,leo_202,leo_203 regenerated into out_lmdit_trial_baseline / out_lmdit_trial_overlap;
override with IDS=...). Takes roughly 2 x 3 songs x ~75 s + 2 model loads ≈ 10-12 min.
Do not publish trial outputs. Keep hold_shutdown.flag.

## Decision rule
Keep overlap only if overlap songs/hour (gen_wall) beats baseline in the same session, and also check the
steady state from the TL events excluding song 1 (song 1 has no prefetched LM). Outputs must be valid
(mp3/opus present, sane sizes and durations) and distinct. If slower or unstable, keep the current
scripts/03_generate_pop.py (encode-overlap) as is; nothing to restore because the live script is not modified.
If overlap wins, adopting it for popular 1000 means replacing the live script with an adapted copy — that is a
separate decision after the trial.
