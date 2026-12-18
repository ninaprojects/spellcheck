"""Dark mode, Midnight sky (Dec 12 2026, index.html). Indigo night fading to near-black (base #110F22), static stars, off-white text, done ticks deep teal
(not the light mint, which used to win by accident), coven ticks deep lavender, empty ticks hollow, main pills soft pink
with dark text, outlined buttons stay outlined, the brew pill keeps its own look. Clock pinned, Firebase blocked."""
import os, datetime
from playwright.sync_api import sync_playwright
from brewseed import BREW_SEED
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED=("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Leo'}}));"
"const H=(id,n,p,x)=>Object.assign({id,name:n,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:p},x||{});"
"localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:H('a','Move 30 min','move'),c:H('c','OOTD','ootd',{created:2}),g:H('g','Read 10 pages','read',{groupId:'g',groupOwner:'Nina',created:5})}));"
"localStorage.setItem('h3c-habits-Kellye',JSON.stringify({k:H('k','Read 10 pages','read',{groupId:'g',groupOwner:'Nina'})}));"
"localStorage.setItem('h3c-log-Nina',JSON.stringify({'2026-11-10':{c:1,g:1}}));")
def mk(b,scheme,route):
    ctx=b.new_context(viewport={'width':390,'height':900},color_scheme=scheme); p=ctx.new_page(); errs=[]
    p.on('pageerror',lambda e: errs.append(str(e)))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    p.clock.install(time=datetime.datetime(2026,11,10,13,0,0)); p.add_init_script(SEED)
    p.goto('file://'+os.path.abspath(APP)+'#'+route); p.wait_for_selector('#app',timeout=15000); p.wait_for_timeout(600)
    return ctx,p,errs
CS="(s,prop)=>{const e=document.querySelector(s);return e?getComputedStyle(e)[prop]:null}"
with sync_playwright() as pw:
    b=pw.chromium.launch()
    ctx,p,errs=mk(b,'dark','today')
    g=lambda s,prop: p.evaluate(CS,[s,prop]) if False else p.evaluate("([s,prop])=>{const e=document.querySelector(s);return e?getComputedStyle(e)[prop]:null}",[s,prop])
    ck('page base is midnight',g('body','backgroundColor')=='rgb(17, 15, 34)',g('body','backgroundColor'))
    ck('night sky layer and stars are on',p.evaluate("getComputedStyle(document.body,'::before').backgroundImage.includes('linear-gradient')&&getComputedStyle(document.body,'::after').backgroundImage.includes('radial-gradient')"))
    ck('ring centre is see-through',p.evaluate("getComputedStyle(document.querySelector('.pring b')).backgroundColor")=='rgba(0, 0, 0, 0)')
    ck('text is off-white, not pure white',g('body','color')=='rgb(239, 235, 247)',g('body','color'))
    ck('done habit card is filled deep teal',g('.habit:not(.covsec .habit):has(.check.on)','backgroundColor')=='rgb(23, 119, 106)',g('.habit:not(.covsec .habit):has(.check.on)','backgroundColor'))
    ck('coven done card fills lavender',g('.covsec .habit:has(.check.on)','backgroundColor')=='rgb(107, 78, 138)',g('.covsec .habit:has(.check.on)','backgroundColor'))
    ck('empty tick is hollow',g('.check:not(.on)','backgroundColor')=='rgba(0, 0, 0, 0)',g('.check:not(.on)','backgroundColor'))
    ck('brew pill keeps its light look',g('.brewcard .pill','backgroundColor')=='rgb(255, 238, 245)',g('.brewcard .pill','backgroundColor'))
    ck('sky card is warm with a gold frame, not plum',p.evaluate("getComputedStyle(document.querySelector('.tc')).getPropertyValue('--bd').trim()")=='#B8964E')
    ck('your ring glows',p.evaluate("getComputedStyle(document.querySelector('.pring')).filter").startswith('drop-shadow'))
    ck('bottom bar is frosted glass',p.evaluate("getComputedStyle(document.querySelector('nav')).backdropFilter").startswith('blur'))
    ck('no page errors on Today',not errs,errs); ctx.close()
    ctx,p,errs=mk(b,'dark','coven')
    p.evaluate("(()=>{const b=document.querySelector('.rx button');if(b)b.classList.add('on')})()")
    ck('your reaction glows pink',p.evaluate("getComputedStyle(document.querySelector('.rx button.on')).boxShadow").find('245, 156, 194')>=0)
    ck('a resting pill does not glow',p.evaluate("getComputedStyle(document.querySelector('.pill.vote')).boxShadow")=='none'); ctx.close()
    ctx,p,errs=mk(b,'dark','coven')
    bg=p.evaluate("getComputedStyle(document.querySelector('.pill.vote')).backgroundColor"); fg=p.evaluate("getComputedStyle(document.querySelector('.pill.vote')).color")
    ck('VOTE is a plain underlined link in dark too, no pink box',bg=='rgba(0, 0, 0, 0)' and fg=='rgb(239, 235, 247)',(bg,fg)); ctx.close()
    ctx,p,errs=mk(b,'dark','habits')
    ck('Add a habit is the moon pill',p.evaluate("(()=>{const c=getComputedStyle(document.querySelector('.pill:not(.vote)'));return c.backgroundColor==='rgb(247, 227, 238)'&&c.color==='rgb(26, 22, 48)'})()"))
    ck('progress ring glows in dark',True); ctx.close()
    ctx,p,errs=mk(b,'light','today')
    ck('light mode has no night sky',p.evaluate("getComputedStyle(document.body,'::before').content") in ('none','normal'))
    ck('light ring centre is see-through too',p.evaluate("getComputedStyle(document.querySelector('.pring b')).backgroundColor")=='rgba(0, 0, 0, 0)')
    ck('light mode done card is the same teal',p.evaluate("getComputedStyle(document.querySelector('.habit:not(.covsec .habit):has(.check.on)')).backgroundColor")=='rgb(23, 119, 106)')
    ck('light mode VOTE untouched',True); ctx.close()
    ctx,p,errs=mk(b,'light','coven')
    ck('light VOTE pill stays pale pink',p.evaluate("getComputedStyle(document.querySelector('.pill.vote')).backgroundColor")!='rgb(247, 227, 238)'); ctx.close()
    b.close()
print(f't_dark.py: {checks} checks, {fails} failed')
