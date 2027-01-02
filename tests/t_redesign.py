"""The new look (Dec 12 2026, index.html): habit cards, stars, bigger groups, the Dec 12 to 26 brew lines.
Bigger groups: up to five faces in a circle row, then four and "+N"; the vibe row swipes sideways past four;
counts say "of N" for the real group size; Spill it stays on the brew card."""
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
H={'a':{'id':'a','name':'Move','type':'yesno','days':[1]*7,'created':1,'createdDay':'2026-12-01','preset':'move'},
   'b':{'id':'b','name':'Read','type':'yesno','days':[1]*7,'created':2,'createdDay':'2026-12-01','preset':'read'}}
INIT="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');localStorage.setItem('h3c-habits-Nina',JSON.stringify(%s));" % json.dumps(H)
EIGHT=['Nina','Kellye','Lauren','Carolina','Maya','Jess','Tori','Dani']
def mk(b,w,scheme,hash,day=(2026,12,12,9,30),motion='no-preference'):
    ctx=b.new_context(viewport={'width':w,'height':800},color_scheme=scheme,reduced_motion=motion); p=ctx.new_page()
    p.clock.install(time=datetime.datetime(*day))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    p.add_init_script(INIT); errs=[]; p.on('pageerror',lambda e: errs.append(str(e)))
    p.goto('file://'+os.path.abspath(APP)+'#'+hash); p.wait_for_timeout(600)
    return ctx,p,errs
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for scheme in ('light','dark'):
        for w in (360,390,430):
            t=f'{scheme} {w}'
            ctx,p,errs=mk(b,w,scheme,'today')
            ck(f'{t} habits are cards in a three-column deck',p.locator('.deck:not(.covdeck) .htile').count()==2 and p.evaluate("getComputedStyle(document.querySelector('.deck:not(.covdeck)')).gridTemplateColumns.split(' ').length")==3)
            hh=p.evaluate("[...document.querySelectorAll('.deck:not(.covdeck) .htile')].map(e=>Math.round(e.getBoundingClientRect().height))")
            ck(f'{t} habit cards are short (under 90px) and still a 44px target',all(44<=x<=90 for x in hh),hh)
            ck(f'{t} coven items are cards, two across, with the who-is-done line inside',p.locator('.covdeck .htile').count()==2 and p.evaluate("getComputedStyle(document.querySelector('.covdeck')).gridTemplateColumns.split(' ').length")==2 and p.evaluate("/done|first/i.test(document.querySelector('.covdeck .htile .small').textContent)"))
            p.evaluate("document.querySelector('.covdeck').scrollIntoView({block:'center'})"); p.wait_for_timeout(200); bb=p.locator('.covdeck .htile .small').first.bounding_box(); p.mouse.click(bb['x']+bb['width']/2,bb['y']+bb['height']/2); p.wait_for_timeout(300)
            ck(f'{t} tapping the line on a coven card ticks it, and it fills lavender',p.evaluate("(()=>{const e=document.querySelector('.covdeck .htile.full');return !!e&&getComputedStyle(e).backgroundColor==='rgb(107, 78, 138)'})()"))
            ck(f'{t} coven wheel is still there and counts it',p.locator('.covsec .cring').text_content().strip()=='1/2')
            p.locator('.htile').first.click(position={'x':20,'y':20}); p.wait_for_timeout(300)
            ck(f'{t} ticked card fills teal',p.locator('.deck:not(.covdeck) .htile.full').count()==1)
            ck(f'{t} the name is not a link on a card that ticks',p.locator('.deck .htile:has(.check) [data-go]').count()==0)
            ck(f'{t} stars show when the tab opens',p.locator('.pghd .tk, .top .tk, .tc .tk').count()>0)
            ck(f'{t} friends sit on the wordmark row',p.locator('.top .strip .av').count()==4)
            # eight people
            p.evaluate(f"setPeople({json.dumps(EIGHT)});render()"); p.wait_for_timeout(300)
            ck(f'{t} 8 people: top row shows four faces and +4',p.evaluate("[...document.querySelectorAll('.top .strip .av')].map(a=>a.textContent.trim()).slice(-1)[0]")=='+4' and p.locator('.top .strip .av').count()==5)
            ck(f'{t} 8 people: top row stays inside the screen',p.evaluate("document.querySelector('.top .strip').getBoundingClientRect().right<=innerWidth-16"))
            sp=p.evaluate("(()=>{const c=document.querySelector('.brewcard'),s=c&&c.querySelector('[data-act=brewopen].pill');return c&&s?[c.getBoundingClientRect().right,s.getBoundingClientRect().right]:null})()")
            ck(f'{t} 8 people: Spill it stays on the brew card',sp and sp[1]<=sp[0]-8,sp)
            ck(f'{t} 8 people: brew row shows +4',p.locator('.con .n.more').count()==1)
            ck(f'{t} 8 people: no "of 4" anywhere',not __import__('re').search(r'\bof 4\b|All four',p.evaluate("document.getElementById('app').innerText+[...document.querySelectorAll('[aria-label]')].map(e=>e.getAttribute('aria-label')).join(' ')")))
            ck(f'{t} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            ck(f'{t} no errors',not errs,errs); ctx.close()
            ctx,p,errs=mk(b,w,scheme,'coven')
            p.evaluate(f"setPeople({json.dumps(EIGHT)});render()"); p.wait_for_timeout(300)
            p.evaluate("PEOPLE.forEach(x=>{(D.vote[x]||(D.vote[x]={}))[votingWeek(todayK())]='walk'});render()"); p.wait_for_timeout(200)
            eight=lambda: p.evaluate("(()=>{const v=document.querySelector('.vo.on'),f=v.querySelector('.vf').getBoundingClientRect(),n=v.nextElementSibling&&v.nextElementSibling.classList.contains('vo')?v.nextElementSibling.getBoundingClientRect().left+6:v.parentElement.getBoundingClientRect().right;return [[...v.querySelectorAll('.av')].map(e=>e.textContent).slice(0,-1).pop(),v.querySelectorAll('.av').length,f.right<=n]})()")
            ck(f'{t} 8 people on one pick, voted: +7 and yours',eight()==['+7',2,True],eight())
            p.locator('.wkline').click(); p.wait_for_timeout(200)
            ck(f'{t} 8 people on one pick, open: a face, +6 and yours, inside its column',eight()==['+6',3,True],eight())
            p.screenshot(path=f'/tmp/eight_{w}_{scheme}.png')
            vr=p.evaluate("(()=>{const v=document.querySelector('.viberow');return {many:v.classList.contains('many'),lines:new Set([...v.children].map(e=>Math.round(e.getBoundingClientRect().bottom))).size,scrolls:v.scrollWidth>v.clientWidth,peek:[...v.children].some(e=>{const r=e.getBoundingClientRect();return r.left<innerWidth&&r.right>innerWidth})}})()")
            ck(f'{t} 8 people: vibe row is one line that swipes, and the next face peeks in',vr['many'] and vr['lines']==1 and vr['scrolls'] and vr['peek'],vr)
            ck(f'{t} no sideways scroll on Coven',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            ck(f'{t} coven no errors',not errs,errs); ctx.close()
    # four people: the row is still the four-across grid
    ctx,p,errs=mk(b,390,'light','coven')
    ck('4 people: vibe row is not the swipe row',p.locator('.viberow.many').count()==0)
    ctx.close()
    # Reduce Motion: header stars are not shown, the sky card's stay still
    ctx,p,errs=mk(b,390,'dark','today',motion='reduce')
    ck('Reduce Motion: no twinkling header stars',p.evaluate("[...document.querySelectorAll('.tk:not(.stay)')].every(e=>getComputedStyle(e).display==='none')"))
    ck('Reduce Motion: sky stars do not animate',p.evaluate("[...document.querySelectorAll('.tk.stay')].every(e=>getComputedStyle(e).animationName==='none')")); ctx.close()
    # dark: the + on Add birth details is visible (dark ink on the pink dot)
    ctx,p,errs=mk(b,390,'dark','today')
    ck('dark: birth details + is dark ink',p.evaluate("(()=>{const e=document.querySelector('.tc .b3plus');return !e||getComputedStyle(e).color==='rgb(26, 22, 48)'})()")); ctx.close()
    # brew lines approved Dec 12 (copy library, Brew questions: season lines)
    NEW={'2026-12-12':"It's Sagittarius season, so winging it counts as a plan.",
         '2026-12-16':'Pour the mimosa, lose the filter.',
         '2026-12-22':'Capricorn season is here and everyone suddenly has a five-year plan.',
         '2026-12-24':'Santa has a list and so do the Capricorns.',
         '2026-12-26':'Leftovers count as meal prep.'}
    for d,start in NEW.items():
        y,m,dd=map(int,d.split('-'))
        ctx,p,errs=mk(b,390,'light','today',day=(y,m,dd,9,30))
        q=p.evaluate("(()=>{const e=document.querySelector('.brewcard');return e?e.innerText:''})()")
        ck(f'brew {d} runs the new line',start in q,q[:160]); ctx.close()
    b.close()
print(f't_redesign.py: {checks} checks, {fails} failed')
