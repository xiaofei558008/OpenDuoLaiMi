# Rock pipeline 2026-12-10 — blocked on AutoDL GPU

- Time: 2026-12-10 19:40 (Asia/Shanghai)
- AutoDL Pro list: empty
- AutoDL Pro create 3090-48G (v-48g-350w) and 4090-48G (v-48g): BadRequest 无当前资源访问权限
- Classic container (previous RTX 4090, connect.westc.seetacloud.com:45680): SSH channel Connection refused (powered off); no instance_uuid; no developer classic power_on/list API (404)
- Wallet readable via developer token (~¥110.56 available); old token AuthorizeFailed
- Song generation / publish / shutdown: not started
- Rock selection prepared: 107 explicit + 93 near-fill = 200 (see selection_summary.json)
- Cover script added and chain-wired; smoke test 1/1 OK

Need: Tom manually create/power classic or Pro instance with ACE weights (same as 2026-12-09), then resume.
