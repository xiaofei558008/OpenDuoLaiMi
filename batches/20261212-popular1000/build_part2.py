
# ---- part2: draft jobs ----
existing = json.loads((RES/'existing_ids_titles.json').read_text())
existing_titles=set(existing['titles'])
existing_ids=set(existing['ids'])
print('existing max_ids', existing['max_ids'])
for jf in [Path('/workspace/music-pipeline-20261212-lit500/jobs.lit500.json'), Path('/workspace/opendoremi-autodl-pipeline/data/jobs.today.json')]:
    if jf.exists():
        try:
            arr=json.loads(jf.read_text())
            if isinstance(arr, list):
                for j in arr:
                    if isinstance(j,dict) and j.get('title'): existing_titles.add(j['title'].strip())
                    if isinstance(j,dict) and j.get('id'): existing_ids.add(j['id'])
        except Exception:
            pass

SINGERS = [
    ('leo','陈乐川','warm clear male vocal, mandarin'),
    ('mandy','何曼伊','bright clear female vocal, mandarin'),
    ('summer','夏音禾','sweet clear female vocal, mandarin'),
    ('kelly','凯莉','bright confident female vocal, mandarin'),
    ('alex','亚历克斯','clear youthful male vocal, mandarin'),
]
STYLE_PACKS = [
  ('bright dance-pop', 118, 'bright dance-pop, {bpm} bpm, {key} major, sparkling synths, punchy kick, handclaps, {vocal}, upbeat joyful tone'),
  ('mandopop', 150, 'bright contemporary mandopop, {bpm} bpm, {key} major, warm guitars, clean drums, soft pads, {vocal}, cheerful pleasant tone'),
  ('k-pop dance', 90, 'bright k-pop dance, {bpm} bpm, {key} major, glossy synths, snappy percussion, chantable hook, {vocal}, energetic happy tone'),
  ('contemporary R&B', 90, 'bright contemporary R&B, {bpm} bpm, {key} major, warm Rhodes, light 808, silky pads, {vocal}, sunny joyful tone'),
  ('pop-rock', 80, 'bright pop-rock, {bpm} bpm, {key} major, driving guitars, big chorus drums, {vocal}, uplifting tone'),
  ('country-pop', 60, 'bright country-pop, {bpm} bpm, {key} major, acoustic guitar, handclaps, light fiddle, {vocal}, feel-good tone'),
  ('synth-pop', 70, 'bright synth-pop, {bpm} bpm, {key} major, neon synth leads, four-on-the-floor, {vocal}, playful happy tone'),
  ('latin-pop energy', 50, 'bright latin-pop dance energy, {bpm} bpm, {key} major, syncopated percussion, sunny guitars, {vocal}, festive joyful tone'),
  ('hip-hop pop', 50, 'bright hip-hop pop crossover, {bpm} bpm, {key} major, bouncy drums, catchy topline, {vocal}, confident cheerful tone'),
  ('holiday cheer pop', 30, 'bright holiday cheer pop, {bpm} bpm, {key} major, bells, warm strings, cozy drums, {vocal}, festive joyful tone'),
  ('indie pop', 70, 'bright indie pop, {bpm} bpm, {key} major, jangly guitars, clap groove, {vocal}, breezy happy tone'),
  ('electronic pop', 62, 'bright electronic pop, {bpm} bpm, {key} major, sidechained pads, crisp hats, {vocal}, euphoric cheerful tone'),
]
assert sum(n for _,n,_ in STYLE_PACKS)==1000
KEYS = ['C','D','E','F','G','A','Bb','F#','Eb','Ab']
BPM_RANGES = {
 'bright dance-pop': (112,128), 'mandopop': (88,112), 'k-pop dance': (116,132),
 'contemporary R&B': (90,108), 'pop-rock': (108,128), 'country-pop': (96,118),
 'synth-pop': (110,126), 'latin-pop energy': (98,118), 'hip-hop pop': (92,108),
 'holiday cheer pop': (100,120), 'indie pop': (100,120), 'electronic pop': (118,130),
}
THEMES = [
  ('阳光通勤', ['地铁门开','耳机响铃','咖啡冒热气','脚步踩节拍','阳光爬上窗']),
  ('周末出游', ['地图展开','风筝起飞','笑声装满包','绿道拐个弯','相机闪一下']),
  ('朋友聚餐', ['圆桌上菜','干杯叮一声','故事说不完','辣椒红火火','夜色也明亮']),
  ('海边散步', ['浪花拍手','凉鞋踩沙','汽水凉丝丝','晚霞涂天空','心也慢下来']),
  ('夜跑燃脂', ['鞋带系紧','路灯一排排','呼吸变节奏','汗水亮晶晶','终点有微风']),
  ('花园午后', ['蜜蜂绕花','草帽歪一点','柠檬水见底','云像棉花糖','午觉也可以']),
  ('城市霓虹', ['霓虹眨眼','滑板擦肩过','小吃摊飘香','夜风吹短袖','快乐不打烊']),
  ('校园活动', ['操场喇叭响','横幅红艳艳','接力棒交接','啦啦队拍手','奖状笑弯眼']),
  ('厨房小确幸', ['锅铲叮当','汤香满屋子','窗台小番茄','洗碗机唱歌','家像小舞台']),
  ('旅行出发', ['行李箱转轮','登机口亮灯','云海在窗外','明信片空白','下一站未知也甜']),
  ('节日彩灯', ['彩灯串门前','礼物藏沙发','姜饼刚出炉','合唱跑调也开心','雪花不冷场']),
  ('舞蹈教室', ['镜面反光','节拍器点头','转身像旋风','汗巾甩一甩','掌声刚刚好']),
  ('球场午后', ['三分空心入','球鞋擦地板','水樽抛空中','队友击个掌','夕阳当观众']),
  ('书店阳光', ['书页翻得响','窗边有猫盹','新笔写计划','便签贴满墙','灵感在微笑']),
  ('骑行绿道', ['车铃叮叮','树影斑驳','坡道冲一下','风灌进衣领','远山在招手']),
  ('清晨市集', ['番茄红艳艳','面包刚出炉','讨价还价笑','布袋装满满','回家煮一锅']),
  ('星空露营', ['帐篷支好','吉他轻拨','萤火虫点灯','牛奶热乎乎','睡前许个愿']),
  ('画室色彩', ['颜料挤出来','画布空白亮','一笔成彩虹','围裙脏也美','展览有位置']),
  ('乐队排练', ['鼓点先起','贝斯贴心跳','和声叠上来','排练室回响','今晚能上台']),
  ('雨后放晴', ['水坑映天空','伞收成花朵','鞋底溅水花','太阳擦干发','心情重新亮']),
]
CHORUS_HOOKS = [
  '今天也要把快乐唱大声','把阳光装进口袋再出发','笑声比风跑得还要快','心跳打着鼓点向前冲',
  '小确幸一串串亮起来','我们把日子过成歌','快乐不需要太复杂','抬头就有好天气',
  '手牵手把烦恼甩身后','每一秒都值得庆祝','亮晶晶的梦想在发光','跟着节奏跳过整条街',
  '把好运养成习惯','世界温柔地拍拍肩','唱到星星都来和声',
]
TITLE_PATTERNS = ['{a}{b}','{a}的{b}','去{b}','和{a}一起{b}','{b}时光','{a}进行曲','今日{b}','{a}明信片','开心跳{b}','{b}电台','明亮的{a}','{a}嘉年华']
TITLE_A = ['阳光','微风','柠檬','汽水','彩虹','气球','晚霞','星光','鼓点','脚步','笑声','旅途','花田','海岸','街角','窗口','绿意','晨光','霓虹','糖果','云朵','画笔','球鞋','耳机','背包','灯火','浪花','旋律','节拍','汽水瓶']
TITLE_B = ['出发','蹦跳','闪闪','合唱','兜风','散步','狂欢','加油','微笑','约会','野营','冲刺','点亮','翻页','起舞','放映','升温','远行','集市','排练','开场','入座','入海','入画','入夏','入秋','回家','打卡','播客','派对']
BAN = ['泪','哭','痛','分手','孤单','寂寞','绝望','心碎','葬礼','告别','思念成疾','崩溃','黑暗深渊']

def cheerful_ok(text):
    return not any(b in text for b in BAN)

style_list=[]
for name,n,cap in STYLE_PACKS:
    style_list.extend([(name,cap)]*n)
random.shuffle(style_list)

jobs=[]; used_titles=set(); used_lyrics_hash=set(); singer_counts=Counter()
next_num={s:401 for s,_,_ in SINGERS}
theme_i=0; attempts=0
while len(jobs)<1000 and attempts<80000:
    attempts+=1
    style_name, cap_tmpl = style_list[len(jobs)]
    singer_key, stage, vocal = min(SINGERS, key=lambda s: (singer_counts[s[0]], s[0]))
    theme_name, images = THEMES[theme_i % len(THEMES)]; theme_i += 1
    hook = CHORUS_HOOKS[(len(jobs)+theme_i) % len(CHORUS_HOOKS)]
    imgs = images.copy(); random.shuffle(imgs)
    a=random.choice(TITLE_A); b=random.choice(TITLE_B)
    title = random.choice(TITLE_PATTERNS).format(a=a,b=b)
    if title in used_titles or title in existing_titles:
        title = '%s%s%d'%(a,b,len(jobs)%97)
    if title in used_titles or title in existing_titles:
        title = '%s%s%s'%(theme_name,a,b)
    if title in used_titles or title in existing_titles:
        title = '%s·%s·%d'%(a,b,len(jobs)+1)
    if title in used_titles or title in existing_titles:
        continue
    bpm_lo,bpm_hi = BPM_RANGES[style_name]
    bpm = random.randrange(bpm_lo, bpm_hi+1, 2)
    key = KEYS[(len(jobs)+bpm) % len(KEYS)]
    duration = random.choice([192,198,204,210,216,222,228])
    caption = cap_tmpl.format(bpm=bpm, key=key, vocal=vocal)
    v1 = '%s %s 心情亮堂堂'%(imgs[0], imgs[1])
    v2 = '%s %s 把烦恼放一旁'%(imgs[2], imgs[3])
    pre = '%s在眼前 脚步越来越轻'%theme_name
    bridge = '%s 我们击掌约定 明天继续闪闪发光'%imgs[4]
    lyrics = (
        '[intro] %s 微笑先上场\n'
        '[verse] %s\n'
        '[pre-chorus] %s\n'
        '[chorus] %s %s和%s排成行\n'
        '[verse] %s\n'
        '[pre-chorus] %s\n'
        '[chorus] %s %s和%s排成行\n'
        '[bridge] %s\n'
        '[chorus] %s 笑声传到街角旁\n'
        '[outro] %s'
    )%(imgs[0], v1, pre, hook, a, b, v2, pre, hook, a, b, bridge, hook, hook)
    if not cheerful_ok(lyrics+title):
        continue
    lh = hashlib.sha1(lyrics.encode()).hexdigest()
    if lh in used_lyrics_hash:
        continue
    num = next_num[singer_key]
    sid = '%s_%d'%(singer_key, num)
    while sid in existing_ids:
        num += 1; sid = '%s_%d'%(singer_key, num)
    next_num[singer_key] = num + 1
    jobs.append({'id':sid,'title':title,'lang':'zh','caption':caption,'lyrics':lyrics,'duration':duration,'bpm':bpm})
    used_titles.add(title); used_lyrics_hash.add(lh); singer_counts[singer_key]+=1; existing_ids.add(sid)

print('jobs drafted', len(jobs), 'attempts', attempts)
print('singer_counts', dict(singer_counts))
overlap_titles = sorted(t for t in used_titles if t in set(existing['titles']))
overlap_ids = [j['id'] for j in jobs if j['id'] in set(json.loads((RES/'existing_ids_titles.json').read_text())['ids'])]
assert len(jobs)==1000
assert len({j['id'] for j in jobs})==1000
assert len({j['title'] for j in jobs})==1000
assert len({j['lyrics'] for j in jobs})==1000
bad_mood=[j['id'] for j in jobs if not cheerful_ok(j['lyrics']+j['title'])]
jobs_path = JOBS/'jobs.popular1000.json'
jobs_path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2))
ann_styles=Counter()
annotated=[]
for j in jobs:
    st='other'
    for name,_,tmpl in STYLE_PACKS:
        head = tmpl.split(',')[0].split('{')[0].strip()
        if j['caption'].startswith(head) or head in j['caption'][:48]:
            st=name; break
    ann_styles[st]+=1
    annotated.append(dict(j, style_guess=st))
(JOBS/'jobs.popular1000.annotated.json').write_text(json.dumps(annotated, ensure_ascii=False, indent=2))
checks={
  'jobs_count': len(jobs),
  'unique_ids': len({j['id'] for j in jobs}),
  'unique_titles': len({j['title'] for j in jobs}),
  'unique_lyrics': len({j['lyrics'] for j in jobs}),
  'overlap_titles_vs_existing': overlap_titles[:20],
  'overlap_titles_count': len(overlap_titles),
  'overlap_ids_vs_existing': overlap_ids,
  'bad_mood_ids': bad_mood,
  'singer_counts': dict(singer_counts),
  'id_ranges': dict((k, '%s_401..%s_%d'%(k,k,next_num[k]-1)) for k,_,_ in SINGERS),
  'style_guess_counts': dict(ann_styles),
  'generation_started': False,
  'ready_after_literary_500': True,
}
(JOBS/'uniqueness_and_mood_checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2))
readme = '''# Popular 1000 — ready after literary 500 finishes

## Status
- Research summary: /workspace/music-pipeline-20261212-popular1000/popular_songs_summary.json and .csv
- Style distribution: style_distribution.json / style_distribution.md
- Draft jobs: jobs/jobs.popular1000.json (%d songs)
- Generation of this batch has **NOT** started (literary 500 still running / must finish first).
- Hold flag must remain until literary 500 publish completes and operator decides next step.

## After literary 500 completes
1. Keep AutoDL westc machine if reusing the same GPU session (do not use westd).
2. Do **not** remove hold_shutdown.flag until popular1000 generate+publish plan is attached OR explicit shutdown is desired.
3. Point pipeline jobs file to jobs.popular1000.json and use a new generate out dir (e.g. out_popular1000).
4. Prepare bright covers for all 1000 ids before publish.
5. Ensure new ids (*_401+) do not collide with any late literary publishes (literary used *_201+; observed max <=314).
6. Start generation on the single GPU pipeline (encode-overlap OK); do not launch a second full model replica unless VRAM re-validated.
7. Publish to opendoremi + openduolaimi; stage-name credits only; no AI labels; Opus default.
8. When fully online, shut down only AutoDL and send one DingTalk message.

## Research shortfall note
Collected %d verified distinct popular songs (target 1000). Chinese platform public pages provided far fewer rows than Spotify/YouTube/Billboard; CN titles were prioritized when verified. No invented ranks/playcounts.
'''%(len(jobs), len(enriched))
(ROOT/'READY_AFTER_LIT500.md').write_text(readme)
print(json.dumps(checks, ensure_ascii=False, indent=2))
print('DONE')
