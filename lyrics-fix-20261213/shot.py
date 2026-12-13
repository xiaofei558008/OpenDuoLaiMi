import sys, asyncio
from playwright.async_api import async_playwright
host=sys.argv[1]; ids=sys.argv[2:]
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--autoplay-policy=no-user-gesture-required'])
    pg=await b.new_page(viewport={'width':1280,'height':1000})
    errs=[]
    pg.on('pageerror',lambda e: errs.append(str(e)))
    for sid in ids:
      await pg.goto(f'https://{host}/?song={sid}')
      await pg.wait_for_timeout(3500)
      try: await pg.evaluate("document.getElementById('odsplash')?.remove()")
      except: pass
      info=await pg.evaluate("""()=>{const lw=document.getElementById('lw'),lyr=document.getElementById('lyr');const r=lw.getBoundingClientRect();const n=lw.querySelector('.nolrc');return {tt:document.getElementById('tt').textContent,lwH:r.height,nolrcH:n?n.getBoundingClientRect().height:null,lines:lw.children.length,text:(lw.innerText||'').slice(0,120)}}""")
      print(sid, info)
      await pg.locator('.stage').screenshot(path=f'shot_{host}_{sid}.png')
    print('errors',errs)
    await b.close()
asyncio.run(main())
