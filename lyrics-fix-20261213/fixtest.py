import sys, asyncio
from playwright.async_api import async_playwright
host=sys.argv[1]; fix=sys.argv[2]=='fix'; ids=sys.argv[3:]
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(executable_path='/usr/bin/google-chrome')
    for vp in [{'width':1280,'height':1000},{'width':390,'height':844}]:
      pg=await b.new_page(viewport=vp)
      if fix:
        async def h(route):
          r=await route.fetch(); body=await r.text()
          body=body.replace('.nolrc{position:absolute;inset:0;', '.nolrc{position:absolute;left:0;right:0;top:0;height:100%;',1)
          # give #lw full height only in plain mode: set via inline in plain()
          body=body.replace("lw.style.transform='none';lw.style.top='0';", "lw.style.transform='none';lw.style.top='0';lw.style.bottom='0';",1)
          await route.fulfill(response=r, body=body)
        await pg.route(f'https://{host}/', h)
        await pg.route(f'https://{host}/?*', h)
      for sid in ids:
        await pg.goto(f'https://{host}/?song={sid}')
        await pg.wait_for_timeout(3000)
        await pg.evaluate("document.getElementById('odsplash')?.remove();document.getElementById('cnb')?.remove()")
        info=await pg.evaluate("()=>{const lw=document.getElementById('lw');const n=lw.querySelector('.nolrc');return {tt:tt.textContent,lwH:lw.getBoundingClientRect().height,nolrcH:n?n.getBoundingClientRect().height:null,scroll:n?n.scrollHeight:null,lyrH:document.getElementById('lyr').getBoundingClientRect().height}}")
        print(vp['width'], 'fix' if fix else 'orig', sid, info)
        await pg.locator('.stage').screenshot(path=f"t_{'fix' if fix else 'orig'}_{host}_{vp['width']}_{sid}.png")
      await pg.close()
    await b.close()
asyncio.run(main())
