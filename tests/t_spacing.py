"""Tighter spacing (Dec 12 2026, index.html): the habits ring matches the coven ring, sections sit close, tap targets stay."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
H={'a':{'id':'a','name':'Move','type':'yesno','days':[1]*7,'shared':True,'created':1,'createdDay':'2026-12-01','preset':'move'}}
INIT="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');localStorage.setItem('h3c-habits-Nina',JSON.stringify(%s));" % json.dumps(H)
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for scheme in ('light','dark'):
        for w in (360,390,430):
            ctx=b.new_context(viewport={'width':w,'height':760},color_scheme=scheme); page=ctx.new_page()
            page.clock.install(time=datetime.datetime(2026,12,12,9,30))
            page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            page.add_init_script(INIT); errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
            page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.pring')
            size=lambda q: page.evaluate("(q)=>{const r=document.querySelector(q).getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)]}",q)
            ck(f'{scheme} {w} habits ring is 56px, like the coven ring',size('.pring')==[56,56],size('.pring'))
            ck(f'{scheme} {w} habit check stays a 44px target',min(size('.habit .check'))>=44,size('.habit .check'))
            ck(f'{scheme} {w} the top row sits 24px below the status bar (clear of the iOS blur)',page.evaluate("getComputedStyle(document.querySelector('.top')).paddingTop")=='24px')
            ck(f'{scheme} {w} sections sit 8px apart',page.evaluate("getComputedStyle(document.querySelector('.body')).rowGap")=='8px')
            ck(f'{scheme} {w} no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            ck(f'{scheme} {w} no errors',not errs,errs)
            ctx.close()
    b.close()
print(f't_spacing.py: {checks} checks, {fails} failed')
raise SystemExit(1 if fails else 0)
