"""Habit icons everywhere (Dec 2026, index.html): the habit icon shows on the coven habit card, archived rows, Group habits,
habit posts in Lately (done state teal, other posts have none), the four vote options and the habit detail page.
Clock pinned to Nov 13 2026 3:42pm, no network."""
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
const H=(id,n,pre,extra)=>Object.assign({id,name:n,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:pre},extra||{});
localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:H('a','Move','move'),g1:H('g1','Walk together','outside',{groupId:'g1',groupOwner:'Nina'}),z:H('z','Zzz custom thing',undefined,{shared:false}),o:H('o','Old one','read',{archived:true,shared:false})}));
localStorage.setItem('h3c-habits-Kellye',JSON.stringify({k:H('k','Move','move')}));
localStorage.setItem('h3c-log-Kellye',JSON.stringify({'2026-11-12':{k:1}}));
localStorage.setItem('h3c-log-Nina',JSON.stringify({'2026-11-13':{a:1}}));
"""
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx=b.new_context(viewport={'width':w,'height':800}); page=ctx.new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED); errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
        U='file://'+os.path.abspath(APP)
        def go(h,sel):
            page.goto(U+h); page.wait_for_selector(sel); page.wait_for_timeout(350)
        go('#today','.card.bar')
        ck(f'{w} coven habit card has an icon',page.evaluate("!!document.querySelector('.card.bar .hico')"))
        ck(f'{w} no sideways scroll on Today',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        go('#habits','.pgtitle')
        ck(f'{w} archived row has an icon',page.evaluate("[...document.querySelectorAll('.card')].filter(c=>c.innerText.includes('Old one')).every(c=>!!c.querySelector('.hico'))"))
        ck(f'{w} custom habit falls back to an icon',page.evaluate("[...document.querySelectorAll('.hcard')].every(r=>!!r.querySelector('.hico svg'))"))
        go('#coven','.feed')
        ck(f'{w} group habit row has an icon',page.evaluate("[...document.querySelectorAll('.habit')].filter(h=>h.innerText.includes('Walk together')).every(h=>!!h.querySelector('.hico'))"))
        fin=page.evaluate("[...document.querySelectorAll('.feed')].filter(f=>f.innerText.includes('Move')||f.innerText.includes('Kellye')).map(f=>!!f.querySelector('.fbody .hico.sm.dn'))")
        ck(f'{w} habit post shows a teal icon',any(fin),fin)
        ck(f'{w} feed icons are round',page.evaluate("[...document.querySelectorAll('.feed .hico')].every(e=>{const r=e.getBoundingClientRect();return Math.abs(r.width-r.height)<1&&r.width<=32})"))
        ck(f'{w} brew post has no icon',page.evaluate("[...document.querySelectorAll('.feed')].filter(f=>f.innerText.includes('Brew')).every(f=>!f.querySelector('.hico'))"))
        ck(f'{w} feed text not clipped',page.evaluate("[...document.querySelectorAll('.feed .fbody>div')].every(e=>e.scrollWidth<=e.clientWidth+1)"))
        ck(f'{w} no sideways scroll on Coven',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        page.click('[data-act=reopen]'); page.wait_for_selector('#votesheet .vrow'); page.wait_for_timeout(250)
        ck(f'{w} vote icons are round',page.evaluate("[...document.querySelectorAll('#votesheet .hico')].every(e=>{const r=e.getBoundingClientRect();return Math.abs(r.width-r.height)<1&&r.width<=32})"))
        ck(f'{w} four vote options have icons',page.evaluate("document.querySelectorAll('#votesheet .vrow .hico').length")==4)
        ck(f'{w} vote text not clipped',page.evaluate("[...document.querySelectorAll('#votesheet .vname')].every(e=>e.scrollWidth<=e.clientWidth+1)"))
        ck(f'{w} vote sheet no sideways scroll',page.evaluate("(()=>{const v=document.querySelector('#votesheet .vs');return v.scrollWidth<=v.clientWidth})()"))
        go('#habit/a','.hico.lg')
        ck(f'{w} detail has a large icon',page.evaluate("!!document.querySelector('.hico.lg svg')"))
        ck(f'{w} detail icon is teal when done today',page.evaluate("document.querySelector('.hico.lg').classList.contains('dn')"))
        go('#habit/z','.hico.lg')
        ck(f'{w} detail icon is plain when not done',page.evaluate("!document.querySelector('.hico.lg').classList.contains('dn')"))
        ck(f'{w} no page errors',not errs,errs); ctx.close()
print(f'{checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
