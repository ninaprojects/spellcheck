"""Heading system (Dec 2026, index.html). Page titles are roman serif with a small caps eyebrow. A card or section heading is
italic serif (class hsec). Small caps stay for labels: eyebrows, field labels, tabs, tags and the divider inside a card
(YOUR HABITS, THE COVEN, THIS WEEK). No standalone card heading is left in small caps.
Clock pinned to Nov 10 2026, Firebase blocked. Never touches the real database."""
import os, json, datetime
from playwright.sync_api import sync_playwright
from brewseed import BREW_SEED
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED=("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Leo',moon:'Sagittarius',rising:'Scorpio'},birth:{date:'1991-02-14'}}));"
"const H=(id,n,p)=>({id,name:n,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:p});"
"localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:H('a','Move 30 min','move'),b:H('b','Meditate 10 min','meditate'),c:H('c','OOTD','ootd')}));")
def go(b,w,h):
    ctx=b.new_context(viewport={'width':w,'height':900}); p=ctx.new_page(); errs=[]
    p.on('pageerror',lambda e: errs.append(str(e)))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    p.clock.install(time=datetime.datetime(2026,11,10,13,0,0)); p.add_init_script(SEED)
    p.goto('file://'+os.path.abspath(APP)+h); p.wait_for_selector('nav',timeout=15000); p.wait_for_timeout(600)
    return ctx,p,errs
STYLE="(sel)=>{const e=document.querySelector(sel);const c=getComputedStyle(e);return {f:c.fontFamily,i:c.fontStyle,t:c.textTransform,s:c.fontSize}}"
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx,p,errs=go(b,w,'#today')
        st=p.evaluate(STYLE,'.skylab.hsec')
        ck(f'{w} Your sky today is italic serif, not small caps','Instrument Serif' in st['f'] and st['i']=='italic' and st['t']=='none',st)
        ck(f'{w} Today date sits right of the title in italic serif',p.evaluate("(()=>{const e=getComputedStyle(document.querySelector('.pgeb'));return e.textTransform==='none'&&e.fontStyle==='italic'&&e.fontFamily.includes('Instrument Serif')})()"))
        ck(f'{w} brew label stays small caps',p.evaluate("getComputedStyle(document.querySelector('.brewcard .label')).textTransform")=='uppercase')
        ck(f'{w} habits and coven sections on Today are italic headers',p.evaluate("(()=>{const a=[...document.querySelectorAll('.hhead .sh2.mine,.covsec .cvhd>.sh2')];return a.length===2&&a.every(e=>getComputedStyle(e).fontStyle==='italic')})()"))
        ck(f'{w} no sideways scroll on Today',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} no page errors on Today',not errs,errs); ctx.close()
        for h,sel,txt in (('#me','.hsec','Shared habits'),('#habits/overall','.hsec','Since you started each one')):
            ctx,p,errs=go(b,w,h.replace('/overall',''))
            if h.endswith('/overall'): p.click('.seg button >> nth=1'); p.wait_for_selector('.stats3'); p.wait_for_timeout(300)
            hs=p.evaluate("[...document.querySelectorAll('.hsec')].map(e=>e.textContent.trim())")
            ck(f'{w} {h} has the heading {txt} as italic serif',txt in hs,hs)
            bad=p.evaluate("[...document.querySelectorAll('.hsec')].filter(e=>getComputedStyle(e).textTransform==='uppercase'||!getComputedStyle(e).fontFamily.includes('Instrument Serif')).length")
            ck(f'{w} {h} every hsec is serif and not uppercase',bad==0,bad)
            ck(f'{w} {h} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            ck(f'{w} {h} no page errors',not errs,errs); ctx.close()
    # a standalone small caps heading must not sneak back: any .card>.label:first-child that is followed by content other than an h2/title is a heading
    ctx,p,errs=go(b,390,'#me')
    bad=p.evaluate("[...document.querySelectorAll('.card > .label:first-child')].filter(e=>{const n=e.nextElementSibling;return !(n&&(n.classList.contains('h2')||n.classList.contains('bsq')||n.tagName==='H1'))}).map(e=>e.textContent.trim())")
    ck('Me: no card starts with a small caps heading that is not an eyebrow',not bad,bad); ctx.close()
print(f't_headings.py: {checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
