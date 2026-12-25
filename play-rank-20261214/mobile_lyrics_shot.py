import time
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome', headless=True, args=['--autoplay-policy=no-user-gesture-required'])
    for host, tag in [('https://openduolaimi.com','openduolaimi'), ('https://opendoremi.com','opendoremi')]:
        ctx = b.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        pg.goto(host + '/?m=%d' % int(time.time()), wait_until='networkidle')
        pg.wait_for_selector('#list .item')
        pg.locator('#list .item').first.click()
        pg.wait_for_timeout(5000)
        pg.evaluate("() => document.getElementById('stg').scrollIntoView({block:'center'})")
        pg.wait_for_timeout(800)
        info = pg.evaluate("() => { const w=document.getElementById('lw'); const r=document.getElementById('lyr').getBoundingClientRect(); const a=document.getElementById('au'); return {t:a.currentTime, paused:a.paused, text:(w.innerText||'').trim().slice(0,80), rect:[Math.round(r.top),Math.round(r.bottom)]} }")
        print(tag, info)
        pg.screenshot(path=f'/workspace/play-rank-20261214/shot_{tag}_mobile_lyrics.png')
        # hot list items
        pg.evaluate("() => document.getElementById('au').pause()")
        pg.locator('.chip[data-c="hot"]').click()
        pg.wait_for_timeout(500)
        pg.evaluate("() => document.getElementById('list').scrollIntoView({block:'start'})")
        pg.wait_for_timeout(500)
        pg.screenshot(path=f'/workspace/play-rank-20261214/shot_{tag}_mobile_hot_list.png')
        ctx.close()
    b.close()
