import json
from pathlib import Path

lit = json.load(open("/workspace/music-pipeline-20261212-lit500/incremental/published.json"))
pop = json.load(open("/workspace/music-pipeline-20261212-popular1000/incremental/published.json"))
print("LIT", len(lit.get("published") or []))
print("LITFAIL", len(lit.get("failed") or {}))
print("POPPUB", len(pop.get("published") or []))
print("POPFAIL", len(pop.get("failed") or {}))
print("HOLD", Path("/workspace/music-pipeline-20261212-lit500/incremental/hold_shutdown.flag").exists())
tp = Path("/workspace/lm-dit-overlap-trial/trial_output.txt")
print("TRIAL_OUT_BYTES", tp.stat().st_size if tp.exists() else -1)
covers = Path("/workspace/music-pipeline-20261212-popular1000/covers_new")
print("COVER_DIRS", sum(1 for p in covers.iterdir() if p.is_dir()) if covers.exists() else -1)
stage = Path("/workspace/music-pipeline-20261212-popular1000/incremental/staging/songs")
ids = sorted(p.name for p in stage.iterdir() if p.is_dir()) if stage.exists() else []
print("STAGE", len(ids))
print("STAGE_IDS", ",".join(ids))
print("PUB_IDS", ",".join(pop.get("published") or []))
