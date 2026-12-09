"""Feed lines that use the person's name twice (Dec 2026, index.html): the name must show in both places,
never a leftover control character. Clock pinned to Nov 13 2026, no network."""
import os, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0
def ck(name,ok,detail=None):
    global fails
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
log={f'2026-11-{d:02d}':{'a':1} for d in range(1,14)}
SEED=f"""
localStorage.setItem('h3-whoami','Nina');
localStorage.setItem('h3c-prof-Nina',JSON.stringify({{setup:true}}));
localStorage.setItem('h3c-habits-Nina',JSON.stringify({{a:{{id:'a',name:'Move 30 min',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'move'}}}}));
localStorage.setItem('h3c-log-Nina',JSON.stringify({log!r}));
""".replace("'","'")
with sync_playwright() as pw:
    b=pw.chromium.launch(); n=0
    for w in (360,390,430):
        n+=1
        page=b.new_context(viewport={'width':w,'height':800}).new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED)
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(500)
        html=page.evaluate("feedItem({text:'\\u0001 is on a roll. Somebody check on \\u0001.',who:'Nina',id:'x',at:'2026-11-13'})")
        ck(f'{w} no leftover marker when the name is used twice','\u0001' not in html,repr(html))
        ck(f'{w} both places show the name',html.count('<b>Nina</b>')==2,html)
        ck(f'{w} single name still works',page.evaluate("feedItem({text:'\\u0001 did a thing.',who:'Nina',id:'y',at:'2026-11-13'})").count('<b>Nina</b>')==1)
        t=page.evaluate("[...document.querySelectorAll('.feed')].map(e=>e.innerText).join(' ')")
        ck(f'{w} no marker anywhere in the live feed','\u0001' not in t,t)
print('t_feedname:', 'FAIL' if fails else 'PASS', f'({n} widths)')
raise SystemExit(1 if fails else 0)
