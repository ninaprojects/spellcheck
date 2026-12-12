"""Glass lens tab bar (index.html): four icon tabs, the selected one stretches and shows its word,
the bar is pinned near the bottom. Light and dark. Firebase blocked. Never touches the real database."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name)
def T(page,sel): return (page.locator(sel).first.text_content() or '').strip()
def days(a,b): return [f'2026-11-{d:02d}' for d in range(a,b+1)]
init="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));"
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for scheme in ('light','dark'):
        for w in (360,390,430):
            page=b.new_context(viewport={'width':w,'height':844},color_scheme=scheme,device_scale_factor=2).new_page()
            page.clock.install(time=datetime.datetime(2026,12,12,12,0,0))
            page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            page.add_init_script(init)
            errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
            page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('nav a')
            for tab in ('today','coven','habits','me'):
                page.click(f'nav a[data-tab={tab}]'); page.wait_for_timeout(450)
                k=f'{scheme} {w} {tab}'
                ck(f'{k}: four icons',page.locator('nav a svg').count()==4)
                wd=page.evaluate("[...document.querySelectorAll('nav a')].map(a=>({on:a.classList.contains('on'),w:a.getBoundingClientRect().width,h:a.getBoundingClientRect().height,word:a.querySelector('span').getBoundingClientRect().width,fit:a.scrollWidth<=a.clientWidth+1}))")
                on=[x for x in wd if x['on']]; off=[x for x in wd if not x['on']]
                ck(f'{k}: one selected, wider, word shown',len(on)==1 and on[0]['w']>off[0]['w'] and on[0]['word']>12 and on[0]['fit'])
                ck(f'{k}: other words hidden, tap targets 44px or more',all(x['word']<=1 and x['w']>=44 and x['h']>=44 for x in off))
                gap=page.evaluate("innerHeight-document.querySelector('nav').getBoundingClientRect().bottom")
                ck(f'{k}: bar pinned to the bottom',0<=gap<=14)
                if w==390 or tab=='coven': page.screenshot(path=f'/tmp/lens-{scheme}-{w}-{tab}.png')
            ck(f'{scheme} {w}: no page errors',not errs)
    b.close()
print(f'{checks-fails}/{checks} passed')
raise SystemExit(1 if fails else 0)
