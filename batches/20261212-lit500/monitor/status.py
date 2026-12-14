#!/usr/bin/env python3
import json, subprocess, sys
from pathlib import Path
from datetime import datetime
import paramiko
ROOT = Path("/workspace/music-pipeline-20261212-lit500")
WORK = ROOT/"incremental"
PW = Path("/home/box/.secrets/autodl_ssh_password_westc")
JK = "/home/box/.ssh/oracle_old_ed25519"
AK = "/home/box/.ssh/oracle_a1_ed25519"
OUT = "/root/autodl-tmp/opendoremi-autodl-pipeline/out_lit500"
print("NOW", datetime.now().strftime("%F %T"))
st = json.loads((WORK/"published.json").read_text())
print("published_local", len(st.get("published") or []), "failed", st.get("failed"))
ps = subprocess.run(["bash","-lc","pgrep -af 'loop.sh|supervisor.py|publish_via_oracle|finalize_all|scp ' || true"],capture_output=True,text=True).stdout
for ln in ps.splitlines():
    print("PS", ln[:200])
# AutoDL
try:
    jump = paramiko.SSHClient(); jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    jump.connect("129.158.235.58", 22, "ubuntu", pkey=paramiko.Ed25519Key.from_private_key_file(JK), look_for_keys=False, allow_agent=False, timeout=30)
    chan = jump.get_transport().open_channel("direct-tcpip", ("connect.westc.seetacloud.com", 46837), ("127.0.0.1", 0))
    ad = paramiko.SSHClient(); ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ad.connect("connect.westc.seetacloud.com", 46837, "root", password=PW.read_text().strip(), sock=chan, look_for_keys=False, allow_agent=False, timeout=30)
    cmd = (f"echo META=$(ls {OUT}/*.meta.json 2>/dev/null | wc -l); ls -t {OUT}/*.meta.json 2>/dev/null | head -3 | xargs -r ls -l --time-style=+%T; "
           "pgrep -af '[0]3_generate' || echo NO_GEN; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader; "
           "df -h /root/out_space /root/autodl-tmp | tail -n +2; uptime; tail -n 8 /root/autodl-tmp/opendoremi-autodl-pipeline/logs/generate_lit500.log")
    _, o, e = ad.exec_command(cmd, timeout=60)
    print("AUTODL\n" + o.read().decode(errors="replace") + e.read().decode(errors="replace"))
    ad.close(); jump.close()
except Exception as ex:
    print("AUTODL_ERR", type(ex).__name__, ex)
jobs = {j["id"] for j in json.loads((ROOT/"jobs.today.json").read_text())}
for name, host, key, api in [("opendoremi","129.158.235.58",JK,"/var/www/opendoremi.com/api/v1/catalog.json"),("openduolaimi","129.80.198.216",AK,"/var/www/openduolaimi.com/api/v1/catalog.json")]:
    try:
        t = subprocess.check_output(["ssh","-i",key,"-o","StrictHostKeyChecking=no","-o","ConnectTimeout=20",f"ubuntu@{host}",
            f"python3 -c 'import json; d=json.load(open(\"{api}\")); print(type(d).__name__, d.get(\"count\")); [print(s[\"id\"]) for s in d[\"songs\"]]'"], text=True, timeout=60).splitlines()
        ids = [x.strip() for x in t[1:] if x.strip()]
        t = t[0].split()
        print("SITE", name, "type", t[0], "count", t[1], "songs", len(ids), "uniq", len(set(ids)), "lit", len(jobs & set(ids)))
    except Exception as ex:
        print("SITE_ERR", name, ex)
for f in ["loop.log","supervisor.log"]:
    p = WORK/f
    print(f, "|", " || ".join(p.read_text().splitlines()[-3:]))
print("publish.log |", " || ".join(l for l in (WORK/"publish.log").read_text().splitlines()[-6:]))
print("complete_flag", (WORK/"pipeline_complete.flag").exists(), "pop_hold", Path("/workspace/music-pipeline-20261211-pop/incremental/hold_shutdown.flag").exists())
