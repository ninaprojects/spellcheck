"""Group habits on Today (Dec 12 2026, index.html). A group habit with 2 or more people in it moves from Your habits
to The coven, this week, right under the coven habit and above the spell. Its line says who in the group is done
("Nina is done. Waiting on Kellye."), it turns lavender when done, the teal ring stops counting it and the coven wheel
counts it. A group habit only you are in stays in Your habits. Clock pinned to Nov 10 2026, Firebase blocked."""
import os, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
def seed(kellye_in,log,extra=''):
    s=("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Leo'}}));"
    "const H=(id,n,p,x)=>Object.assign({id,name:n,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:p},x||{});"
    "localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:H('a','Move 30 min','move'),b:H('b','Meditate 10 min','meditate',{created:2}),c:H('c','OOTD','ootd',{created:3}),g:H('g','Read 10 pages','read',{groupId:'g',groupOwner:'Nina',created:5})}));")
    if kellye_in: s+="localStorage.setItem('h3c-habits-Kellye',JSON.stringify({k:H('k','Read 10 pages','read',{groupId:'g',groupOwner:'Nina'})}));"
    return s+"localStorage.setItem('h3c-log-Nina',JSON.stringify("+log+"));"+extra
def mk(b,w,kin,log="{}",extra=''):
    ctx=b.new_context(viewport={'width':w,'height':1400}); p=ctx.new_page(); errs=[]
    p.on('pageerror',lambda e: errs.append(str(e)))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.clock.install(time=datetime.datetime(2026,11,10,13,0,0)); p.add_init_script(seed(kin,log,extra))
    p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_selector('.covsec',timeout=15000); p.wait_for_timeout(500)
    return ctx,p,errs
NAMES="[...document.querySelectorAll('.covsec .name, .covsec .name2')].map(e=>e.textContent.trim())"
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx,p,errs=mk(b,w,False)
        ck(f'{w} group with only you stays in Your habits',p.evaluate(NAMES).count('Read 10 pages')==0)
        ck(f'{w} ring counts it when only you are in',p.locator('.pring b').text_content().strip()=='0/4')
        ctx.close()
        ctx,p,errs=mk(b,w,True)
        names=p.evaluate(NAMES)
        ck(f'{w} two-person group sits under the coven habit, above the spell',names[1:3]==['Read 10 pages',"This week's spell"],names)
        ck(f'{w} your own habits never show the group line',p.evaluate("[...document.querySelectorAll('.habit')].filter(r=>!r.closest('.covsec')).every(r=>!/done yet|Waiting on|are done/.test(r.innerText))"))
        ck(f'{w} not listed in Your habits too',p.evaluate("[...document.querySelectorAll('.habit .name')].filter(e=>!e.closest('.covsec')).map(e=>e.textContent)").count('Read 10 pages')==0)
        ck(f'{w} teal ring counts only your own habits',p.locator('.pring b').text_content().strip()=='0/3')
        ck(f'{w} coven wheel counts it',p.locator('.cring b').text_content().strip()=='0/3')
        row=p.locator('.covsec .habit').filter(has_text='Read 10 pages')
        ck(f'{w} nobody done line',row.locator('.small').first.text_content().strip()=='Nobody is done yet. Be the first.')
        ck(f'{w} no Shared tag in the coven',row.locator('.tags').count()==0)
        row.locator('.check').click(); p.wait_for_timeout(400)
        row=p.locator('.covsec .habit').filter(has_text='Read 10 pages')
        ck(f'{w} tapping marks it done',row.locator('.check.on').count()==1)
        ck(f'{w} who is done line',row.locator('.small').first.text_content().strip()=='Nina is done. Waiting on Kellye.')
        ck(f'{w} done state is lavender',p.evaluate("getComputedStyle(document.querySelector('.covsec .habit:has(.check.on) .check.on')).backgroundColor")=='rgb(239, 234, 248)')
        ck(f'{w} wheel moves to 1/3',p.locator('.cring b').text_content().strip()=='1/3')
        ck(f'{w} teal ring unchanged',p.locator('.pring b').text_content().strip()=='0/3')
        ck(f'{w} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} no page errors',not errs,errs)
        ctx.close()
        # seed both logs in a fresh context: a reload under the fake clock can drop localStorage writes
        ctx,p,errs=mk(b,w,True,"{'2026-11-10':{g:1}}","localStorage.setItem('h3c-log-Kellye',JSON.stringify({'2026-11-10':{k:1}}));")
        line=p.locator('.covsec .habit').filter(has_text='Read 10 pages').locator('.small').first.text_content().strip()
        ck(f'{w} everyone done line',line=='Nina and Kellye are done.',line)
        ctx.close()
    b.close()
print(f't_grouptoday.py: {checks} checks, {fails} failed')
