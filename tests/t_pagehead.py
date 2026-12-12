"""Page headings (Dec 12, 2026, index.html, approved by Nina). Every tab shows its big serif title, which shrinks and stays
pinned on scroll. Only Today keeps the small line above it (the date). Coven, Habits and Me drop the repeated line
("Your coven", "Yours", "Just you"). Standings and Photos show the Coven title too, so the sub-tab row does not jump.
Clock pinned to Dec 12 2026, Firebase blocked. Never touches the real database."""
import os, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));"
PAGES=[('#coven','Coven'),('#standings','Coven'),('#photos','Coven'),('#habits','Habits'),('#me','Me'),('#me/settings','Me')]
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx=b.new_context(viewport={'width':w,'height':760}); p=ctx.new_page(); errs=[]
        p.on('pageerror',lambda e: errs.append(str(e)))
        p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        p.clock.install(time=datetime.datetime(2026,12,12,10,0,0)); p.add_init_script(SEED)
        p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_selector('.pghd'); p.wait_for_timeout(400)
        ck(f'{w} Today keeps its date line',p.evaluate("!!document.querySelector('.pghd .pgeb')&&document.querySelector('.pgtitle').textContent==='Today'"))
        tops={}
        for h,title in PAGES:
            p.goto('file://'+os.path.abspath(APP)+h); p.wait_for_selector('.pghd'); p.evaluate("window.scrollTo(0,0)"); p.wait_for_timeout(400)
            ck(f'{w} {h} shows the {title} title',p.evaluate("document.querySelector('.pghd .pgtitle').textContent")==title)
            ck(f'{w} {h} has no line above the title',p.evaluate("!document.querySelector('.pgeb')"))
            ck(f'{w} {h} title rule shows',p.evaluate("!!document.querySelector('.pghd .pgrule')"))
            ck(f'{w} {h} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            tops[h]=p.evaluate("Math.round(document.querySelector('.body > .seg').getBoundingClientRect().top)")
        ck(f'{w} Coven sub-tab row stays put across The Tea, Standings and Photos',max(tops['#coven'],tops['#standings'],tops['#photos'])-min(tops['#coven'],tops['#standings'],tops['#photos'])<=2,tops)
        ck(f'{w} no page errors',not errs,errs); ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed'); raise SystemExit(1 if fails else 0)
