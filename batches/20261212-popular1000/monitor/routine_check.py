#!/usr/bin/env python3
import json, os, subprocess, datetime
from pathlib import Path

def pub_count(path):
    d = json.load(open(path))
    pub = d.get("published", [])
    fail = d.get("failed", [])
    return len(pub), len(fail) if isinstance(fail, (list, dict)) else 0

now = datetime.datetime.now()
deadline = datetime.datetime(2026, 12, 14, 23, 59)
lit_pub, lit_fail = pub_count("/workspace/music-pipeline-20261212-lit500/incremental/published.json")
hold = Path("/workspace/music-pipeline-20261212-lit500/incremental/hold_shutdown.flag").exists()
pop_pub, pop_fail = pub_count("/workspace/music-pipeline-20261212-popular1000/incremental/published.json")
covers = len(os.listdir("/workspace/music-pipeline-20261212-popular1000/covers_new"))
ind_path = Path("/workspace/music-pipeline-20261212-industry360/incremental/published.json")
ind_pub = pub_count(ind_path)[0] if ind_path.exists() else None
jobs_ind = json.load(open("/workspace/music-pipeline-20261212-industry360/jobs/jobs.industry360.json"))
ind_jobs = len(jobs_ind) if isinstance(jobs_ind, list) else len(jobs_ind.get("jobs", []))

publog = Path("/workspace/music-pipeline-20261212-popular1000/incremental/publish.log").read_text(errors="replace").splitlines()
last_pub = ""
n_fail = 0
for l in publog:
    if "PUBLISHED " in l and l[:4].isdigit():
        last_pub = l[:19]
    if "batch transfer did not finish" in l:
        n_fail += 1
loop = Path("/workspace/music-pipeline-20261212-popular1000/incremental/loop.log").read_text(errors="replace").splitlines()
loop_last = loop[-1] if loop else ""

site_py = """
import json
def suf(i):
    try:
        return int(str(i).rsplit("_", 1)[1])
    except Exception:
        return -1
def info(p):
    d = json.load(open(p))
    songs = d if isinstance(d, list) else d.get("songs", [])
    ids = [(s.get("id") if isinstance(s, dict) else s) for s in songs]
    pop = sum(1 for i in ids if 401 <= suf(i) <= 600)
    print(len(songs), pop)
"""

def site(key, host, music, web):
    remote = "python3 - <<'PY'\n" + site_py + "\ninfo(%r)\ninfo(%r)\nPY\ndf -P / | tail -1\n" % (music, web)
    cmd = ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=20", "-o", "BatchMode=yes", "ubuntu@" + host, remote]
    p = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
    if p.returncode != 0:
        return {"error": (p.stderr or p.stdout)[-240:]}
    rows = [ln.split() for ln in p.stdout.splitlines() if ln.strip()]
    cats = [r for r in rows if len(r) == 2 and r[0].isdigit()]
    disk = [r for r in rows if r and r[0].startswith("/dev")]
    return {
        "music": cats[0] if cats else None,
        "api": cats[1] if len(cats) > 1 else None,
        "disk": " ".join(disk[-1]) if disk else None,
    }

s1 = site("/home/box/.ssh/oracle_old_ed25519", "129.158.235.58", "/var/www/music-data/songs/catalog.json", "/var/www/opendoremi.com/api/v1/catalog.json")
s2 = site("/home/box/.ssh/oracle_a1_ed25519", "129.80.198.216", "/var/www/openduolaimi-music-data/songs/catalog.json", "/var/www/openduolaimi.com/api/v1/catalog.json")

http = {}
for name, url in [("opendoremi", "https://opendoremi.com/"), ("openduolaimi", "https://openduolaimi.com/")]:
    p = subprocess.run(["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "25", url], text=True, capture_output=True, timeout=40)
    http[name] = p.stdout.strip() or ("err " + p.stderr.strip()[:80])

ad_remote = r"""
PY=/root/autodl-tmp/ACE-Step-1.5/.venv/bin/python
$PY - <<'PY'
import os
d="/root/out_space/out_popular1000"
files=os.listdir(d) if os.path.isdir(d) else []
print("GEN", len([f for f in files if f.endswith(".mp3")]), len([f for f in files if f.endswith(".opus")]))
inds=[x for x in os.listdir("/root/out_space") if "industry" in x.lower()] if os.path.isdir("/root/out_space") else []
print("INDOUT", ",".join(inds) if inds else "none")
if inds:
    for x in inds:
        p=os.path.join("/root/out_space", x)
        if os.path.isdir(p):
            print("INDGEN", x, len([f for f in os.listdir(p) if f.endswith(".mp3")]))
PY
echo GPU $(nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader)
ps -eo pid,etime,cmd | grep "03_generate_pop.py" | grep -v grep || echo GENPROC none
ps -eo pid,cmd | grep -i industry | grep -v grep || echo INDPROC none
echo LMDIT
grep -h "TRIAL_FAILED" /root/autodl-tmp/opendoremi-autodl-pipeline/logs/lmdit_trial/*.log | sed 's/.*TRIAL_FAILED/TRIAL_FAILED/' | sort | uniq -c
tail -n 1 /root/autodl-tmp/opendoremi-autodl-pipeline/logs/generate_popular1000.log | cut -c1-180
df -P / | tail -1
"""
p = subprocess.run(["python3", "/workspace/lm-dit-overlap-trial/adw.py", "run", ad_remote, "90"], text=True, capture_output=True, timeout=140)

print("NOW", now.strftime("%Y-%m-%d %H:%M"), "Asia/Shanghai")
print("DEADLINE_PASSED", now > deadline)
print("LIT", lit_pub, "fail", lit_fail, "HOLD", hold)
print("POP_PUBLISHED_JSON", pop_pub, "fail", pop_fail, "COVERS", covers)
print("IND_JOBS", ind_jobs, "IND_PUBLISHED", ind_pub)
print("LOOP", loop_last)
print("LAST_PUBLISHED_LOG", last_pub)
print("BATCH_TRANSFER_FAILS", n_fail)
print("SITE_OPENDOREMI", json.dumps(s1, ensure_ascii=False))
print("SITE_OPENDUOLAIMI", json.dumps(s2, ensure_ascii=False))
print("HTTP", json.dumps(http))
print("AUTODL_CODE", p.returncode)
print(p.stdout)
if p.stderr.strip():
    print("AUTODL_ERR", p.stderr[-300:])
