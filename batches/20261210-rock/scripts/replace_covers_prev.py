#!/usr/bin/env python3
"""Replace previous-day covers on both Oracle sites from covers_prev. Do not touch rock/pop new ids."""
from __future__ import annotations
import hashlib, json, subprocess, tempfile, time
from datetime import datetime
from pathlib import Path

COVERS = Path("/workspace/music-pipeline-20261210-rock/covers_prev")
ROCK_IDS = {j["id"] for j in json.loads(Path("/workspace/music-pipeline-20261210-rock/jobs.today.json").read_text())}
POP_IDS = {j["id"] for j in json.loads(Path("/workspace/music-pipeline-20261211-pop/jobs.today.json").read_text())}
LOG = Path("/workspace/music-pipeline-20261210-rock/logs/replace_covers_prev.log")
LOG.parent.mkdir(parents=True, exist_ok=True)

SITES = [
    {"id":"opendoremi","host":"129.158.235.58","key":"/home/box/.ssh/oracle_old_ed25519","music":"/var/www/music-data"},
    {"id":"openduolaimi","host":"129.80.198.216","key":"/home/box/.ssh/oracle_a1_ed25519","music":"/var/www/openduolaimi-music-data"},
]

def log(msg):
    line=f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f: f.write(line+"\n")

def sha(p: Path) -> str:
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1<<20), b""): h.update(chunk)
    return h.hexdigest()

def main():
    ids=sorted(p.name for p in COVERS.iterdir() if p.is_dir() and (p/"cover.jpg").exists())
    # safety: never overwrite today's rock/pop batch song covers if somehow overlap
    overlap = set(ids) & (ROCK_IDS | POP_IDS)
    if overlap:
        log(f"REFUSING overlap with rock/pop ids: {sorted(overlap)[:20]}")
        raise SystemExit(2)
    log(f"replacing {len(ids)} covers; sample {ids[:3]}")
    # pack tar of id/cover.jpg + cover_thumb.webp
    with tempfile.TemporaryDirectory() as td:
        td=Path(td)
        pack=td/"covers"
        for jid in ids:
            src=COVERS/jid
            dest=pack/jid
            dest.mkdir(parents=True)
            for name in ("cover.jpg","cover_thumb.webp"):
                if (src/name).exists():
                    (dest/name).write_bytes((src/name).read_bytes())
        tar=td/"covers_prev_replace.tar"
        subprocess.check_call(["tar","cf",str(tar),"-C",str(pack)] + ids)
        results=[]
        for site in SITES:
            remote=f"/home/ubuntu/cover-replace-{int(time.time())}"
            subprocess.check_call(["timeout","120","ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30",f"ubuntu@{site['host']}",f"rm -rf {remote} && mkdir -p {remote}"])
            subprocess.check_call(["timeout","600","scp","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30","-o","ServerAliveInterval=15",str(tar),f"ubuntu@{site['host']}:{remote}/covers.tar"])
            cmd=(
                f"tar xf {remote}/covers.tar -C {remote} && "
                f"for d in {remote}/*/; do id=$(basename \"$d\"); "
                f"sudo mkdir -p {site['music']}/songs/$id; "
                f"sudo cp -f \"$d\"cover.jpg {site['music']}/songs/$id/cover.jpg; "
                f"if [ -f \"$d\"cover_thumb.webp ]; then sudo cp -f \"$d\"cover_thumb.webp {site['music']}/songs/$id/cover_thumb.webp; fi; "
                f"done && sudo chown -R www-data:www-data {site['music']}/songs && echo REPLACE_OK"
            )
            out=subprocess.check_output(["timeout","600","ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30",f"ubuntu@{site['host']}",cmd], text=True)
            log(f"{site['id']} {out.strip()}")
            # verify 3 random hashes
            import random
            sample=random.sample(ids, min(3,len(ids)))
            ok=0
            for jid in sample:
                local=sha(COVERS/jid/"cover.jpg")
                remote_hash=subprocess.check_output(["ssh","-i",site["key"],"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=30",f"ubuntu@{site['host']}",f"sha256sum {site['music']}/songs/{jid}/cover.jpg | awk '{{print $1}}'"], text=True).strip()
                match=local==remote_hash
                ok += int(match)
                log(f"verify {site['id']} {jid} match={match}")
            results.append({"site":site["id"],"verified":ok,"sample":sample})
        Path("/workspace/music-pipeline-20261210-rock/logs/replace_covers_prev_result.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
        log("DONE "+json.dumps(results))

if __name__=="__main__":
    main()
