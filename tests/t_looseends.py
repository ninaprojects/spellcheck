"""Loose ends (Dec 15 2026, index.html): Standings faces follow the Dec 15 faces (cream monogram, gold ring only for
whoever showed up today, never all yellow); opening Spill it brings Save and Cancel above the floating tabs; the tabs hide while typing and come back after
(guards for the iOS 26 bug where a fixed bottom bar drifts up after the keyboard closes); on a normal screen the
tabs are never moved."""
import os, json, datetime
from playwright.sync_api import sync_playwright
from brewseed import BREW_SEED
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
H={'a':{'id':'a','name':'Move','type':'yesno','days':[1]*7,'created':1,'createdDay':'2026-12-01','preset':'move','shared':True},
   'b':{'id':'b','name':'Read','type':'yesno','days':[1]*7,'created':2,'createdDay':'2026-12-01','preset':'read'}}
INIT="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');localStorage.setItem('h3c-habits-Nina',JSON.stringify(%s));" % json.dumps(H)
def mk(b,w,scheme,hash,h=800):
    ctx=b.new_context(viewport={'width':w,'height':h},color_scheme=scheme,has_touch=True,is_mobile=True); p=ctx.new_page()
    p.clock.install(time=datetime.datetime(2026,12,15,9,30))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    p.add_init_script(INIT); errs=[]; p.on('pageerror',lambda e: errs.append(str(e)))
    p.goto('file://'+os.path.abspath(APP)+'#'+hash); p.wait_for_timeout(600)
    return ctx,p,errs
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for scheme in ('light','dark'):
        for w in (360,390,430):
            t=f'{scheme} {w}'
            ctx,p,errs=mk(b,w,scheme,'standings')
            r=p.evaluate("[...document.querySelectorAll('#race .fb')].map(a=>[a.classList.contains('on'),getComputedStyle(a.firstChild).fontStyle])")
            ck(f'{t} Standings: nobody has the gold ring before anyone showed up, monograms are italic',r and all(not on and fs=='italic' for on,fs in r),r)
            p.goto(p.url.split('#')[0]+'#today'); p.wait_for_timeout(400)
            p.locator('.deck:not(.covdeck) .htile').first.click(position={'x':20,'y':20}); p.wait_for_timeout(300)
            p.goto(p.url.split('#')[0]+'#standings'); p.wait_for_timeout(400)
            r=p.evaluate("Object.fromEntries([...document.querySelectorAll('#race .fb')].map(a=>[a.getAttribute('aria-label').split(',')[0],a.classList.contains('on')]))")
            ck(f'{t} Standings: only whoever showed up today gets the gold ring',r=={'Nina':True,'Kellye':False,'Lauren':False,'Carolina':False},r)
            ck(f'{t} standings no errors',not errs,errs); ctx.close()
            # Spill it
            ctx,p,errs=mk(b,w,scheme,'today',h=844)
            p.locator('[data-act=brewopen]').first.click(); p.wait_for_timeout(700)
            pos=p.evaluate("(()=>{const n=document.querySelector('nav').getBoundingClientRect().top;return ['brewsave','brewclose'].map(a=>{const r=document.querySelector('[data-act='+a+']').getBoundingClientRect();return [Math.round(r.top),Math.round(r.bottom),Math.round(n)]})})()")
            ck(f'{t} Save and Cancel sit above the floating tabs',all(0<=a<c and bb<=c for a,bb,c in pos),pos)
            ck(f'{t} tabs show before typing',p.evaluate("getComputedStyle(document.querySelector('nav')).visibility")=='visible')
            p.locator('#bi').focus(); p.wait_for_timeout(100)
            ck(f'{t} tabs hide while typing',p.evaluate("document.body.classList.contains('typing')&&getComputedStyle(document.querySelector('nav')).visibility==='hidden'"))
            p.locator('#bi').type('test'); p.wait_for_timeout(100)
            ck(f'{t} typing keeps them hidden after a redraw',p.evaluate("getComputedStyle(document.querySelector('nav')).visibility")=='hidden')
            p.evaluate("document.activeElement.blur()"); p.wait_for_timeout(450)
            ck(f'{t} tabs come back after typing',not p.evaluate("document.body.classList.contains('typing')") and p.evaluate("getComputedStyle(document.querySelector('nav')).visibility")=='visible')
            ck(f'{t} tabs are not moved on a normal screen',p.evaluate("document.querySelector('nav').style.transform")=='')
            p.mouse.wheel(0,400); p.wait_for_timeout(200)
            ck(f'{t} tabs still not moved after scrolling',p.evaluate("document.querySelector('nav').style.transform")=='')
            ck(f'{t} today no errors',not errs,errs); ctx.close()
    # A tick button is not typing
    ctx,p,errs=mk(b,390,'light','today')
    p.locator('.deck:not(.covdeck) .htile').first.click(position={'x':20,'y':20}); p.wait_for_timeout(200)
    ck('ticking a habit does not hide the tabs',not p.evaluate("document.body.classList.contains('typing')")); ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed'); print('ALL PASSED' if not fails else f'{fails} FAILED')
raise SystemExit(1 if fails else 0)
