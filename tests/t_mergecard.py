"""Today habits card with the coven section merged in (Dec 2026, index.html): one card with two peer sections, YOUR HABITS (teal, with the ring) and THE COVEN, THIS WEEK (lavender), no card title, the habit rows, a quiet
"Add a habit" link, then a hairline and "The coven, this week" with this week's habit and the spell as ordinary check-circle
rows. Done uses the same circle everywhere. Teal means mine, lavender means ours: coven rows turn lavender when done, not teal. No "Not started yet" line. Since Dec 9 2026 both sections are italic serif headers (Your habits, The coven, this week).
Clock pinned to Nov 10 2026, Firebase blocked. Never touches the real database."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
def seed(log):
    return ("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Leo'}}));"
    "const H=(id,n,p)=>({id,name:n,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:p});"
    "localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:H('a','Move 30 min','move'),b:H('b','Meditate 10 min','meditate'),c:H('c','OOTD','ootd')}));"
    "localStorage.setItem('h3c-log-Nina',JSON.stringify("+log+"));")
def mk(b,w,log="{}"):
    ctx=b.new_context(viewport={'width':w,'height':900}); p=ctx.new_page(); errs=[]
    p.on('pageerror',lambda e: errs.append(str(e)))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.clock.install(time=datetime.datetime(2026,11,10,13,0,0)); p.add_init_script(seed(log))
    p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_selector('.covsec',timeout=15000); p.wait_for_timeout(500)
    return ctx,p,errs
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx,p,errs=mk(b,w)
        ck(f'{w} one card holds habits and coven',p.evaluate("(()=>{const c=document.querySelector('.covsec').closest('.card');return !!c&&!!c.querySelector('.hhead')&&c.querySelector('.hhead .sh2.mine').textContent.trim()==='Your habits'})()"))
        ck(f'{w} the old separate coven card is gone',p.locator('.card.bar').count()==0)
        ck(f'{w} both section headers are italic serif and the same size',p.evaluate("(()=>{const a=getComputedStyle(document.querySelector('.hhead .sh2.mine')),b=getComputedStyle(document.querySelector('.covsec .cvhd>.sh2'));return a.fontStyle==='italic'&&b.fontStyle==='italic'&&a.fontSize===b.fontSize})()"))
        ck(f'{w} section headers share the ink colour',p.evaluate("(()=>getComputedStyle(document.querySelector('.hhead .sh2.mine')).color===getComputedStyle(document.querySelector('.covsec .cvhd>.sh2')).color)()"))
        ck(f'{w} the habits card has one header per section, no extra card title',p.evaluate("document.querySelectorAll('.hhead .sh2').length===1"))
        ck(f'{w} coven label text',p.locator('.covsec .cvhd>.sh2').text_content().strip()=='The coven, this week')
        ck(f'{w} coven habit and spell are habit rows',p.locator('.covsec .habit').count()==2)
        ck(f'{w} no Done for today pill',p.locator('.covsec .pill').count()==0)
        ck(f'{w} no Not started yet line',p.locator('.body').first.text_content().find('Not started yet')<0)
        ck(f'{w} Add a habit link is a text link, 44px tap target',p.evaluate("(()=>{const a=document.getElementById('addhabit');const r=a.getBoundingClientRect();return a.classList.contains('link')&&r.height>=44})()"))
        ck(f'{w} Add a habit opens the New habit screen',(p.click('#addhabit'),p.wait_for_timeout(300),p.evaluate("location.hash")=='#add')[2])
        ctx.close()
        ctx,p,errs=mk(b,w)
        lab=p.evaluate("getComputedStyle(document.querySelector('.covsec .cvhd>.sh2')).fontStyle")
        ck(f'{w} coven section header is italic',lab=='italic',lab)
        ck(f'{w} coven icon not done is lavender',p.evaluate("getComputedStyle(document.querySelector('.covsec .habit .hico')).color")=='rgb(107, 78, 138)')
        ck(f'{w} coven wheel starts at 0 of 2, lavender',p.evaluate("(()=>{const r=document.querySelector('.covsec .cvhd .cring');return !!r&&r.textContent.trim()==='0/2'&&r.getAttribute('aria-label')==='0 of 2 done'&&getComputedStyle(r,'::before').backgroundImage.includes('142, 120, 200')})()"))
        ck(f'{w} coven wheel is the same size as the habits ring',p.evaluate("document.querySelector('.cring').getBoundingClientRect().width===document.querySelector('.pring').getBoundingClientRect().width"))
        # tap both coven checks: they turn teal like habit rows
        p.locator('.covsec .check').nth(0).click(); p.wait_for_timeout(300)
        ck(f'{w} coven wheel counts the coven habit',p.locator('.covsec .cring').text_content().strip()=='1/2')
        p.locator('.covsec .check').nth(1).click(); p.wait_for_timeout(300)
        ck(f'{w} both coven checks are on after tapping',p.locator('.covsec .check.on').count()==2)
        ck(f'{w} coven wheel counts the spell too',p.locator('.covsec .cring').text_content().strip()=='2/2')
        ico=p.evaluate("[...document.querySelectorAll('.covsec .hico')].map(e=>getComputedStyle(e).color)")
        ck(f'{w} coven habit icon is white on the lavender card, not teal',ico[0]=='rgb(255, 255, 255)',ico)
        ck(f'{w} spell icon stays gold when done, not teal',ico[1]=='rgb(255, 201, 79)',ico)
        ck(f'{w} coven done cards fill lavender',p.evaluate("[...document.querySelectorAll('.covsec .habit:has(.check.on)')].every(e=>getComputedStyle(e).backgroundColor==='rgb(107, 78, 138)')"))
        ck(f'{w} the whole coven card is the tap target, at least 44px',p.evaluate("[...document.querySelectorAll('.covsec .htile')].every(c=>{const a=c.querySelector('.check').getBoundingClientRect(),r=c.getBoundingClientRect();return a.height>=44&&a.width>=r.width-4&&a.height>=r.height-4})"))
        p.locator('.habit .check').first.click(position={'x':20,'y':20}); p.wait_for_timeout(300)
        mine=p.evaluate("getComputedStyle(document.querySelector('.habit:not(.covsec .habit):has(.check.on)')).backgroundColor")
        ck(f'{w} my own habit still turns teal',mine=='rgb(23, 119, 106)',mine)
        ck(f'{w} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} no page errors',not errs,errs)
        ctx.close()
    ctx,p,errs=mk(b,390,"{'2026-11-10':{a:1,b:1,c:1}}")
    ck('all done: the all-done line shows',p.locator('.alldone').count()==1)
    ctx.close()
print(f't_mergecard.py: {checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
