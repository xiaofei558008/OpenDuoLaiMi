import sys, asyncio
from playwright.async_api import async_playwright
host=sys.argv[1]; ids=sys.argv[2:]
CSS='#lw:has(> .nolrc){top:0!important;bottom:0;transform:none!important}'
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(executable_path='/usr/bin/google-chrome')
    pg=await b.new_page(viewport={'width':1280,'height':1000})
    async def h(route):
      r=await route.fetch(); body=await r.text()
      body=body.replace('</style>','</style><style>'+CSS+'</style>',1)
      await route.fulfill(response=r, body=body)
    await pg.route(f'https://{host}/', h); await pg.route(f'https://{host}/?*', h)
    for sid in ids:
      await pg.goto(f'https://{host}/?song={sid}', wait_until='domcontentloaded', timeout=60000); await pg.wait_for_timeout(2500)
      info=await pg.evaluate("()=>{const lw=document.getElementById('lw');const n=lw.querySelector('.nolrc');return {tt:tt.textContent,lwH:lw.getBoundingClientRect().height,nolrcH:n?n.getBoundingClientRect().height:null,lyrH:lyr.getBoundingClientRect().height, lwTop:lw.style.top}}")
      print(host,sid,info)
    # sequence: untimed -> timed -> untimed via clicking list
    await b.close()
asyncio.run(main())
