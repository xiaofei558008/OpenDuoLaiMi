import json, time, urllib.request, sys
from playwright.sync_api import sync_playwright

OUT = '/workspace/play-rank-20261214'
report = {}

def get(u):
    return json.load(urllib.request.urlopen(u))

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    for host, tag in [('https://openduolaimi.com', 'openduolaimi'), ('https://opendoremi.com', 'opendoremi')]:
        cat = get(host + '/songs/catalog.json')
        stats = get(host + '/songs/stats.json')
        cat_ids = [x['id'] for x in cat]
        title = {x['id']: x['title'] for x in cat}
        played = sorted([i for i in cat_ids if stats.get(i, 0) > 0], key=lambda i: -stats[i])
        exp_hot = played + [i for i in cat_ids if i not in played]
        for mode, vp, mob in [('desktop', {'width': 1280, 'height': 900}, False), ('mobile', {'width': 390, 'height': 844}, True)]:
            ctx = browser.new_context(viewport=vp, is_mobile=mob, has_touch=mob)
            page = ctx.new_page()
            errors = []
            posts = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('request', lambda r: posts.append(r.url) if '/api/play' in r.url else None)
            res = {}
            page.goto(host + '/?nocache=%d' % int(time.time()), wait_until='networkidle')
            page.wait_for_selector('#list .item', timeout=20000)
            page.wait_for_timeout(1500)
            ids_of = lambda: page.evaluate("() => [...document.querySelectorAll('#list .item')].map(e => { const k=+e.dataset.k; return window.__ids ? window.__ids[k] : k })")
            # map list items to ids by title
            def list_titles():
                return page.evaluate("() => [...document.querySelectorAll('#list .item b')].map(b => b.childNodes[0].textContent.trim())")
            res['default_count'] = page.locator('#list .item').count()
            dflt = list_titles()
            res['default_first5'] = dflt[:5]
            res['default_is_catalog_order'] = dflt[:20] == [title[i] for i in cat_ids[:20]]
            res['lh_default'] = page.locator('#lh').inner_text()
            res['banner_label'] = page.locator('#bn .k').inner_text() if page.locator('#bn .k').count() else ''
            res['banner_title'] = page.locator('#bn h2').inner_text() if page.locator('#bn h2').count() else ''
            res['banner_expected_top'] = title[played[0]] if played else title[cat_ids[0]]
            res['banner_more_titles'] = page.evaluate("() => [...document.querySelectorAll('#bn .more img')].map(i => i.title)")
            page.screenshot(path=f'{OUT}/shot_{tag}_{mode}_home.png', full_page=False)

            # hot chart via chip
            page.locator('.chip[data-c="hot"]').click()
            page.wait_for_timeout(500)
            hot = list_titles()
            res['hot_lh'] = page.locator('#lh').inner_text()
            res['hot_note'] = page.locator('#note').inner_text()
            res['hot_first5'] = hot[:5]
            res['hot_expected_first5'] = [title[i] for i in exp_hot[:5]]
            res['hot_ok'] = hot[:len(played)+3] == [title[i] for i in exp_hot[:len(played)+3]]
            res['hot_counts_shown'] = page.evaluate("() => [...document.querySelectorAll('#list .item span')].slice(0,4).map(s => s.textContent)")
            page.screenshot(path=f'{OUT}/shot_{tag}_{mode}_hot.png', full_page=False)

            # new chart chip
            page.locator('.chip[data-c="new"]').click()
            page.wait_for_timeout(500)
            newl = list_titles()
            res['new_lh'] = page.locator('#lh').inner_text()
            res['new_note'] = page.locator('#note').inner_text()
            res['new_first5'] = newl[:5]
            res['new_is_catalog_order'] = newl[:20] == [title[i] for i in cat_ids[:20]]
            page.screenshot(path=f'{OUT}/shot_{tag}_{mode}_new.png', full_page=False)

            # play: click first item, then ensure playing
            page.locator('#list .item').first.click()
            page.wait_for_timeout(1500)
            st = page.evaluate("() => { const a=document.getElementById('au'); return {paused:a.paused, t:a.currentTime, src:a.currentSrc, dur:a.duration} }")
            if st['paused']:
                page.locator('#pp').click()
                page.wait_for_timeout(1500)
            t1 = page.evaluate("() => document.getElementById('au').currentTime")
            page.wait_for_timeout(4000)
            st2 = page.evaluate("() => { const a=document.getElementById('au'); return {paused:a.paused, t:a.currentTime, src:a.currentSrc, dur:a.duration} }")
            res['play'] = {'after_click': st, 't_start_check': t1, 'after_4s': st2, 'progressed': st2['t'] > t1 and not st2['paused']}
            res['now_title'] = page.locator('#tt').inner_text()
            # lyrics
            page.wait_for_timeout(1000)
            lyr = page.evaluate("() => { const l=document.getElementById('lyr'); const w=document.getElementById('lw'); const r=l.getBoundingClientRect(); return {text:(w.innerText||'').trim().slice(0,120), lines:w.children.length, nolrc: !!w.querySelector('.nolrc'), rect:[Math.round(r.top),Math.round(r.bottom),Math.round(r.height)], visible: r.height>0 && getComputedStyle(l).display!=='none'} }")
            res['lyrics'] = lyr
            page.screenshot(path=f'{OUT}/shot_{tag}_{mode}_playing.png', full_page=False)
            # pause to stop playback
            page.evaluate("() => document.getElementById('au').pause()")
            res['page_errors'] = errors
            res['play_posts'] = posts
            res['scroll_width_ok'] = page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")
            report[f'{tag}_{mode}'] = res
            ctx.close()
    browser.close()
json.dump(report, open(OUT + '/browser_check.json', 'w'), ensure_ascii=False, indent=1)
for k, v in report.items():
    print('=====', k)
    for kk, vv in v.items():
        print('  ', kk, ':', vv)
