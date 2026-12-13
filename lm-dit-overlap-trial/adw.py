#!/usr/bin/env python3
"""Jump via old Oracle to AutoDL westc:46837. Usage: adw.py run "<cmd>" [timeout] | adw.py put|get <a> <b>. Never prints password."""
import sys, paramiko
from pathlib import Path
key = paramiko.Ed25519Key.from_private_key_file("/home/box/.ssh/oracle_old_ed25519")
jump = paramiko.SSHClient(); jump.set_missing_host_key_policy(paramiko.AutoAddPolicy())
jump.connect("129.158.235.58", 22, "ubuntu", pkey=key, look_for_keys=False, allow_agent=False, timeout=30)
pw = Path("/home/box/.secrets/autodl_ssh_password_westc").read_text().strip()
chan = jump.get_transport().open_channel("direct-tcpip", ("connect.westc.seetacloud.com", 46837), ("127.0.0.1", 0))
ad = paramiko.SSHClient(); ad.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ad.connect("connect.westc.seetacloud.com", 46837, "root", password=pw, sock=chan, look_for_keys=False, allow_agent=False, timeout=30)
red = lambda t: t.replace(pw, "***") if pw else t
mode = sys.argv[1]
if mode == "run":
    cmd = sys.argv[2]; timeout = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    i, o, e = ad.exec_command(cmd, timeout=timeout)
    out = o.read().decode(errors="replace"); err = e.read().decode(errors="replace")
    code = o.channel.recv_exit_status()
    sys.stdout.write(red(out))
    if err: sys.stderr.write(red(err))
    print(f"[exit={code}]", file=sys.stderr)
elif mode in ("put", "get"):
    sftp = ad.open_sftp()
    if mode == "put": sftp.put(sys.argv[2], sys.argv[3])
    else: sftp.get(sys.argv[2], sys.argv[3])
    sftp.close(); print("ok")
elif mode == "putscript":
    # upload local script and run it with remote python
    sftp = ad.open_sftp(); sftp.put(sys.argv[2], sys.argv[3]); sftp.close(); print("ok")
