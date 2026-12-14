# 播放排名 / 常播推荐（2026-12-14）

## 计次规则（两站相同）
- 按实际收听墙钟累计，暂停不计，拖动跳过的音频不计。
- 门槛 30 秒；若歌曲时长 < 30 秒，则需播完。
- 切歌时结算上一首：达门槛记 1 次，否则不记。
- 同一首连续播放只记 1 次；循环重播重新开始后需再次达门槛。
- 页面关闭/离开时结算当前首。

## 组件
- play_stats_server.py：本机 127.0.0.1:18091，POST /play 累加并原子写入 songs/stats.json
- systemd：play-stats.openduolaimi.service / play-stats.opendoremi.service
- nginx：location = /api/play 反代到上述服务
- index.openduolaimi.html / index.opendoremi.html：前端时长计次 + 热歌榜 + 发现/横幅按播放量优先

## 页面入口
- 榜单 / 热歌榜（nav「榜单」、chip「热歌榜」/ Top Played）
- 发现 / 新歌榜：有播放数据时把常播歌排到前面，横幅改为「热门推荐」

## 历史数据
- Umami 历史 play 事件因无 sudo/无授权 API 未能读取，未回填。
- 全站播放量从本次上线后的真实上报开始累计。
- 账号库个人 play_history 未当作全站播放量。
