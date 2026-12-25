#!/usr/bin/env python3
from pathlib import Path
import re, sys
def patch(src, out, umami):
    html = Path(src).read_text(encoding='utf-8')
    lyrics = '#lw:has(> .nolrc){top:0!important;bottom:0;transform:none!important}'
    assert lyrics in html
    html = html.replace("feat:'NEW RELEASE'", "feat:'NEW RELEASE',recfeat:'TOP PLAYED',recnote:'Frequently played songs are shown first.',", 1)
    html = html.replace("feat:'新歌首发'", "feat:'新歌首发',recfeat:'热门推荐',recnote:'常播歌曲已优先展示。',", 1)
    a = "if(c=='hot'){const has=Object.values(P).some(x=>x>0);if(has){v=idx.filter(k=>P[S[k].id]).sort((a,b)=>P[S[b].id]-P[S[a].id]).concat(idx.filter(k=>!P[S[k].id]));nt=L2.hotok}else nt=L2.hotnote}"
    b = "else if(c=='fav'||c=='rec'){"
    old_view = a + chr(10) + b
    c = "else if(c=='new'){const has=Object.values(P).some(x=>x>0);if(has){v=idx.filter(k=>P[S[k].id]).sort((a,b)=>P[S[b].id]-P[S[a].id]).concat(idx.filter(k=>!P[S[k].id]));nt=L2.recnote}}"
    new_view = a + chr(10) + c + chr(10) + b
    assert old_view in html
    html = html.replace(old_view, new_view, 1)
    b0 = html.find('function banner(){')
    b1 = html.find('function mark(){', b0)
    assert b0 > 0 and b1 > b0
    D = chr(36)
    # banner uses JS template literals; build tag via list join to avoid raw angle issues in editors
    tag_open = ''.join(['<', 'img '])
    parts = []
    parts.append('function banner(){let order=S.map((_,k)=>k);const has=Object.values(P).some(x=>x>0);')
    parts.append('if(has)order=order.filter(k=>P[S[k].id]).sort((a,b)=>P[S[b].id]-P[S[a].id]).concat(order.filter(k=>!P[S[k].id]));')
    parts.append('const s=S[order[0]];if(!s)return;const more=order.slice(1,5);')
    parts.append('bn.innerHTML=`' + tag_open + 'src="' + D + '{TH(s)}" alt="" decoding="async" width="360" height="360" onerror="this.onerror=null;this.src=\'' + D + '{s.cover}\'">')
    parts.append('<div><div class="k">' + D + '{has?L2.recfeat:L2.feat}</div><h2>' + D + '{s.title}' + D + '{EN&&s.title_en?\' \u00b7 \'+s.title_en:\'\'}</h2>')
    parts.append('<p>' + D + '{AVI(s.singer,\'av\')}' + D + '{SN(s.singer||\'\')} \u00b7 ' + D + '{EN?(s.genre_en||s.genre):s.genre}' + D + '{has&&P[s.id]?\' \u00b7 \u25b6\'+P[s.id]:\'\'}</p>')
    parts.append('<button id="bp">' + D + '{L2.play}</button></div><div class="more">' + D + '{more.map(k=>`' + tag_open + 'src="' + D + '{TH(S[k])}" loading="lazy" decoding="async" width="360" height="360" ')
    parts.append('onerror="this.onerror=null;this.src=\'' + D + '{S[k].cover}\'" data-k="' + D + '{k}" title="' + D + '{S[k].title}">`).join(\'\')}</div>`;' + chr(10))
    parts.append('bp.onclick=()=>{view(has?\'hot\':\'new\');load(order[0]);au.play()};')
    parts.append('bn.querySelector(\'.more\').onclick=e=>{const k=e.target.dataset.k;if(k!=null){view(has?\'hot\':\'new\');load(+k);au.play()}}}' + chr(10))
    html = html[:b0] + ''.join(parts) + html[b1:]
    old_stats = "fetch('/songs/stats.json').then(r=>r.ok?r.json():{}).catch(()=>({})).then(p=>{P=p||{};if(C=='hot')view('hot')});"
    new_stats = "fetch('/songs/stats.json').then(r=>r.ok?r.json():{}).catch(()=>({})).then(p=>{P=p||{};banner();if(C=='hot'||C=='new')view(C)});"
    assert old_stats in html
    html = html.replace(old_stats, new_stats, 1)
    old_play = "let lp='';au.onplay=()=>{pp.classList.add('playing');odStart();const s=S[i];if(s&&lp!=s.id&&window.umami){lp=s.id;umami.track('play',{id:s.id,title:s.title})}};au.onpause=()=>{pp.classList.remove('playing');odp(true)};au.onended=()=>{odp(true);next()};"
    new_play = (
        "const PLAY_THR=30;let listenAcc=0,listenWall=0,listenId='',listenCounted=false;"
        "function listenThreshold(dur){dur=+dur||0;return(dur>0&&dur<PLAY_THR)?dur:PLAY_THR}"
        "function listenSong(id){if(!id)return null;for(let k=0;k<S.length;k++)if(S[k].id===id)return S[k];return null}"
        "function reportPlay(s){try{P[s.id]=(P[s.id]||0)+1}catch(e){}try{if(window.umami)umami.track('play',{id:s.id,title:s.title})}catch(e){}"
        "try{fetch('/api/play',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:s.id}),keepalive:true}).catch(function(){})}catch(e){}"
        "try{banner();if(C=='hot'||C=='new')view(C)}catch(e){}}"
        "function maybeCount(){if(!listenId||listenCounted)return;const s=listenSong(listenId);if(!s)return;"
        "const thr=listenThreshold(au.duration||s.duration||0);if(listenAcc+1e-6>=thr){listenCounted=true;reportPlay(s)}}"
        "function listenFinalize(){if(!listenId)return;if(listenWall){const dt=(performance.now()-listenWall)/1000;if(dt>0&&dt<5)listenAcc+=dt;listenWall=0}maybeCount()}"
        "function listenReset(){listenFinalize();listenId='';listenAcc=0;listenCounted=false;listenWall=0}"
        "function listenBegin(id){if(!id)return;if(listenId&&listenId!==id)listenFinalize();if(listenId!==id){listenId=id;listenAcc=0;listenCounted=false}listenWall=performance.now()}"
        "function listenTick(){if(!listenId||au.paused)return;const now=performance.now();if(listenWall){const dt=(now-listenWall)/1000;if(dt>0&&dt<2.5)listenAcc+=dt}listenWall=now;maybeCount()}"
        "au.onplay=()=>{pp.classList.add('playing');odStart();const s=S[i];if(s)listenBegin(s.id)};"
        "au.onpause=()=>{pp.classList.remove('playing');listenFinalize();odp(true)};"
        "au.onended=()=>{listenReset();odp(true);next()};"
    )
    assert old_play in html
    html = html.replace(old_play, new_play, 1)
    html = html.replace('au.ontimeupdate=()=>{if(!au.duration)return;', 'au.ontimeupdate=()=>{try{listenTick()}catch(e){}if(!au.duration)return;', 1)
    html = html.replace("addEventListener('pagehide',()=>odp(true));", "addEventListener('pagehide',()=>{try{listenFinalize()}catch(e){}odp(true)});", 1)
    idx = html.find('function load(k)')
    sub = html[idx:idx+800]
    assert 'mark();hfUI();}' in sub
    html = html[:idx] + sub.replace('mark();hfUI();}', "mark();hfUI();try{listenReset()}catch(e){}}", 1) + html[idx+800:]
    old_drag = 'sk.onchange=()=>{au.currentTime=sk.value/1000*au.duration;drag=false};'
    new_drag = old_drag + "au.addEventListener('seeking',()=>{if(listenWall){const dt=(performance.now()-listenWall)/1000;if(dt>0&&dt<2.5)listenAcc+=dt;listenWall=0}});au.addEventListener('seeked',()=>{if(!au.paused)listenWall=performance.now()});"
    assert old_drag in html
    html = html.replace(old_drag, new_drag, 1)
    html = re.sub(r'data-website-id="[^"]+"', 'data-website-id="%s"' % umami, html, count=1)
    assert lyrics in html and 'PLAY_THR=30' in html and '/api/play' in html
    Path(out).write_text(html, encoding='utf-8')
    print('OK', out, len(html))
if __name__ == '__main__':
    patch(sys.argv[1], sys.argv[2], sys.argv[3])
