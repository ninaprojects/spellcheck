"""Header system (Dec 2026, index.html): each tab has a serif page title with an accent rule, the title collapses as the page
scrolls, the accent follows the tab, and Today keeps one status strip (showed up = yellow ring, did the coven habit = teal
check) with no duplicate faces in the coven card. Clock pinned to Nov 13 2026 3:42pm, no network."""
import os, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED="""
localStorage.setItem('h3-whoami','Nina');
localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));
const hb=(id,n)=>({[id]:{id,name:n,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'move'}});
localStorage.setItem('h3c-habits-Nina',JSON.stringify(hb('a','Move')));
localStorage.setItem('h3c-habits-Kellye',JSON.stringify(hb('k','Move')));
localStorage.setItem('h3c-log-Kellye',JSON.stringify({'2026-11-13':{k:1}}));
"""
TABS=[('#today','Today','#FF6FA8'),('#coven','Coven','#8E78C8'),('#habits','Habits','#4FB5A5'),('#me','Me','#D9B45A')]
def rgb(h): return 'rgb(%d, %d, %d)'%tuple(int(h[i:i+2],16) for i in (1,3,5))
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx=b.new_context(viewport={'width':w,'height':700}); page=ctx.new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED); errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
        for h,title,col in TABS:
            page.goto('file://'+os.path.abspath(APP)+h); page.wait_for_selector('.pghd'); page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(350)
            ck(f'{w} {title} title text',page.evaluate("document.querySelector('.pgtitle').textContent")==title)
            ck(f'{w} {title} accent rule color',page.evaluate("getComputedStyle(document.querySelector('.pgrule')).backgroundColor")==rgb(col),
               page.evaluate("getComputedStyle(document.querySelector('.pgrule')).backgroundColor"))
            ck(f'{w} {title} title is serif',"Instrument Serif" in page.evaluate("getComputedStyle(document.querySelector('.pgtitle')).fontFamily"))
            ck(f'{w} {title} no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            big=page.evaluate("parseFloat(getComputedStyle(document.querySelector('.pgtitle')).fontSize)")
            page.evaluate("document.body.style.minHeight='2400px';window.scrollTo(0,200)"); page.wait_for_timeout(250)
            small=page.evaluate("parseFloat(getComputedStyle(document.querySelector('.pgtitle')).fontSize)")
            top=page.evaluate("document.querySelector('.pghd').getBoundingClientRect().top")
            ck(f'{w} {title} title shrinks on scroll',big>=37 and small<=23,(big,small))
            ck(f'{w} {title} header stays pinned',abs(top)<=1,top)
            ck(f'{w} {title} collapsed header is slim',page.evaluate("document.querySelector('.pghd').getBoundingClientRect().height")<=(90 if title=='Today' else 60),
               page.evaluate("document.querySelector('.pghd').getBoundingClientRect().height"))
            page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(250)
            ck(f'{w} {title} expands again at the top',page.evaluate("parseFloat(getComputedStyle(document.querySelector('.pgtitle')).fontSize)")>=37)
        # Today strip: one status row, coven card has no duplicate faces
        page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.strip')
        ck(f'{w} strip lives inside the pinned header',page.evaluate("!!document.querySelector('.pghd .strip')"))
        ck(f'{w} coven section has no avatar row',page.evaluate("[...document.querySelectorAll('.covsec')].every(c=>!c.querySelector('.av'))"))
        page.evaluate("localStorage.clear()")
        ctx.close()
        ctx=b.new_context(viewport={'width':w,'height':700}); page=ctx.new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED); page.on('pageerror',lambda e: errs.append(str(e)))
        page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.strip'); page.wait_for_timeout(300)
        page.click('[data-act=cov]'); page.wait_for_timeout(300)
        ck(f'{w} marking the coven habit adds your check',page.evaluate("document.querySelectorAll('.strip .cbd').length")>=1,
           page.evaluate("document.querySelectorAll('.strip .cbd').length"))
        ck(f'{w} coven section names who is done',page.evaluate("document.querySelector('.covsec').innerText.includes('Waiting on')||document.querySelector('.covsec').innerText.includes('All four')"),
           page.evaluate("document.querySelector('.covsec').innerText"))
        ck(f'{w} strip aria label mentions the coven habit',"coven habit" in page.evaluate("document.querySelector('.strip').getAttribute('aria-label')"))
        page.evaluate("window.scrollTo(0,0)"); page.wait_for_timeout(300)
        ck(f'{w} Today header is compact at the top',page.evaluate("Math.round(document.querySelector('.pghd').getBoundingClientRect().height)")<=80,page.evaluate("Math.round(document.querySelector('.pghd').getBoundingClientRect().height)"))
        ck(f'{w} avatars sit on the title row, right of Today',page.evaluate("(()=>{const t=document.querySelector('.pgtitle').getBoundingClientRect(),s=document.querySelector('.pghd .strip').getBoundingClientRect();return s.left>=t.right-2&&s.top>=t.top-6&&s.bottom<=t.bottom+6&&s.right<=innerWidth-16})()"))
        ck(f'{w} four avatars at 28px',page.evaluate("[...document.querySelectorAll('.pghd .strip .av')].map(a=>Math.round(a.getBoundingClientRect().width)).join()")=='28,28,28,28')
        ck(f'{w} no sentence under the title, aria label keeps it',page.evaluate("!document.querySelector('.pghd .strip .small')&&/of 4|All four|Nobody/.test(document.querySelector('.strip').getAttribute('aria-label'))"))
        ck(f'{w} check badge is small',page.evaluate("(()=>{const c=document.querySelector('.pghd .strip .cbd');return !c||c.getBoundingClientRect().width<=13})()"))
        ck(f'{w} no sideways scroll on Today',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} habits ring present',page.evaluate("!!document.querySelector('.hhead .pring')"))
        ck(f'{w} habits section label is small caps teal, not a card title',page.evaluate("(()=>{const e=document.querySelector('.hhead .label.mine'),c=getComputedStyle(e);return c.textTransform==='uppercase'&&c.color==='rgb(23, 119, 106)'})()"))
        ck(f'{w} no page errors',not errs,errs); ctx.close()
print(f'{checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
