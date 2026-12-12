"""Fonts (Dec 2026, index.html): Noto Serif Display is only for the Spell Check wordmark. Every other serif is
Instrument Serif, and the interface text is Instrument Sans (Dec 12 2026, replaced Inter). Walks each screen and checks the computed font of every element with text. No network."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(n,ok,d=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',n,'' if d is None else str(d)[:300])
H={'a':{'id':'a','name':'Move 30 min','type':'yesno','days':[1]*7,'shared':True,'created':1,'createdDay':'2026-11-01','preset':'move'}}
log={f'2026-12-0{d}':{'a':1} for d in range(1,8)}
SEED=f"""localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({{setup:true,big3:{{sun:'Libra',moon:'Pisces',rising:'Sagittarius'}}}}));
localStorage.setItem('h3c-habits-Nina',JSON.stringify({json.dumps(H)}));localStorage.setItem('h3c-log-Nina',JSON.stringify({json.dumps(log)}));"""
NOTO="""[...document.querySelectorAll('body *')].filter(e=>e.childNodes.length&&[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())&&getComputedStyle(e).fontFamily.includes('Noto Serif Display')&&!e.closest('.brand')).map(e=>(e.className||e.tagName)+': '+e.textContent.trim().slice(0,30))"""
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390):
        ctx=b.new_context(viewport={'width':w,'height':800}); p=ctx.new_page()
        p.clock.install(time=datetime.datetime(2026,12,8,12,0,0))
        p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        p.add_init_script(SEED)
        p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_timeout(600)
        ck(f'{w} interface text is Instrument Sans, and Inter is gone',p.evaluate("getComputedStyle(document.body).fontFamily").startswith('"Instrument Sans"') and p.evaluate("!document.documentElement.outerHTML.match(/font-family:Inter,|px Inter,|family=Inter/)"))
        ck(f'{w} wordmark is Noto Serif Display',p.evaluate("getComputedStyle(document.querySelector('.brand')).fontFamily").startswith('"Noto Serif Display"'))
        for h in ['#today','#coven','#standings','#habits','#habit/a','#edit/a','#me','#me/settings','#person/Kellye','#setup','#add']:
            p.evaluate(f"location.hash='{h}'"); p.wait_for_timeout(250)
            bad=p.evaluate(NOTO); ck(f'{w} {h} has no Noto outside the wordmark',not bad,bad)
        p.evaluate("location.hash='#habit/a'"); p.wait_for_timeout(250)
        ck(f'{w} habit page title in Instrument Serif',p.evaluate("getComputedStyle(document.querySelector('.h1')).fontFamily").startswith('"Instrument Serif"'))
        p.evaluate("location.hash='#today'"); p.wait_for_timeout(250)
        bq=p.locator('.brewcard .bq')
        if bq.count():
            ck(f'{w} brew question in Instrument Serif',p.evaluate("getComputedStyle(document.querySelector('.brewcard .bq')).fontFamily").startswith('"Instrument Serif"'))
            p.click('[data-act=brewopen]'); p.wait_for_timeout(200); bad=p.evaluate(NOTO); ck(f'{w} brew open has no Noto',not bad,bad)
        p.evaluate("location.hash='#coven'"); p.wait_for_timeout(250)
        if p.locator('[data-act=reopen]').count():
            p.click('[data-act=reopen]'); p.wait_for_timeout(200); bad=p.evaluate(NOTO); ck(f'{w} vote sheet has no Noto',not bad,bad)
        ck(f'{w} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ctx.close()
print(f't_fonts.py: {checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
