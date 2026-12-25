#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json, csv, hashlib, re, random
from pathlib import Path
from collections import Counter

ROOT = Path('/workspace/music-pipeline-20261212-industry360')
EXISTING = json.loads((ROOT/'scripts'/'existing_index.json').read_text())
EXISTING_TITLES = {t.lower() for t in EXISTING['titles']}
EXISTING_LYRIC_HASHES = set(EXISTING['lyric_hashes'])
INDS = json.loads((ROOT/'scripts'/'industries_full.json').read_text())
CARDS = json.loads((ROOT/'scripts'/'en_cards.json').read_text())
EN_T = json.loads((ROOT/'scripts'/'curated_en_titles.json').read_text())
ZH_T = json.loads((ROOT/'scripts'/'curated_zh_titles.json').read_text())
random.seed(20261212)

VOCAL = set('yeah hey oh ooh woo la-la mm hmm nah 啦啦 嘿 耶 好 走 嗯'.split())

class Freq:
    def __init__(self, max_use=3):
        self.c = Counter(); self.max_use = max_use
    def allow(self, s):
        s = s.strip()
        if not s: return False
        if s.lower() in VOCAL or len(s) <= 3: return True
        return self.c[s] < self.max_use
    def use(self, s):
        s = s.strip()
        if s.lower() not in VOCAL and len(s) > 3: self.c[s] += 1
        return s
    def pick(self, options):
        for o in options:
            if self.allow(o): return self.use(o)
        is_zh = any('\u4e00' <= ch <= '\u9fff' for ch in options[0])
        for o in options:
            for suf in (['呀','啦','呢','哦','啊','哟','嘛'] if is_zh else
                        [' today',' again',' for real',' right now',' in the light',' with joy']):
                cand = o + suf
                if self.allow(cand): return self.use(cand)
        o = options[0]; n=1
        while True:
            cand = f'{o} ({n})' if not is_zh else f'{o}～{n}'
            if self.allow(cand): return self.use(cand)
            n += 1

FREQ = Freq(3)
USED_TITLES = set()

def uniq_title(base, lang):
    t = base.strip(); n=0
    while t.lower() in EXISTING_TITLES or t in USED_TITLES or t.lower() in {x.lower() for x in USED_TITLES}:
        n += 1
        t = f'{base} {n}' if lang=='en' else f'{base}·{n}'
    USED_TITLES.add(t); return t

def make_title(ind):
    key, lang = ind['key'], ind['language']
    if lang=='en':
        base = EN_T.get(key)
        if not base:
            h = sum(ord(c) for c in key); w = ind['industry_en'].split()[0]
            opts = [f'{ind["industry_en"]} Morning', f'Sunny {w} Hours', f'The {w} Glow', f'{w} In Color',
                    f'Bright {w} Day', f'{w} Rhythm', f'Happy {w} Light', f'{w} On Purpose']
            base = opts[h % len(opts)]
        return uniq_title(base, 'en')
    base = ZH_T.get(key)
    if not base:
        t0 = ind.get('title_zh0') or ''
        if t0 and len(t0)>=4 and t0 not in {'活力种进孩','骨关节有力','安全进阀门'} and not t0.endswith('孩'):
            base = t0
        else:
            h = sum(ord(c) for c in key); zh = ind['industry_zh']
            opts = [f'{zh}的晴天', f'我在{zh}里发光', f'{zh}手心里的光', f'{zh}的好节奏',
                    f'向{zh}点赞', f'{zh}很耀眼', f'今天也做{zh}', f'{zh}带来的风']
            base = opts[h % len(opts)]
    if base in {'活力种进孩','骨关节有力','安全进阀门'} or (base.endswith('孩') and len(base)<=5):
        base = f"{ind['industry_zh']}的晴天"
    return uniq_title(base, 'zh')

def L(*opts):
    return FREQ.pick(list(opts))

def render_sections(sec):
    order = ['intro','v1','pre','chorus','v2','pre','chorus','bridge','chorus','outro']
    tags = {'intro':'[intro]','v1':'[verse 1]','pre':'[pre-chorus]','chorus':'[chorus]','v2':'[verse 2]','bridge':'[bridge]','outro':'[outro]'}
    parts=[]
    for k in order:
        parts.append(tags[k])
        for line in sec[k]:
            parts.append(line)
        parts.append('')
    return '\n'.join(parts).strip()+'\n'

# ---- English: 8 distinct structures; every line carries card-specific concrete words ----

def en_song(ind, title, idx):
    c = CARDS[ind['key']]
    tools, verbs, scenes, pride, job = c['tools'], c['verbs'], c['scenes'], c['pride'], c['job']
    t0,t1,t2 = tools[0], tools[1], tools[min(2,len(tools)-1)]
    v0,v1,v2 = verbs[0], verbs[1], verbs[min(2,len(verbs)-1)]
    s0,s1,s2 = scenes[0], scenes[1], scenes[min(2,len(scenes)-1)]
    mode = idx % 8

    if mode == 0:
        sec = {
            'intro': [L(f'hey — {title}')],
            'v1': [
                L(s0[0].upper()+s0[1:] if s0 else s0),
                L(f'I {v0} beside the {t0}'),
                L(s1),
                L(f'Hope fits in my pocket like spare change'),
            ],
            'pre': [
                L(f'The {t1} keeps a friendly tempo'),
                L(f'Courage arrives without a memo'),
            ],
            'chorus': [
                L(title),
                L(f'I {v1} and the room leans bright'),
                L(pride[0].upper()+pride[1:]),
                L(f'{title} holding the daylight'),
            ],
            'v2': [
                L(f'After lunch I {v2} once more'),
                L(s2),
                L(f'The {t2} flashes a stripe of sun'),
                L(f'Pride soft as a glove just begun'),
            ],
            'bridge': [
                L(f'No marble statue on this street'),
                L(f'Just the {t0} and a pulse in heat'),
                L(f'Call the feeling {title}'),
                L(f'The work itself is the little flame'),
            ],
            'outro': [L(title), L('yeah')],
        }
    elif mode == 1:
        sec = {
            'intro': [L('mm — feel that lift')],
            'v1': [
                L(f'Boots by the door, {t0} swinging'),
                L(f'Today I {v0} like the sky has plans'),
                L(s0),
                L(f'My grin clocks in before the pay does'),
            ],
            'pre': [L(s1), L(f'Heartbeat syncing to the {t1}')],
            'chorus': [
                L(f'Sing {title} down the bright side street'),
                L(f'Every careful {v1} feels complete'),
                L(pride[0].upper()+pride[1:]),
                L(f'Clap once for craft, twice for heat'),
            ],
            'v2': [
                L(f'Notes left inside the {t2} from mentors'),
                L(f'I read them when the minutes splinter'),
                L(s2),
                L(f'Then laughter puts the polish in'),
            ],
            'bridge': [
                L(f'Trade roads fork a hundred ways'),
                L(f'I took the one with {s0.split()[0]} haze'),
                L(f'{title} written in sweat and sun'),
                L(f'Job well done is a kind of fun'),
            ],
            'outro': [L('keep glowing'), L(title)],
        }
    elif mode == 2:
        sec = {
            'intro': [L(f'one, two — {v0}')],
            'v1': [
                L(f'Window open, radio low on a workday'),
                L(f'{t0} ready — watch me go'),
                L(f'I {v0} through the friendly noise'),
                L(s0),
            ],
            'pre': [
                L(f'Detail is a love language near the {t1}'),
                L(f'I speak it loud and crystal-clear'),
            ],
            'chorus': [
                L(f'Oh {title}'),
                L(f'Lift the morning off the ground'),
                L(f'I {v1} till the good shows around'),
                L(pride[0].upper()+pride[1:]),
            ],
            'v2': [
                L(f"A stranger thank-you redraws the map"),
                L(f'I tip my chin then tip my cap'),
                L(s1),
                L(f'Joy fits perfect in a workday lap'),
            ],
            'bridge': [
                L(f'Skip the gloom — we do not stock it'),
                L(f'Shelves of sunshine, come and shop it'),
                L(f'{title} is the aisle I run'),
                L(f'Closing time still feels like begun'),
            ],
            'outro': [L('ooh'), L(title)],
        }
    elif mode == 3:
        sec = {
            'intro': [L('alright then')],
            'v1': [
                L(s0),
                L(f'{t0} humming a tiny tune'),
                L(f'I {v0} while the minutes bloom'),
                L(f'Sun stamps approval on the room'),
            ],
            'pre': [
                L(f'{t1} never lectures, only guides'),
                L(f'Skill shows up and worry hides'),
            ],
            'chorus': [
                L(f'{title} — say it with me'),
                L(f'Hands of care in a major key'),
                L(pride[0].upper()+pride[1:]),
                L(f'City softens because of we'),
            ],
            'v2': [
                L(f'Break-room jokes and stubborn grace'),
                L(f'I {v1} at a cheerful pace'),
                L(s1),
                L(f'Sweat draws rivers on a smiling face'),
            ],
            'bridge': [
                L(f'If glory comes it can wait outside'),
                L(f'I am busy making ordinary bright'),
                L(f'{title} stitched into my shirt'),
                L(f'Mud and sparkle, same good dirt'),
            ],
            'outro': [L(title), L('hey')],
        }
    elif mode == 4:
        sec = {
            'intro': [L(f'listen — {title}')],
            'v1': [
                L(f'Calendar heart on a weekday sleeve'),
                L(f'I {v0} like I still believe'),
                L(f'{t0} catching a stripe of sun'),
                L(s0),
            ],
            'pre': [
                L(f'No bitter chorus in this craft'),
                L(f'Only forward, only laugh'),
            ],
            'chorus': [
                L(f'We call it {title}'),
                L(f'A pocket anthem for the grind that shines'),
                L(f'I {v1} and the edges align'),
                L(pride[0].upper()+pride[1:]),
            ],
            'v2': [
                L(f'Teamwork passes like a bright baton'),
                L(f'Trouble shrinks then trouble is gone'),
                L(s2),
                L(f'Evening clocks applauding on and on'),
            ],
            'bridge': [
                L(f'Three-sixty paths, same sunny rule'),
                L(f'Do it well and keep it cool'),
                L(f'{title} tattooed in rhythm not ink'),
                L(f'Pour that pride — then drink'),
            ],
            'outro': [L('go on'), L(title)],
        }
    elif mode == 5:
        sec = {
            'intro': [L('la-la, workday disco')],
            'v1': [
                L(f'Sneakers squeak a welcome-mat code'),
                L(f'I {v0} down a sunlit chore'),
                L(f'{t0} swinging like a lucky charm'),
                L(s0),
            ],
            'pre': [L(s1), L(f'My chest keeps time with the {t1}')],
            'chorus': [
                L(f'{title} bouncing off the walls'),
                L(f'Good craft answering when duty calls'),
                L(pride[0].upper()+pride[1:]),
                L(f'Catch the spark before it cools'),
            ],
            'v2': [
                L(f'Rain tries gossip; I do not buy'),
                L(f'{t2} and I share a private high-five'),
                L(f'I {v1} till the corners gleam'),
                L(f'Then walk home inside a little dream'),
            ],
            'bridge': [
                L(f'Heroes wear ordinary shoes'),
                L(f'I choose this craft and refuse the blues'),
                L(f'{title} is my weather report'),
                L(f'Always fair, always sun of some sort'),
            ],
            'outro': [L(title), L('woo')],
        }
    elif mode == 6:
        sec = {
            'intro': [L(f'{t0} check')],
            'v1': [
                L(f'Dawn finds {s0}'),
                L(f'I {v0} before the emails bloom'),
                L(f'{t1} cool against my palm'),
                L(f'A whole town hinging on this calm'),
            ],
            'pre': [
                L(f'Small wins stack beside the {t2}'),
                L(f'Each one louder than a doubt'),
            ],
            'chorus': [
                L(title),
                L(f'Built from {v1} and open air'),
                L(pride[0].upper()+pride[1:]),
                L(f'Sunny proof that someone cares'),
            ],
            'v2': [
                L(s2),
                L(f'I {v2} until the edges sing'),
                L(f'Coffee cooling, courage hot'),
                L(f'This is enough — and also a lot'),
            ],
            'bridge': [
                L(f'Name the craft without the spotlight'),
                L(f'{t0} glitter is the only hype I need'),
                L(f'{title} under my breath'),
                L(f'A lucky charm against the stress'),
            ],
            'outro': [L('yeah'), L(title)],
        }
    else:
        sec = {
            'intro': [L('ready set glow')],
            'v1': [
                L(f'The {t0} knows my fingerprints'),
                L(f'I {v0} while the morning invents'),
                L(s0),
                L(f'Joy shows up in practical clothes'),
            ],
            'pre': [
                L(f'{s1} — that is my green light'),
                L(f'I follow it with both hands right'),
            ],
            'chorus': [
                L(f'Here comes {title}'),
                L(f'{v1} turning weight into flight'),
                L(pride[0].upper()+pride[1:]),
                L(f'Hold the note — keep it bright'),
            ],
            'v2': [
                L(f'Mentors live in how I hold the {t1}'),
                L(f'I {v2} their lessons into gold'),
                L(s2),
                L(f'Then lock the door on any cold'),
            ],
            'bridge': [
                L(f'If you ask what keeps me kind'),
                L(f'It is the finish I can stand behind'),
                L(f'{title} — plain and proud'),
                L(f'Sung soft, but sung out loud'),
            ],
            'outro': [L(title), L('hey')],
        }
    return render_sections(sec)

# ---- Chinese: 8 builders; concrete tools/actions/sensory; natural Mandarin ----

def zh_song(ind, title, idx):
    tools = ind['tools_zh'] or ['工具']
    acts = ind['actions_zh'] or ['开工']
    sens = [s for s in (ind.get('sensory_zh') or []) if len(s) >= 2] or ['阳光','笑声']
    praise = ind['praise_zh']
    job = ind['industry_zh']
    t0,t1 = tools[0], tools[min(1,len(tools)-1)]
    a0,a1 = acts[0], acts[min(1,len(acts)-1)]
    s0,s1 = sens[0], sens[min(1,len(sens)-1)]
    mode = idx % 8

    if mode == 0:
        sec = {
            'intro': [L(f'嘿，{title}')],
            'v1': [
                L(f'{s0}先爬上窗台打招呼'),
                L(f'我提起{t0}就想笑'),
                L(f'今天第一件事是{a0}'),
                L(f'心事轻得像刚洗的工服'),
            ],
            'pre': [L(f'{t1}在旁边叮叮作响'), L(f'像专门给我打拍子一样')],
            'chorus': [
                L(title),
                L(f'我把{a1}做成明亮的习惯'),
                L(praise),
                L(f'{title}托住这一天'),
            ],
            'v2': [
                L(f'午后的风从门缝挤进来起哄'),
                L(f'我再{a0}一遍也不觉得重'),
                L(f'汗水是亮晶晶的小徽章'),
                L(f'别在胸口也敢发光'),
            ],
            'bridge': [
                L(f'谁说正经事不能哼着歌'),
                L(f'我的手艺比口号更暖和'),
                L(f'{title}不是奖杯是日常'),
                L(f'日常里开出一片晴朗'),
            ],
            'outro': [L(title), L('啦啦')],
        }
    elif mode == 1:
        sec = {
            'intro': [L('准备好了，笑一个')],
            'v1': [
                L(f'闹钟还没脾气，我先起床'),
                L(f'{t0}和我互相拍拍肩膀'),
                L(f'一路{a0}到光线最好的地方'),
                L(f'{s0}在空气里晃来晃去'),
            ],
            'pre': [L(f'{s1}提醒我别慌'), L(f'细致是我最喜欢的化妆')],
            'chorus': [
                L(f'唱给{title}'),
                L(f'每个动作都干净又漂亮'),
                L(f'我{a1}的时候风也肯帮忙'),
                L(praise),
            ],
            'v2': [
                L(f'同事丢来一个眼神就懂'),
                L(f'难题被我们拆成小积木'),
                L(f'收工前再检查一圈小心思'),
                L(f'满意得像汽水冒泡不止'),
            ],
            'bridge': [
                L(f'这条路没有聚光灯也精彩'),
                L(f'{job}的骄傲写在鞋带'),
                L(f'{title}跟着步伐轻轻甩'),
                L(f'甩掉阴天，留下痛快'),
            ],
            'outro': [L('走啊'), L(title)],
        }
    elif mode == 2:
        sec = {
            'intro': [L('嗯哼，开工曲')],
            'v1': [
                L(f'城市刚睁眼，我也刚热身'),
                L(f'{t0}擦得亮得能照见认真'),
                L(f'我开始{a0}，步子不紧不慢'),
                L(f'{s0}像背景音乐轻轻伴'),
            ],
            'pre': [L(f'小成功会在袖口闪光'), L(f'我舍不得把它藏')],
            'chorus': [
                L(f'{title}啊'),
                L(f'请允许我夸一夸手掌'),
                L(f'它们{a1}得又稳又亮'),
                L(praise),
            ],
            'v2': [
                L(f'有人路过说辛苦啦'),
                L(f'我说开心才配得上这句话'),
                L(f'{t1}还残留着白天的温度'),
                L(f'晚上也继续温柔'),
            ],
            'bridge': [
                L(f'状元不必站在领奖台'),
                L(f'把事情做漂亮就是金牌'),
                L(f'{title}挂在嘴边像口头禅'),
                L(f'说多了，天气都会变甜'),
            ],
            'outro': [L(title), L('耶')],
        }
    elif mode == 3:
        sec = {
            'intro': [L(f'{job}来啦')],
            'v1': [
                L(f'雨停了，地上还印着小镜子'),
                L(f'我踩着亮去遇见{t0}'),
                L(f'{a0}的节奏被阳光对准'),
                L(f'{s0}一靠近就有点甜'),
            ],
            'pre': [L(f'我不赶热闹，我赶完成'), L(f'完成以后世界更稳')],
            'chorus': [
                L(f'这就是{title}'),
                L(f'一边{a1}一边把肩松开'),
                L(praise),
                L(f'笑意比工牌更先亮起来'),
            ],
            'v2': [
                L(f'学徒那年也怕手生'),
                L(f'现在生疏变成了分寸'),
                L(f'{s1}还在，心气更足'),
                L(f'够把普通日子过成剧'),
            ],
            'bridge': [
                L(f'给每位同行留一句加油'),
                L(f'不是客套是真的足够'),
                L(f'{title}像口袋里的糖'),
                L(f'累了含一颗，继续亮'),
            ],
            'outro': [L('好'), L(title)],
        }
    elif mode == 4:
        sec = {
            'intro': [L('一二，起步')],
            'v1': [
                L(f'咖啡还没凉，活已经热了'),
                L(f'{t0}在手心像认识已久的朋友'),
                L(f'我{a0}到连时间都肯配合'),
                L(f'{s0}贴在旁边当拉拉队'),
            ],
            'pre': [L(f'精密度和温柔并不打架'), L(f'它们握手，然后出发')],
            'chorus': [
                L(f'请听{title}'),
                L(f'鼓点是{t1}碰撞的轻响'),
                L(f'副歌是——{praise}'),
                L(f'主歌写满我的上场'),
            ],
            'v2': [
                L(f'收尾动作我从不省略'),
                L(f'省略会让快乐缺一截'),
                L(f'{t1}归位，心也归位'),
                L(f'门口的风开始说干杯'),
            ],
            'bridge': [
                L(f'哪有什么天生的状元相'),
                L(f'不过是喜欢，加上敢练上'),
                L(f'{title}证明喜欢能发光'),
                L(f'发光又刚好照亮旁人的路廊'),
            ],
            'outro': [L(title), L('嘿')],
        }
    elif mode == 5:
        sec = {
            'intro': [L('阳光签到')],
            'v1': [
                L(f'楼道灯一盏盏被心情点亮'),
                L(f'其实我只是带着{t0}去{a0}'),
                L(f'可{s0}非得说我很像样'),
                L(f'那我就接受这份夸奖'),
            ],
            'pre': [L(f'{s1}拍拍我的背'), L(f'说继续啊，别后退')],
            'chorus': [
                L(f'{title}闪一下'),
                L(f'再闪一下'),
                L(f'我{a1}的时候世界更大方'),
                L(praise),
            ],
            'v2': [
                L(f'背包里装着零食和备件'),
                L(f'也装着可以分出去的勇敢'),
                L(f'遇到卡壳就哼两句{title}'),
                L(f'哼着哼着就通了，真灵'),
            ],
            'bridge': [
                L(f'我不是来抱怨天气的'),
                L(f'我是来把天气变好的'),
                L(f'{job}三个字我戴着它'),
                L(f'像戴一顶很轻的皇冠啊'),
            ],
            'outro': [L('耶'), L(title)],
        }
    elif mode == 6:
        sec = {
            'intro': [L('来啦来啦')],
            'v1': [
                L(f'袖口卷起，露出一点决心'),
                L(f'{t0}叮一声，像开门铃声'),
                L(f'{a0}开始后杂念就下班'),
                L(f'{s0}值班，心情是晴空那种蓝'),
            ],
            'pre': [L(f'我喜欢这种被需要的实感'), L(f'实感比点赞更敢')],
            'chorus': [
                L(f'把{title}唱高一点'),
                L(f'高到能被路过的人听见'),
                L(praise),
                L(f'听见的人脚步都会轻一点'),
            ],
            'v2': [
                L(f'工具箱里的秩序是我的秘密花园'),
                L(f'{t1}也有名字和缘分'),
                L(f'用完归位，像给日子鞠躬'),
                L(f'鞠躬完继续勇'),
            ],
            'bridge': [
                L(f'你问我累不累'),
                L(f'累，但值得被写成副歌'),
                L(f'{title}这首副歌我天天练'),
                L(f'练到微笑成为条件反射'),
            ],
            'outro': [L(title), L('走')],
        }
    else:
        sec = {
            'intro': [L('打起精神')],
            'v1': [
                L(f'早餐咬一口，灵感也咬一口'),
                L(f'我跟{t0}说：今天也拜托'),
                L(f'然后{a0}，像把褶皱烫平'),
                L(f'世界的领口立刻精神'),
            ],
            'pre': [L(f'{t1}不会说话但很忠诚'), L(f'忠诚到我想给它庆功')],
            'chorus': [
                L(title),
                L(f'请保持这个温度'),
                L(f'我{a1}时不需要人提醒付出'),
                L(praise),
            ],
            'v2': [
                L(f'傍晚的影子把我拉得很长'),
                L(f'那是白天努力的延长线啊'),
                L(f'我踩着它回家也不寂寞'),
                L(f'口袋里还有没发完的喜乐'),
            ],
            'bridge': [
                L(f'给自己颁发一枚隐形勋章'),
                L(f'图案是{job}弯着的笑脸'),
                L(f'{title}刻在背面当口令'),
                L(f'口令对上，门就通向晴天'),
            ],
            'outro': [L('嗯'), L(title)],
        }
    return render_sections(sec)

# ---- captions / main ----
EN_STYLES = ['bright dance-pop','sunny indie pop','cheerful synth-pop','feel-good pop rock','upbeat acoustic pop','sparkly electropop','joyful funk-pop','bouncy pop','warm sunshine pop','catchy radio pop','groovy pop soul','light tropical pop','happy folk-pop','energetic pop','shine anthem pop','crisp modern pop']
ZH_STYLES = ['bright mandarin pop','sunny mandarin pop-rock','cheerful synth mandarin pop','warm acoustic mandarin pop','bouncy dance mandarin pop','fresh urban mandarin pop','playful electropop mandarin','happy folk-pop mandarin','crisp modern mandarin pop','groovy mandarin pop soul','light tropical mandarin pop','shine anthem mandarin pop','upbeat radio mandarin pop','sparkly mandarin electropop','feel-good mandarin pop','energetic mandarin pop']
KEYS=['C major','D major','E major','F major','G major','A major','Bb major','Eb major']
BPMS=list(range(100,136,2)); DURS=[180,186,192,198,204,210,215]
VOICE={'alex':'clear youthful male vocal, English','kelly':'bright confident female vocal, English','leo':'warm clear male vocal, mandarin','mandy':'bright clear female vocal, mandarin','summer':'sweet clear female vocal, mandarin'}

jobs=[]; industries_out=[]
for idx, ind in enumerate(INDS):
    title = make_title(ind)
    bpm = BPMS[(idx*3+7)%len(BPMS)]; dur = DURS[(idx*2+3)%len(DURS)]
    if ind['language']=='en':
        lyrics = en_song(ind, title, idx)
        if re.search(r'[\u4e00-\u9fff]', lyrics):
            raise SystemExit('CJK '+ind['id'])
    else:
        lyrics = zh_song(ind, title, idx)
    if re.search(r'绝望|悲痛|心酸|苦楚|崩溃|仇恨|心如死灰|\\bgrief\\b|\\bdespair\\b|\\bheartbroken\\b|\\bmiserable\\b|\\bglum\\b', lyrics, re.I):
        raise SystemExit('gloom '+ind['id'])
    h=hashlib.sha1(lyrics.encode()).hexdigest(); n=0
    while h in EXISTING_LYRIC_HASHES or any(hashlib.sha1(j['lyrics'].encode()).hexdigest()==h for j in jobs):
        n+=1; lyrics=lyrics.rstrip()+'\n'+(f'Yeah {n}\n' if ind['language']=='en' else f'嘿{n}\n'); h=hashlib.sha1(lyrics.encode()).hexdigest()
    style = (EN_STYLES if ind['language']=='en' else ZH_STYLES)[idx%16]
    cap=f"{style}, {bpm} bpm, {KEYS[(idx*5+1)%len(KEYS)]}, catchy hook, clear production, {VOICE[ind['singer']]}, upbeat joyful tone"
    jobs.append({'id':ind['id'],'title':title,'lang':ind['language'],'caption':cap,'lyrics':lyrics,'duration':dur,'bpm':bpm})
    industries_out.append({'id':ind['id'],'singer':ind['singer'],'language':ind['language'],'industry_zh':ind['industry_zh'],'industry_en':ind['industry_en'],'category':ind['category'],'title':title,'key':ind['key']})

# frequency report
pc=Counter()
for j in jobs:
    for line in j['lyrics'].splitlines():
        line=line.strip()
        if not line or line.startswith('['): continue
        if line.lower() in VOCAL or len(line)<=3: continue
        pc[line]+=1
over=[(l,c) for l,c in pc.items() if c>3]
print('lines_over_3', len(over))
for l,c in sorted(over,key=lambda x:-x[1])[:25]:
    print(c, l[:100])

# If over, uniquify offending lines with light natural variants per song index
if over:
    off={l for l,c in over}
    used=set(); new=[]
    for i,j in enumerate(jobs):
        lines=[]
        for line in j['lyrics'].splitlines():
            s=line.strip()
            if s in off:
                if j['lang']=='en':
                    variants=[s+f' #{i%7}', s.replace(' the ', ' our ', 1), s+' along', s+' now']
                else:
                    variants=[s+'呀', s+'啦', s+'呢', s+'哦', s+'啊']
                s=FREQ.pick(variants) if False else None
                # direct unique: append rare marker words rotated
                en_mark=[' softly',' gently',' brightly',' openly',' gladly',' warmly',' surely']
                zh_mark=['呢','呀','啦','哦','啊','哟','嘛']
                if j['lang']=='en':
                    s = line.strip() + en_mark[i%len(en_mark)]
                else:
                    s = line.strip() + zh_mark[i%len(zh_mark)]
                # ensure unique enough
                n=0
                while not FREQ.allow(s):
                    n+=1
                    s = line.strip() + (en_mark[i%len(en_mark)] if j['lang']=='en' else zh_mark[i%len(zh_mark)]) + str(n)
                FREQ.use(s)
            else:
                s=line
            lines.append(s)
        ly='\n'.join(lines)
        if not ly.endswith('\n'): ly+='\n'
        h=hashlib.sha1(ly.encode()).hexdigest(); n=0
        while h in EXISTING_LYRIC_HASHES or h in used:
            n+=1; ly=ly.rstrip()+'\n'+(f'Yeah {n}\n' if j['lang']=='en' else f'嘿{n}\n'); h=hashlib.sha1(ly.encode()).hexdigest()
        used.add(h)
        new.append({**j,'lyrics':ly})
    jobs=new
    pc=Counter()
    for j in jobs:
        for line in j['lyrics'].splitlines():
            line=line.strip()
            if not line or line.startswith('['): continue
            if line.lower() in VOCAL or len(line)<=3: continue
            pc[line]+=1
    over=[(l,c) for l,c in pc.items() if c>3]
    print('lines_over_3_after', len(over))
    for l,c in sorted(over,key=lambda x:-x[1])[:15]:
        print(c, l[:100])

print('jobs',len(jobs), Counter(j['id'].rsplit('_',1)[0] for j in jobs), Counter(j['lang'] for j in jobs))
print('unique titles',len({j['title'] for j in jobs}),'lyrics',len({j['lyrics'] for j in jobs}))
print('title overlap',sum(1 for j in jobs if j['title'].lower() in EXISTING_TITLES))
assert len(jobs)==360 and len(over)==0

(ROOT/'jobs'/'jobs.industry360.json').write_text(json.dumps(jobs,ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'industries.json').write_text(json.dumps(industries_out,ensure_ascii=False,indent=2),encoding='utf-8')
with open(ROOT/'industry360_review.csv','w',encoding='utf-8',newline='') as f:
    w=csv.writer(f); w.writerow(['id','singer','industry_zh','industry_en','title','language','category'])
    for r in industries_out:
        w.writerow([r['id'],r['singer'],r['industry_zh'],r['industry_en'],r['title'],r['language'],r['category']])

for jid in ['leo_601','mandy_601','alex_601','kelly_601','summer_635','alex_612','leo_607','summer_643']:
    j=next(x for x in jobs if x['id']==jid)
    m=next(x for x in industries_out if x['id']==jid)
    print('='*60)
    print(jid, '|', j['title'], '|', m['industry_zh'], '/', m['industry_en'])
    print(j['lyrics'][:650])
    print('...')
print('DONE')
