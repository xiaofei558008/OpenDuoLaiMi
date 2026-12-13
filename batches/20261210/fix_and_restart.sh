#!/bin/bash
set -euo pipefail
export PATH=/root/autodl-tmp/ACE-Step-1.5/.venv/bin:/root/miniconda3/bin:$PATH
PY=/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python
pkill -f "scripts/03_generate_pop.py" || true
pkill -f orchestrate_finish.sh || true
sleep 2

$PY << 'PY'
from pathlib import Path
p = Path("/root/autodl-tmp/ACE-Step-1.5/acestep/model_downloader.py")
t = p.read_text()
old = '''MAIN_MODEL_COMPONENTS = [
    "acestep-v15-turbo",      # Default DiT model
    "vae",                     # VAE for audio encoding/decoding
    "Qwen3-Embedding-0.6B",    # Text encoder
    "acestep-5Hz-lm-1.7B",     # Default LM model (1.7B)
]'''
new = '''MAIN_MODEL_COMPONENTS = [
    # Patched for hq_48g (xl-sft + lm-4B): skip unused turbo/1.7B to save disk
    "vae",                     # VAE for audio encoding/decoding
    "Qwen3-Embedding-0.6B",    # Text encoder
]'''
if "skip unused turbo" in t:
    print("already patched")
elif old not in t:
    raise SystemExit("pattern not found")
else:
    p.write_text(t.replace(old, new, 1))
    print("patched MAIN_MODEL_COMPONENTS")
PY

rm -rf /root/autodl-tmp/ACE-Step-1.5/checkpoints/acestep-v15-turbo \
       /root/autodl-tmp/ACE-Step-1.5/checkpoints/acestep-5Hz-lm-1.7B \
       /root/autodl-tmp/ACE-Step-1.5/checkpoints/.cache
rm -f /root/autodl-tmp/ACE-Step-1.5/checkpoints/Qwen3-Embedding-0.6B/model.safetensors.part

$PY << 'PY'
from pathlib import Path
from acestep.model_downloader import check_main_model_exists, check_model_exists
ck = Path("/root/autodl-tmp/ACE-Step-1.5/checkpoints")
print("main_ok", check_main_model_exists(ck))
print("xl_ok", check_model_exists("acestep-v15-xl-sft", ck))
print("lm4_ok", (ck/"acestep-5Hz-lm-4B"/"model.safetensors.index.json").exists())
for f in [
  ck/"vae/diffusion_pytorch_model.safetensors",
  ck/"Qwen3-Embedding-0.6B/model.safetensors",
  ck/"acestep-v15-xl-sft/model-00001-of-00004.safetensors",
  ck/"acestep-5Hz-lm-4B/model-00001-of-00002.safetensors",
]:
  print(f.exists(), f.stat().st_size if f.exists() else 0, f.name)
PY

: > /root/autodl-tmp/logs/smoke_generate.log
nohup /bin/bash /root/autodl-tmp/orchestrate_finish.sh > /root/autodl-tmp/logs/orchestrate.out 2>&1 &
echo restarted=$!
sleep 10
echo ----orch----
tail -40 /root/autodl-tmp/logs/orchestrate.out
echo ----smoke----
tail -30 /root/autodl-tmp/logs/smoke_generate.log || true
pgrep -af "orchestrate_finish|03_generate" | grep -v bash || true
df -h /root/autodl-tmp
