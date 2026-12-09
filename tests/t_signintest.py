"""Step 2a sign-in test page (Dec 2026, signin-test.html). Checks it loads, never loads the database or the
app's manifest, shows how it was opened, and reports a missing Firebase plainly. No network."""
import os
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
PAGE=os.path.join(HERE,'..','signin-test.html')
fails=0
def ck(n,ok,d=None):
    global fails
    if not ok: fails+=1; print('FAIL',n,'' if d is None else str(d)[:200])
src=open(PAGE,encoding='utf-8').read()
ck('never loads the database script','firebase-database' not in src and 'databaseURL' not in src)
ck('no manifest link, so the Home Screen icon opens this page','rel="manifest"' not in src)
ck('opens full screen from the Home Screen','apple-mobile-web-app-capable' in src)
ck('loads the sign-in script','firebase-auth-compat' in src)
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        p=b.new_context(viewport={'width':w,'height':800}).new_page()
        p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        errs=[];p.on('pageerror',lambda e: errs.append(str(e)))
        p.goto('file://'+os.path.abspath(PAGE)); p.wait_for_timeout(300)
        ck(f'{w} says how it was opened',p.locator('#mode').text_content().strip()=='Opened as: browser tab')
        ck(f'{w} explains a failed load',p.locator('#out').text_content().startswith('Could not load Firebase'))
        ck(f'{w} text boxes are 16px or larger',p.evaluate("[...document.querySelectorAll('input')].every(i=>parseFloat(getComputedStyle(i).fontSize)>=16)"))
        ck(f'{w} no page errors',not errs,errs)
        ck(f'{w} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
print('t_signintest:','FAIL' if fails else 'PASS')
raise SystemExit(1 if fails else 0)
