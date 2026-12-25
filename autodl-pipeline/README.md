# OpenDoremi AutoDL 3090 → ACE-Step 1.5 流水线

在 **旧 Oracle** 上抢 AutoDL **3090-48G**，在 AutoDL 上部署 ACE-Step 1.5、生成流行歌曲、发布到两台 Oracle 音乐站，并由旧 Oracle **每 4 小时**向钉钉群汇报进展。

> 本仓库默认全部 **dry-run**：不会真实 create/power_on、不会上传歌曲、不会发钉钉。  
> 部署到服务器是后续步骤；当前工程先在本机/box 写好并自测。

## 六个脚本跑在哪

| 脚本 | 机器 | 作用 |
|------|------|------|
| `scripts/00_daily_orchestrator.py` | 旧 Oracle | **每日编排**：筛风格/数量 → 抢卡 → 启动链路 → 完成或超时后 `power_off` |
| `scripts/01_grab_3090.py` | 旧 Oracle | 抢/开 3090-48G；成功后上传并启动 `run_autodl_chain` |
| `scripts/run_autodl_chain.py` | AutoDL | 串行 02→03→04 |
| `scripts/02_deploy_acestep.py` | AutoDL | 幂等部署 ACE-Step 1.5 到 `/root/autodl-tmp/ACE-Step-1.5` |
| `scripts/03_generate_pop.py` | AutoDL | 按当日 jobs 生成（可 resume）；不编造歌词 |
| `scripts/04_publish_oracle.py` | AutoDL | 合并 catalog 后发布到 **两个** Oracle 站点（默认不改 index.html） |
| `scripts/05_watchdog.py` | AutoDL | 看护进程/GPU/磁盘；写状态 JSON（本身不关机） |
| `scripts/06_dingtalk_progress.py` | 旧 Oracle | 每 4 小时汇总进展发钉钉（systemd timer） |

### 两站路径（勿混用）

- **opendoremi.com**（英文）旧 Oracle：`/var/www/opendoremi.com` + `/var/www/music-data`
- **openduolaimi.com**（中文）新 Oracle `129.80.198.216`：`/var/www/openduolaimi.com` + `/var/www/openduolaimi-music-data`  
  **不要**在新机上用 `/var/www/opendoremi.com`。

## 脚本如何串联

```
旧 Oracle: 00 每日编排 ──► 01 抢卡 ──成功──► SCP 工程到 AutoDL 并启动 run_autodl_chain
                                              │
AutoDL:              02 部署 ──► 03 生成 ──► 04 合并 catalog 发布两站
                       ▲                         │
                       └─ 05 看护 ───────────────┘
旧 Oracle: 完成或超时 ──► POST .../power_off（默认 dry-run 只记录）
           06 每 4h 拉状态 → 钉钉（可选）
```

共享状态：`state/pipeline_state.json`。  
**按天锁**：`state/daily/YYYY-MM-DD.json`（同日已 grabbed/done/timeout 则不再 create/power_on；次日可跑）。  
兼容文件：`state/SUCCESS.lock`（内容带日期）。

## dry-run vs live

- 配置默认 `dry_run: true`；或环境变量 `DRY_RUN=1`。
- 真实动作必须显式 `--live`（并关闭 dry-run）。
- 脚本1 dry-run：只打印将要发送的 create/power_on 请求体，**不调用** API。
- 脚本4 dry-run：只做本地 staging，**不 SSH 上传**。
- 脚本6 dry-run：把 markdown 写到 `state/dingtalk_last.md`，**不发送**。

## 部署前你需要准备的密钥（不要提交进 git）

1. **AutoDL 开发者 Token**  
   - 控制台 → 账号 → 设置 → 开发者 Token（需实名）。  
   - 只通过环境变量 `AUTODL_TOKEN`，或 `AUTODL_TOKEN_FILE=`**工程外**文件路径注入。  
   - **禁止**写入本仓库、`config.yaml`、zip、README、测试或日志。  
   - 若 API 返回 `AuthorizeFailed` / 登录超时：先在网页重新登录并重新生成 Token，再试；不要用本脚本反复打 API「试活」。

2. **`image_uuid`**  
   - 填入 `config.yaml` 的 `autodl.image_uuid`（私有镜像或公共基础镜像）。  
   - ACE-Step 1.5 需要较新 CUDA（配置里 `cuda_v_from: 128` 对应 cu128 思路）；按你账号里实际可用镜像调整。

3. **钉钉自定义机器人**  
   - 复制 `secrets/dingtalk.json.example` → `secrets/dingtalk.json`  
   - 填 `webhook` / `secret`（加签）/ `keyword`。

4. **SSH**  
   - AutoDL：抢卡成功后由脚本1写入 `secrets/autodl_ssh.json`（0600，含 root 密码，勿打印）。  
   - 两台 Oracle：准备 `secrets/oracle_old.pem`、`secrets/oracle_a1.pem`（或你惯用的密钥路径），供脚本4 live 发布。

5. **jobs 歌词文件**  
   - 不要让脚本编歌词。把完整 jobs（字段：`id,title,lang,caption,lyrics,duration,bpm`）放到配置的 `paths.jobs_file`。  
   - 示例：`data/jobs.example.json`；历史大批次可参考机器上的 `jobs_autodl.json`（719 首）。

## 本地（box）用法

```bash
cd /workspace/opendoremi-autodl-pipeline
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml   # 按需改，仍保持 dry_run: true

python scripts/00_daily_orchestrator.py --dry-run --once
python scripts/01_grab_3090.py --dry-run --once
python scripts/02_deploy_acestep.py --dry-run
python scripts/03_generate_pop.py --dry-run
python scripts/04_publish_oracle.py --dry-run
python scripts/05_watchdog.py --dry-run --once
python scripts/06_dingtalk_progress.py --dry-run --force --skip-pull

pytest -q
```

## 每日计划默认值（工程默认，非 Tom 指定）

见 `config.example.yaml` → `daily`：

| 项 | 默认 |
|----|------|
| 风格 | 按上海时区星期轮换匹配 `jobs.caption`（如周一 mandopop / mandarin pop） |
| 生成首数 | 4 |
| 上线首数 | 2 |
| 超时 | 6 小时后仍关机 AutoDL |
| 定时 | 每天 02:30（`autodl-daily.timer`，**默认不 enable**） |

## 旧 Oracle 上的 systemd（默认 DRY_RUN=1，timer 勿盲目 enable）

见 `systemd/`：

- `autodl-daily.service` + `autodl-daily.timer`：每天一次编排（推荐）
- `autodl-grab.service`：脚本1常驻轮询备用（MemoryMax≈200M）
- `autodl-dingtalk.service` + `autodl-dingtalk.timer`：每 4 小时脚本6

AutoDL 关机 API：`POST /api/v1/dev/instance/pro/power_off`（[官方文档](https://www.autodl.com/docs/instance_pro_api/)）。默认 dry-run 只打印将关机，不调用。

## AutoDL 规格要点

- 3090-48G 通用型规格 ID：`v-48g-350w`
- 创建即开机并按量计费；成功后务必看护与人工关机策略（看护默认 **不** 自动关机）
- 地区库存接口与 Pro 可创建性不对齐 → 以 create/power_on 重试为准，默认约 60s + jitter
- 高质量档（48GB）：DiT `acestep-v15-xl-sft` + LM `acestep-5Hz-lm-4B`；若误拿到 ~24GB 卡，脚本2会拒绝 hq_48g

## 内容规则（发布）

- 歌手署名：艺名 only，去掉「（AI 虚拟歌手）」等
- 不展示 “AI-generated” / “AI 生成” 标签
- 可选裁掉片尾「当前音乐由AI生成」口播；ACE-Step 通常没有，检测不到则 no-op

## 测试覆盖

- dry-run 不调用 create/power_on、不 SSH 发布、不 POST 钉钉  
- SUCCESS.lock 阻止第二次 create  
- GPU 别名不含 3090 时标记 mismatch 并停链  
- 4 小时间隔计算  

## 路径说明

Tom 原计划写到 Windows `C:\OpenDoremi`，但该电脑本地工具已关闭，本工程写在 box：

- 源码：`/workspace/opendoremi-autodl-pipeline/`
- 打包：`/workspace/opendoremi-autodl-pipeline.zip`

## 歌词检查（发布前质检）

`scripts/check_lyrics.py` 检查一首歌目录，或一个 songs 目录下的全部歌曲子目录。只依赖 Python 标准库；核对音频时长时需要 `ffprobe`。

检查内容：

1. `lyrics.txt`、`lyrics.json`、`lyrics.lrc`、`lyrics_v1.json` 是否齐全，JSON / LRC 语法是否合法。
2. 带时间戳的歌词行是否与 `lyrics.txt` 的演唱行一致（`[verse]`、`[chorus]`、`[intro]` 等段落标签不算演唱行），有没有多出来或缺失的行。
3. 时间戳是否非负、单调（`start <= end`，各行 `start` 不递减）、不超过真实音频时长（目录里有 `song.opus` / `song.mp3` 时用 ffprobe 读取），以及是否疑似均匀切片或全部挤在 0.0s。
4. 质量指标：行覆盖率、时间轴覆盖比例、可疑的大间隔与重叠。`--align-check` 会启用更严格的覆盖率 / 间隔检查。

```bash
# 单曲
python3 scripts/check_lyrics.py /path/to/songs/<song_id>
# 整批：输出 JSON 摘要，并把未通过的歌曲 id 写到文件
python3 scripts/check_lyrics.py /path/to/songs --summary-out lyrics_check.json --failed-list lyrics_failed.txt --quiet
```

退出码：`0` 通过，`1` 有 error 级问题（加 `--strict` 时 warning 也算失败），`2` 路径错误。

在流水线中的位置：放在歌词时间戳对齐之后、`04_publish_oracle.py` 发布之前。批量对齐完成后对 songs 目录跑一次；退出码非 0 时先修复 `--failed-list` 里的歌曲，再发布。`run_autodl_chain.py` 暂未自动调用它，需要时在 04 之前手动执行。

## 服务器上补充的批次脚本

以下文件来自 AutoDL westc（connect.westc.seetacloud.com）实例，之前没有进仓库：

- `config.rock.yaml`：摇滚批次配置（与 `config.yaml` 只差 `generate_out: out_rock`）
- `scripts/start_industry360.sh`：后台启动行业 360 生成
- `requirements.noflash.txt`：不装 flash-attn 的 ACE-Step 依赖
- `ace_profile.env.example`：ACE-Step 模型档位环境变量
- `batches/20261212-industry360/scripts/industry360_batch.sh`、`batches/20261212-popular1000/scripts/popular1000_batch.sh`：打包批次音频并传到旧 Oracle
- `batches/20261212-lit500/scripts/start_lit500.sh`：后台启动文学 500 生成
- `batches/20261210-rock/scripts/pack_leftover51.sh`：打包摇滚剩余 51 首
