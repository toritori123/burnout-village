"""번아웃퇴치마을 자동 점검.
index.html을 진짜 브라우저(헤드리스 크롬)로 열고, 실제 사용자처럼 여러 장면을 돌아다니며
오류(pageerror / console.error / 게임 오류창)를 모은다.
사용: python3 qa/check.py [--quick]   → 마지막 줄에 RESULT: OK / RESULT: FAIL
"""
import asyncio, json, os, re, sys, time, shutil, tempfile
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
QUICK = '--quick' in sys.argv

def chrome():
    for p in ('/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'):
        if os.path.exists(p): return p
    return None

def build():
    d = tempfile.mkdtemp(prefix='bvqa-')
    s = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    s = re.sub(r'<script src="https://cdnjs\.cloudflare\.com/ajax/libs/three\.js/r128/three\.min\.js"[^>]*></script>', '<script src="three.min.js"></script>', s)
    assert 'let toldGift=false;' in s, '테스트 훅 위치를 못 찾음'
    s = s.replace('let toldGift=false;', 'window.__E=s=>eval(s);let toldGift=false;', 1)
    open(os.path.join(d, 'index.html'), 'w', encoding='utf-8').write(s)
    for f in ('three.min.js',):
        shutil.copy(os.path.join(HERE, f), d)
    for f in os.listdir(ROOT):
        if f.endswith(('.png', '.jpg', '.webmanifest')): shutil.copy(os.path.join(ROOT, f), d)
    return d

IGNORE = re.compile(r'ERR_TUNNEL|ERR_FILE_NOT_FOUND|ERR_NAME_NOT_RESOLVED|ERR_CONNECTION|ERR_INTERNET|net::|Failed to load resource|goatcounter|esm\.run|trystero|WebGL|GL_|GPU stall|Content-Security|AudioContext')
ONB = "try{const x=new Date(Date.now()-5*3600e3),d=x.getFullYear()+'-'+String(x.getMonth()+1).padStart(2,'0')+'-'+String(x.getDate()).padStart(2,'0');localStorage.setItem('bv-onb',JSON.stringify({done:true,last:d,day:9}))}catch(e){}"

class Run:
    def __init__(s): s.errs = []; s.steps = []
    def err(s, where, msg):
        msg = str(msg)[:400]
        if IGNORE.search(msg): return
        if (where, msg) not in s.errs: s.errs.append((where, msg))

async def page(b, R, name, vp=(390, 844), onb=True, fake_room=None, relay=None, url=None):
    ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, is_mobile=True, has_touch=True)
    if onb: await ctx.add_init_script(ONB)
    if fake_room: await ctx.add_init_script(fake_room)
    pg = await ctx.new_page()
    if relay: await pg.expose_binding('__relay', relay)
    pg.on('pageerror', lambda e: R.err(name, 'pageerror: ' + (e.stack or str(e))))
    pg.on('console', lambda m: m.type == 'error' and R.err(name, 'console: ' + m.text))
    await pg.goto(url, wait_until='commit'); await pg.wait_for_timeout(5000)
    return pg

async def E(pg, code):
    return await pg.evaluate("s=>{try{const v=window.__E(s);return v===undefined?'':String(v)}catch(e){return 'ERR '+e.message+' | '+String(e.stack||'').split('\\n').slice(0,3).join(' / ')}}", code)

async def step(R, pg, name, code, wait=2.0):
    try:
        r = await E(pg, code)
    except Exception as e:
        r = 'ERR(평가 실패) ' + str(e)[:200]
    if r.startswith('ERR'): R.err(name, r)
    await pg.wait_for_timeout(int(wait * 1000))
    box = await pg.evaluate("(()=>{const d=document.getElementById('bvErr');if(!d)return '';const t=d.textContent;d.remove();return t})()")
    if box: R.err(name, '게임 오류창: ' + box)
    R.steps.append(name)

async def tap_buttons(R, pg, tag):
    """화면의 보이는 버튼을 실제로 눌러 보고 닫기."""
    ids = await pg.evaluate("[...document.querySelectorAll('button[id]')].filter(b=>b.offsetParent&&!/close|Close|out|reset|del|lock/i.test(b.id)).map(b=>b.id).slice(0,25)")
    for i in ids:
        try:
            await pg.click('#' + i, timeout=1500); await pg.wait_for_timeout(700)
            await E(pg, "document.querySelectorAll('.close,[id$=Close]').forEach(b=>{if(b.offsetParent)b.click()});if(typeof closeTalk==='function')closeTalk();$('teaUI')&&$('teaUI').classList.add('hide');1")
            await pg.wait_for_timeout(300)
        except Exception:
            pass
    box = await pg.evaluate("(()=>{const d=document.getElementById('bvErr');if(!d)return '';const t=d.textContent;d.remove();return t})()")
    if box: R.err(tag, '게임 오류창: ' + box)
    R.steps.append(tag + f' (버튼 {len(ids)}개)')

async def solo(b, R, url):
    pg = await page(b, R, '혼자', url=url)
    await step(R, pg, '시작', "save.settings.auto=false;setAuto(false);1", 1)
    await tap_buttons(R, pg, '상단·옆 버튼 누르기')
    await step(R, pg, '눌러야 하는 물건 등록 확인', "const need=['mailbox','xmasTree','bench','flower','tree','pond'];const have=new Set(interact.map(m=>m.userData.kind));const miss=need.filter(k=>!have.has(k));if(miss.length)throw new Error('터치가 안 되는 물건: '+miss.join(','));1", 0.3)
    await step(R, pg, '우체통 누르기', "setAuto(false);hero.g.position.copy(mailbox.g.position).add(V(1.5,0,1.5));mailTap();1", 4)
    await step(R, pg, '우체통 열림 확인', "const L=document.getElementById('letEl');const lo=!!L&&getComputedStyle(L).display!=='none';const open=!$('teaUI').classList.contains('hide')||lo;if(!open)throw new Error('우체통을 눌러도 아무 창이 안 뜸');$('teaUI').classList.add('hide');if(lo){const ok=document.getElementById('letOk')||document.getElementById('letNo');ok&&ok.click();}1", 0.5)
    for d in ['garden', 'house', 'home', 'town', 'shop', 'work', 'cook', 'spring', 'pier', 'camp', 'town', 'home']:
        await step(R, pg, f'이동 {d}', f"warping=false;warp('{d}');1", 4.5)
        if d in ('shop', 'work', 'cook', 'house', 'camp'):
            await tap_buttons(R, pg, f'{d} 버튼 누르기')
    await step(R, pg, '이동 mind', "warping=false;warp('mind');1", 4.5)
    await step(R, pg, '마음방 나가기', "try{closeMind()}catch(e){};warping=false;warp('town');1", 5)
    # 주민 대화 / 마음 순간
    for i in range(4):
        await step(R, pg, f'주민 대화 {i}', f"const c=residents[{i}%residents.length];if(c){{openTalk(c)}};1", 1.2)
        await step(R, pg, f'대화 선택지 {i}', "const bs=[...document.querySelectorAll('#talk button')].filter(b=>b.offsetParent);if(bs.length)bs[Math.floor(Math.random()*bs.length)].click();1", 1.2)
        await step(R, pg, f'대화 닫기 {i}', "closeTalk();1", 0.6)
    # 친구 집 방문 + 집 안 물건 쓰기
    nres = int(await E(pg, "residents.length") or 0)
    for i in range(min(nres, 2 if QUICK else 6)):
        await step(R, pg, f'친구집 {i}', f"warping=false;visitHouse(residents[{i}]);1", 5)
        await step(R, pg, f'친구집 물건 {i}', "if(visit.on&&VD.items){const seen=new Set();for(const m of VD.items){const r=m.userData.ref;if(!r||seen.has(r.type))continue;seen.add(r.type);vdUse(r);}};1", 3)
        await step(R, pg, f'친구집 나가기 {i}', "warping=false;warp('town');1", 5)
    # 놀이 / 기록 / 지도 / 사진 / 차
    await step(R, pg, '지도', "drawMap();1", 1)
    await step(R, pg, '사진', "takePhoto();1", 2)
    await step(R, pg, '기록장', "openDiary(true);1", 2)
    await step(R, pg, '기록장 닫기', "openDiary(false);1", 1.5)
    await step(R, pg, '찻집', "openTea();1", 3)
    await step(R, pg, '낚시', "warping=false;warp('pier');1", 5)
    await step(R, pg, '낚시 시작', "hero.task=null;goFishing(false);1", 12)
    await step(R, pg, '낚시 끝', "try{endFishing()}catch(e){};1", 2)
    await step(R, pg, '밤으로', "save.night=true;applyTime&&applyTime();1", 3)
    await step(R, pg, '낮으로', "save.night=false;applyTime&&applyTime();1", 3)
    # 축제 (8시)
    await step(R, pg, '축제 시작', "warping=false;warp('town');window.__FM=20*60+0.5;1", 25)
    await step(R, pg, '축제 끝', "window.__FM=20*60+11;1", 10)
    await step(R, pg, '축제 시계 원래대로', "delete window.__FM;1", 1)
    # 자동 모드로 오래 두기 (주민들이 알아서 움직임)
    await step(R, pg, '알아서 지내기', "setAuto(true);1", 40 if QUICK else 150)
    await step(R, pg, '자동 끄기', "setAuto(false);1", 1)
    await pg.context.close()

async def first_time(b, R, url):
    pg = await page(b, R, '처음 온 사람', onb=False, url=url)
    for k in range(6):
        await step(R, pg, f'첫 방문 버튼 {k}', "const bs=[...document.querySelectorAll('#onbEl button, .box button')].filter(b=>b.offsetParent);if(bs.length)bs[0].click();1", 1.5)
    await pg.mouse.click(195, 500); await pg.wait_for_timeout(2000)
    await step(R, pg, '첫 방문 끝', "1", 1)
    await pg.context.close()

async def multi(b, R, url):
    js = open(os.path.join(HERE, 'fake_room.js')).read()
    pages = {}
    async def relay_for(me):
        async def relay(src, msg):
            for n, o in list(pages.items()):
                if n != me:
                    try: await o.evaluate("m=>window.__deliver&&window.__deliver(m)", msg)
                    except Exception: pass
        return relay
    N = 3 if QUICK else 5
    for i in range(N):
        n = f'친구{i+1}'
        pages[n] = await page(b, R, n, vp=(390, 844) if i == 0 else (200, 300), fake_room=js, relay=await relay_for(n), url=url)
    for n, pg in pages.items():
        await step(R, pg, f'{n} 마을로', "save.settings.auto=false;setAuto(false);warping=false;warp('town');1", 0.3)
    await asyncio.sleep(8)
    acts = ["warping=false;warp('spring');1", "warping=false;warp('pier');setTimeout(()=>{hero.task=null;goFishing(false)},4000);1",
            "warping=false;warp('town');1", "setAuto(true);1", "warping=false;warp('camp');1"]
    for k, (n, pg) in enumerate(pages.items()):
        await step(R, pg, f'{n} 활동', acts[k % len(acts)], 0.2)
    await asyncio.sleep(25)
    first = list(pages.values())[0]
    await step(R, first, '친구 메뉴', "const g=[...net.ghosts.values()][0];if(g){peerMenu(g)};1", 1.5)
    await step(R, first, '친구 메뉴 버튼', "const bs=[...document.querySelectorAll('#talk button')].filter(b=>b.offsetParent);if(bs.length)bs[0].click();1", 4)
    await step(R, first, '마을 바꾸기', "netMove(2);1", 6)
    await step(R, first, '다시 1번 마을', "netMove(1);1", 6)
    for pg in pages.values(): await pg.context.close()

async def main():
    t0 = time.time(); R = Run()
    d = build(); url = 'file://' + d + '/index.html'
    async with async_playwright() as p:
        args = ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required']
        exe = chrome()
        b = await p.chromium.launch(executable_path=exe, args=args) if exe else await p.chromium.launch(args=args)
        for name, fn in (('혼자 놀기', solo), ('처음 온 사람', first_time), ('여럿이 같이', multi)):
            try: await fn(b, R, url)
            except Exception as e: R.err(name, '점검 스크립트 중단: ' + str(e)[:300])
        await b.close()
    shutil.rmtree(d, ignore_errors=True)
    print(f'점검한 장면 {len(R.steps)}개, {int(time.time()-t0)}초')
    for w, m in R.errs: print(f'- [{w}] {m}')
    print('RESULT:', 'OK' if not R.errs else f'FAIL ({len(R.errs)}건)')
    sys.exit(0 if not R.errs else 1)

asyncio.run(main())
