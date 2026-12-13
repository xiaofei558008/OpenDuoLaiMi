#!/usr/bin/env python3
"""After popular songs are published, free AutoDL out_popular1000 audio for those ids only."""
from __future__ import annotations
import json, time
from datetime import datetime
from pathlib import Path
import paramiko

ROOT = Path("/workspace/music-pipeline-20261212-popular1000")
STATE = ROOT / "incremental" / "published.json"
LOG = ROOT / "incremental" / "cleanup_remote.log"
PW = Path("/home/box/.secrets/autodl_ssh_password_westc")
JUMP_KEY = "/home/box/.ssh/oracle_old_ed25519"
REMOTE_OUT = "/root/autodl-tmp/opendoremi-autodl-pipeline/out_popular1000"
KEEP_RECENT = 30  # keep newest unpublished buffer + recent published for retries

def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def connect_ad():
    pw = PW.read_text().strip()
    key = paramiko.Ed25519Key.from_private_key_file(JUMP_KEY)
    jump = paramiko.SSHClient(); jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect("129.158.235.58", 22, "ubuntu", pkey=key, look_for_keys=False, allow_agent=False, timeout=30)
    chan = jump.get_transport().open_channel("direct-tcpip", ("connect.westc.seetacloud.com", 46837), ("127.0.0.1", 0))
    ad = paramiko.SSHClient(); ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ad.connect("connect.westc.seetacloud.com", 46837, "root", password=pw, sock=chan, look_for_keys=False, allow_agent=False, timeout=30)
    return jump, ad

def main():
    st = json.loads(STATE.read_text()) if STATE.exists() else {"published": []}
    published = list(st.get("published") or [])
    if len(published) <= KEEP_RECENT:
        log(f"skip published={len(published)} keep={KEEP_RECENT}")
        return 0
    to_del = published[:-KEEP_RECENT]
    # chunk deletions
    jump = ad = None
    deleted = 0
    try:
        jump, ad = connect_ad()
        for i in range(0, len(to_del), 40):
            chunk = to_del[i:i+40]
            cmds = []
            for jid in chunk:
                cmds.append(f"rm -f {REMOTE_OUT}/{jid}_a.mp3 {REMOTE_OUT}/{jid}_a.opus {REMOTE_OUT}/{jid}.meta.json")
            script = "set -e\n" + "\n".join(cmds) + "\necho DEL_OK\n"
            _, o, e = ad.exec_command(script, timeout=120)
            out = o.read().decode(); err = e.read().decode()
            if "DEL_OK" not in out:
                log(f"DEL_FAIL {out[-200:]} {err[-200:]}")
                break
            deleted += len(chunk)
            log(f"deleted_chunk n={len(chunk)} total_deleted={deleted}")
        _, o2, _ = ad.exec_command(f"df -h /root/out_space /root/autodl-tmp; ls {REMOTE_OUT}/*.meta.json 2>/dev/null | wc -l", timeout=30)
        log(o2.read().decode().strip())
    finally:
        try:
            if ad: ad.close()
        except Exception:
            pass
        try:
            if jump: jump.close()
        except Exception:
            pass
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
