# Industry 360 — 行行出状元

## Goal
追加 360 首行业主题流行歌曲，主题来自「三百六十行，行行出状元」。曲风欢快、阳光、积极向上；歌词赞扬各行业的手艺、用心与贡献。

## Status
- **只完成策划与歌词**，不启动音频生成、不发布。
- 等热门 1000 首（popular1000）全部完成后再考虑生成。
- 不触碰正在运行的 popular-1000 生成器，不关闭 AutoDL，不删除 `music-pipeline-20261212-lit500/incremental/hold_shutdown.flag`。

## Industry list logic
共 360 个互不重复的行业/职业，覆盖：
餐饮食品、农林牧渔、医疗健康、教育培训、建造与手艺、制造质检、科技数字、文艺传媒、美容时尚、零售服务、交通物流、酒店旅游、公共安全与社会服务、科研工程、能源公用、财经商务、体育健身、现代新兴岗位等（约 22 个大类）。

按品类轮询排布后按歌手均分，避免同一歌手扎堆相近职业；避免近义重复职业。

## Singer split (72 each)
| Singer | Lang | ID range |
|--------|------|----------|
| alex | en | alex_601 – alex_672 |
| kelly | en | kelly_601 – kelly_672 |
| leo（陈乐川） | zh | leo_601 – leo_672 |
| mandy（何曼伊） | zh | mandy_601 – mandy_672 |
| summer（夏音禾） | zh | summer_601 – summer_672 |

English 144 / Chinese 216。ID 601–672 已核对未被 popular1000 / lit500 / 既有流水线占用。

## Job shape
与 popular1000 相同字段：`id, title, lang, caption, lyrics, duration, bpm`。
歌词含 `[verse 1]` / `[chorus]` 等分段；caption 为明快流行风格，BPM 约 100–134，大调；情绪要求欢快积极，赞扬贡献。

## Files
- `plan.md` — 本说明
- `industries.json` — 360 行行业与歌手映射（含中英行业名）
- `jobs/jobs.industry360.json` — 360 条生成任务（含完整歌词）
- `industry360_review.csv` — 审阅简表（id, singer, industry, title, language）

## Next step (later)
popular1000 结束后，再用单卡流程生成 industry360；封面与发布另排。
