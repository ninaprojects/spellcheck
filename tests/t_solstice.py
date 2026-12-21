"""The winter solstice tag on Today's sky card (index.html, SKY_DAYS). On Dec 21, 2026 the tag names the solstice
and keeps the sign change, fits inside the card at phone width, and other days are unchanged. Every outside request
is blocked. Never touches the real database."""
import os, sys, json, datetime, tempfile
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:300])
PROF = {'setup': True}
INIT = "localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',%s);" % json.dumps(json.dumps(PROF))

def tag_on(b, day, w=375, shot=None):
    ctx = b.new_context(viewport={'width': w, 'height': 760}, has_touch=True); p = ctx.new_page()
    p.clock.install(time=datetime.datetime(2026, 12, day, 10, 0))
    p.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(INIT); errs = []; p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('file://' + APP + '#today'); p.wait_for_selector('.tc .tag'); p.clock.run_for(500)
    t = p.evaluate("document.querySelector('.tc .tag').textContent")
    fit = p.evaluate("(()=>{const g=document.querySelector('.tc .tag').getBoundingClientRect(),c=document.querySelector('.tc').getBoundingClientRect();return g.left>=c.left-1&&g.right<=c.right+1})()")
    if shot: p.locator('.tc').first.screenshot(path=shot)
    ctx.close(); return t, fit, errs

with sync_playwright() as pw:
    b = pw.chromium.launch()
    shot = os.path.join(tempfile.gettempdir(), 'solstice_tag.png')
    t, fit, errs = tag_on(b, 21, shot=shot)
    ck('Dec 21 tag names the winter solstice and the sign change', t == 'Winter solstice, Sun enters Capricorn', t)
    ck('the tag fits inside the sky card at 375px', fit)
    ck('no page errors on Dec 21', not errs, errs)
    t2, _, _ = tag_on(b, 23)
    ck('Dec 23 tag is unchanged', t2 == 'Full Moon in Cancer', t2)
    t3, fit3, _ = tag_on(b, 21, w=320)
    ck('the tag still fits at 320px', fit3)
    b.close()
print(f'{checks - fails}/{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
