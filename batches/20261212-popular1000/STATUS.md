# Popular 1000 status

- Started: 2026-12-12 14:41 Asia/Shanghai
- Remote generate PID: 559054
- Script: live `scripts/03_generate_pop.py` with encode overlap (unchanged; NOT the failed LM/DiT overlap trial)
- Config: config.popular1000.yaml
- Jobs: data/jobs.popular1000.json (1000 ids alex_401..summer_600)
- Output: /root/out_space/out_popular1000 (symlink out_popular1000)
- Hold shutdown flag kept at lit500 incremental/hold_shutdown.flag
- Hung LM/DiT waiter (575379/618151) stopped before start
- Covers: scripts/popular1000_covers.py -> covers_new/
- Incremental publish scripts ready under incremental/ (loop not auto-started until covers exist; publish skips missing covers)
- Disk plan: ~11 MB/song => ~11G for 1000; root overlay ~20G free; cleanup_remote_published.py can free published popular audio after online
