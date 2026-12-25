
# Fix Freq.pick
def freq_pick(options):
    for o in options:
        if FREQ.allow(o):
            return FREQ.use(o)
    is_zh = any('\u4e00' <= ch <= '\u9fff' for ch in options[0])
    sufs_en = [' today', ' again', ' for real', ' my friend', ' right now', ' in the light', ' with a grin']
    sufs_zh = ['呀', '啦', '呢', '哦', '啊', '哟', '嘛']
    for o in options:
        for suf in (sufs_zh if is_zh else sufs_en):
            cand = o + suf
            if FREQ.allow(cand):
                return FREQ.use(cand)
    o = options[0]; n = 1
    while True:
        cand = f'{o} {n}' if not is_zh else f'{o}（{n}）'
        if FREQ.allow(cand):
            return FREQ.use(cand)
        n += 1

FREQ.pick = freq_pick

USED_TITLES = set()

CURATED_EN_TITLE = {
    'farmer': 'Golden Row Morning', 'surveyor': 'Measuring Sunshine', 'warehouse': 'Aisles Of Morning Light',
    'roofer': 'Above The Rain', 'lawyer': 'Steady In The Brief', 'pe_teacher': 'Whistle And Sunshine',
    'orthopedist': 'Stand Tall Again', 'gas_tech': 'Safe At The Valve', 'flight_attendant': 'Cabin Full Of Care',
    'tiler': 'Tiles Catching Daylight', 'linguist': 'Every Word A Door', 'circular_economy': 'Nothing Left Behind',
    'teacher': 'Chalk Dust Glow', 'nurse': 'Soft Steps Soft Light', 'baker': 'Warm Loaf Sunrise',
    'barista': 'First Cup Bright', 'software_engineer': 'Green Lights Tonight', 'firefighter': 'Through The Heat',
    'pilot': 'Above The Weather', 'librarian': 'Quiet Bright Pages', 'chef': 'Ticket Window Pride',
    'doctor': 'Listening For Hope', 'electrician': 'First Lamp On', 'plumber': 'Water Learns Manners',
    'carpenter': 'Pine And New Rooms', 'mechanic': 'Engine Finds Its Song', 'photographer': 'Golden Hour Truth',
    'dentist': 'Mint And Comeback Smiles', 'veterinarian': 'Tails Tapping Thanks', 'courier': 'Doorbell Thank You',
    'truck_driver': 'Highway Dawn Mirror', 'beekeeper': 'Jars Of Summer', 'subway_driver': 'Tunnel Rings Past',
    'florist': 'Buckets Of Color', 'sanitation': 'Pre-Dawn Clean Streets', 'wind_tech': 'Nacelle View',
    'solar_tech': 'Panels Drinking Noon', 'blacksmith': 'Sparks Like Portable Stars', 'potter': 'Clay Rising Kindly',
    'dj': 'Bass Hugging Ribs', 'actor': 'Dust In The Followspot', 'musician': 'Chorus In The Chest',
    'yoga_instructor': 'Breath Braids The Room', 'barber': 'Bay Rum Morning', 'kindergarten': 'Glitter Survives',
    'paramedic': 'Vitals Climbing Back', 'judge': 'Fairness Without Theater', 'architect': 'Light As Material',
    'data_analyst': 'Trendline Learning Manners', 'ux_designer': 'Three Taps Fewer', 'hr': 'First Day Softening',
    'lifeguard': 'Lane Lines Wavering', 'product_manager': 'Launch Checklist Green', 'accountant': 'Month-End Finish Line',
    'coach_sports': 'Timeout Rewrites Courage', 'seamstress': 'Steam Lifts The Wrinkle', 'shoemaker': 'Soles For New Miles',
    'embroiderer': 'Flowers From Plain Cloth', 'glassblower': 'Glass Becomes A Planet', 'mover': 'New Address Voices',
    'call_center': 'Password Tastes Like Freedom', 'sailor': 'Harbor Lights Practice Welcome', 'optometrist': 'World Returns Its Edges',
    'hotel_receptionist': 'Welcome Drink Sun', 'journalist': 'Clear Window For Public', 'meteorologist': 'Umbrella High Five',
    'pharmacist': 'Pills Like Tidy Planets', 'welder': 'Beads Neat As Handwriting', 'social_worker': 'One More Option',
    'bus_driver': 'Route In The Muscle', 'ui_designer': 'Button Wants Pressing', 'security_guard': 'Closing Checklist Calm',
    'physio': 'Stairs Ordinary Again', 'mason': 'Wall Rising Plumb', 'podcast_host': 'Waveform Skyline',
    'arborist': 'Canopy Wind', 'bank_teller': 'Neat Trust Stacks', 'makeup_artist': 'Lashes Lift The Mood',
    'env_eng': 'Water Leaving Clearer', 'nail_tech': 'Tiny Florals On Pinky', 'historian': 'Diary Unlocks A Street',
    'delivery': 'Soup Still Steaming', 'sculptor': 'Stone Gives A Shoulder', 'animator': 'Blink Sells The Soul',
    'customs': 'Stamps Snap Like Applause', 'radiologist': 'Shadow Named And Tamed', 'midwife': 'First Cry Rewrites Air',
    'cnc_operator': 'Chips Like Silver Ribbon', 'tour_guide': 'History In Comfortable Shoes', 'insurance_agent': 'Storm Plan Ready',
    'real_estate': 'Keys In Sunlight', 'civil_servant': 'Window That Helps', 'esports': 'Clean Ace Lights Chat',
    'stagehand': 'Invisible Work Bravos', 'dietitian': 'Plates Painted With Goals', 'psychologist': 'Silence Useful Work',
    'hairstylist': 'Standing Taller Leaving',
}

CURATED_ZH_TITLE = {
    'farmer': '田野的小太阳', 'roofer': '屋脊上的晴天', 'lawyer': '条文里的暖光', 'pe_teacher': '操场上的阳光',
    'orthopedist': '重新走得稳', 'gas_tech': '阀门旁的安心', 'warehouse': '货架间的晨光', 'surveyor': '量出一条晴路',
    'tiler': '瓷砖上的日光', 'linguist': '词语把门打开', 'circular_economy': '废料也在发光', 'teacher': '粉笔灰里的光',
    'nurse': '走廊尽头的暖', 'baker': '烤箱里的太阳', 'flight_attendant': '云上的照顾', 'software_engineer': '绿灯一起亮',
    'firefighter': '热浪里抢回晴', 'pilot': '飞过那片云', 'librarian': '书页间的亮', 'barista': '第一杯晨光',
    'chef': '出餐口的骄傲', 'doctor': '听诊器里的希望', 'electrician': '第一盏灯亮了', 'plumber': '水流重新欢快',
    'carpenter': '木香里的新房间', 'mechanic': '引擎找回老歌', 'photographer': '金色小时的真', 'dentist': '薄荷与笑容',
    'veterinarian': '尾巴敲谢谢', 'courier': '门铃与感谢', 'truck_driver': '后视镜里的黎明', 'beekeeper': '一罐小夏天',
    'subway_driver': '隧道灯一串', 'florist': '花桶在聊天', 'sanitation': '黎明前的干净', 'wind_tech': '机舱外的田野',
    'solar_tech': '屋顶在发电', 'blacksmith': '火花像小星星', 'potter': '泥土慢慢站起', 'dj': '低音抱住肋骨',
    'actor': '追光里的灰尘', 'musician': '副歌落进胸口', 'yoga_instructor': '呼吸把房间编起', 'barber': '须后水的早晨',
    'kindergarten': '亮片洗不掉', 'paramedic': '生命体征往回爬', 'judge': '公正不靠表演', 'architect': '光也是材料',
    'data_analyst': '曲线学会礼貌', 'ux_designer': '少点三次就好', 'hr': '入职第一天变软', 'lifeguard': '泳道线在晃',
    'product_manager': '发布清单全绿', 'accountant': '月末像终点线', 'coach_sports': '暂停改写勇气', 'seamstress': '蒸汽抚平皱',
    'shoemaker': '鞋底去新里程', 'embroiderer': '布上开出花', 'glassblower': '玻璃变成星球', 'mover': '新地址学会说话',
    'call_center': '密码重置像自由', 'sailor': '港灯练习欢迎', 'optometrist': '世界找回边缘', 'hotel_receptionist': '欢迎饮里的阳光',
    'journalist': '给公众一扇窗', 'meteorologist': '伞的预报击掌', 'pharmacist': '药片像整齐星球', 'welder': '焊道像字迹',
    'social_worker': '再多一个办法', 'bus_driver': '路线记在肌肉', 'ui_designer': '按钮想被按下', 'security_guard': '收工清单的平静',
    'physio': '楼梯又变平常', 'mason': '墙砌得又直又暖', 'podcast_host': '波形像天际线', 'arborist': '树冠里的风',
    'bank_teller': '点钞成信任', 'makeup_artist': '睫毛抬起心情', 'env_eng': '水离开时更清', 'nail_tech': '小指上的小花',
    'historian': '日记打开街名', 'delivery': '汤到门口还热', 'sculptor': '石头让出肩膀', 'animator': '一眨眼有了灵魂',
    'customs': '印章像掌声', 'radiologist': '阴影被轻轻叫出名字', 'midwife': '第一声哭改写空气', 'cnc_operator': '铁屑像银丝带',
    'tour_guide': '历史穿上舒适鞋', 'insurance_agent': '风雨前的计划', 'real_estate': '钥匙在阳光里交接',
    'civil_servant': '真的能办事的窗口', 'esports': '一波团灭点亮公屏', 'stagehand': '看不见的工作收获喝彩',
    'dietitian': '盘子涂上目标色', 'psychologist': '沉默也在帮忙', 'hairstylist': '出门时更高一点',
}

def unique_title(base, lang):
    t = base.strip(); low = t.lower(); n = 0
    while low in EXISTING_TITLES or t in USED_TITLES or low in {x.lower() for x in USED_TITLES}:
        n += 1
        t = (f'{base} {["Song","Days","Glow","Live","Edit"][n%5]}' if n < 6 else f'{base} {n}') if lang=='en' else (f'{base}曲' if n==1 else f'{base}·{n}')
        low = t.lower()
    USED_TITLES.add(t); return t

def make_title(ind):
    key = ind['key']
    if ind['language']=='en':
        if key in CURATED_EN_TITLE: base = CURATED_EN_TITLE[key]
        else:
            h = sum(ord(c) for c in key); w = ind['industry_en'].split()[0]
            opts = [f'{ind["industry_en"]} Morning', f'Sunny {ind["industry_en"]}', f'The {ind["industry_en"]} Glow', f'{w} In Color', f'Bright {w}', f'{w} Rhythm', f'Happy {w} Hours', f'{w} On Purpose']
            base = opts[h % len(opts)]
        return unique_title(base, 'en')
    if key in CURATED_ZH_TITLE: base = CURATED_ZH_TITLE[key]
    else:
        t0 = ind.get('title_zh0') or ''
        if t0 and len(t0)>=4 and t0 not in {'活力种进孩','骨关节有力','安全进阀门'} and not t0.endswith('孩'):
            base = t0
        else:
            h = sum(ord(c) for c in key); zh = ind['industry_zh']
            opts = [f'{zh}的晴天', f'我在{zh}里发光', f'{zh}手心里的光', f'{zh}的好节奏', f'向{zh}点赞', f'{zh}很耀眼', f'今天也做{zh}', f'{zh}带来的风']
            base = opts[h % len(opts)]
    return unique_title(base, 'zh')
