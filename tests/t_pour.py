"""One pour (Dec 15 2026, index.html): a number habit on Today is one card the same height as the others. A tap adds one step,
a wave fills toward the goal, "Oops, undo" shows for 5 seconds after a pour and takes the step back, it stops at the goal, a
full card fills teal, and press and hold still opens the habit. Water uses the approved rotating lines; other number habits
keep "v of target unit"."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
SHOTS=os.environ.get('POUR_SHOTS')
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
H={'a':{'id':'a','name':'Move','type':'yesno','days':[1]*7,'created':1,'createdDay':'2026-12-01','preset':'move'},
   'b':{'id':'b','name':'Read','type':'yesno','days':[1]*7,'created':2,'createdDay':'2026-12-01','preset':'read'},
   'w':{'id':'w','name':'Water','type':'number','target':48,'unit':'oz','step':8,'days':[1]*7,'created':3,'createdDay':'2026-12-01','preset':'water'},
   's':{'id':'s','name':'Sleep','type':'number','target':8,'unit':'hours','step':1,'days':[1]*7,'created':4,'createdDay':'2026-12-01'}}
INIT="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');localStorage.setItem('h3c-habits-Nina',JSON.stringify(%s));localStorage.setItem('h3-claimed:Nina','1');localStorage.setItem('h3-hint-hold','1');" % json.dumps(H)
EMPTY=['Pour one out (for you)','Hydration station']; DONE=['48 oz','Fully hydrated','Certified hydrated']
def card(p,name): return p.locator('.deck:not(.covdeck) .htile',has_text=name).first
def tap(p,name):
    c=card(p,name); c.scroll_into_view_if_needed(); bb=c.bounding_box(); p.mouse.click(bb['x']+bb['width']/2,bb['y']+14); p.wait_for_timeout(250)
def info(p,name): return p.evaluate("""n=>{const c=[...document.querySelectorAll('.deck:not(.covdeck) .htile')].find(e=>e.innerText.includes(n));const l=c.querySelector('.plvl');
  return {h:Math.round(c.getBoundingClientRect().height),txt:c.querySelector('.pamt').innerText.trim(),lvl:l?l.style.height:'',full:c.classList.contains('full'),undo:!!c.querySelector('.pundo')}}""",name)
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for scheme in ('light','dark'):
        for w in (360,390,430):
            t=f'{scheme} {w}'
            ctx=b.new_context(viewport={'width':w,'height':844},color_scheme=scheme,has_touch=True,is_mobile=True,device_scale_factor=2); p=ctx.new_page()
            p.clock.install(time=datetime.datetime(2026,12,15,9,30))
            p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            p.add_init_script(INIT); errs=[]; p.on('pageerror',lambda e: errs.append(str(e)))
            p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_timeout(700)
            hs=p.evaluate("[...document.querySelectorAll('.deck:not(.covdeck) .htile')].map(e=>Math.round(e.getBoundingClientRect().height))")
            ck(f'{t} number cards no longer stretch the row (all cards under 100px, was 128)',hs and max(hs)<100,hs)
            ck(f'{t} no minus or plus buttons on Today number cards',p.locator('.deck:not(.covdeck) .step').count()==0)
            i=info(p,'Water'); ck(f'{t} empty water card shows an approved line',i['txt'] in EMPTY and not i['lvl'],i)
            ck(f'{t} other number habits keep the plain amount',info(p,'Sleep')['txt']=='0 of 8 hours')
            if SHOTS and w==390: card(p,'Water').scroll_into_view_if_needed(); p.screenshot(path=f'{SHOTS}/pour-0-{scheme}.png')
            tap(p,'Water'); tap(p,'Water')
            i=info(p,'Water'); ck(f'{t} two taps fill a third',i['lvl']=='33%' and p.evaluate("val('Nina','w',todayK())")==16,i)
            ck(f'{t} Oops, undo takes the amount line\'s place after a pour',i['undo'] and i['txt'].lower()=='oops, undo',i)
            if SHOTS and w==390: p.screenshot(path=f'{SHOTS}/pour-16u-{scheme}.png')
            ck(f'{t} the card does not grow when Undo shows',info(p,'Water')['h']<100,info(p,'Water'))
            p.locator('.pundo').click(); p.wait_for_timeout(250)
            i=info(p,'Water'); ck(f'{t} Oops, undo takes one step back',p.evaluate("val('Nina','w',todayK())")==8 and not i['undo'],i)
            tap(p,'Water'); p.clock.run_for(5300); p.wait_for_timeout(200)
            i=info(p,'Water'); ck(f'{t} after 5 seconds Undo goes and the amount shows',not i['undo'] and i['txt']=='16/48 oz',i)
            if SHOTS and w==390: p.screenshot(path=f'{SHOTS}/pour-16-{scheme}.png')
            for _ in range(4): tap(p,'Water')
            i=info(p,'Water'); ck(f'{t} the pour that fills it can still be undone',i['full'] and i['undo'],i)
            p.clock.run_for(5300); p.wait_for_timeout(200); i=info(p,'Water')
            ck(f'{t} full card fills teal with an approved line',i['full'] and i['txt'] in DONE and not i['lvl'],i)
            if SHOTS and w==390: p.screenshot(path=f'{SHOTS}/pour-48-{scheme}.png')
            tap(p,'Water'); i=info(p,'Water')
            ck(f'{t} a tap on a full card adds nothing and offers no undo',p.evaluate("val('Nina','w',todayK())")==48 and not i['undo'],i)
            ck(f'{t} Your habits ring counts the full water card',p.evaluate("todayProgress().d")>=1)
            tap(p,'Sleep'); p.clock.run_for(5300); p.wait_for_timeout(200); ck(f'{t} tapping Sleep adds an hour',info(p,'Sleep')['txt']=='1/8 hours',info(p,'Sleep'))
            # press and hold opens the habit, without pouring
            c=card(p,'Sleep'); bb=c.bounding_box(); x,y=bb['x']+bb['width']/2,bb['y']+14
            before=p.evaluate("val('Nina','s',todayK())")
            p.mouse.move(x,y); p.mouse.down(); p.clock.run_for(600); p.wait_for_timeout(150); p.mouse.up(); p.wait_for_timeout(300)
            ck(f'{t} press and hold opens the number habit',p.evaluate("location.hash")=='#habit/s',p.evaluate("location.hash"))
            ck(f'{t} the hold did not pour',p.evaluate("val('Nina','s',todayK())")==before)
            ck(f'{t} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            ck(f'{t} no errors',not errs,errs); ctx.close()
    # Reduce Motion: the wave does not animate
    ctx=b.new_context(viewport={'width':390,'height':844},reduced_motion='reduce'); p=ctx.new_page()
    p.clock.install(time=datetime.datetime(2026,12,15,9,30)); p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(INIT); p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_timeout(600); tap(p,'Water')
    ck('Reduce Motion: the wave does not animate',p.evaluate("getComputedStyle(document.querySelector('.plvl')).transitionDuration")=='0s'); ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed'); print('ALL PASSED' if not fails else f'{fails} FAILED')
raise SystemExit(1 if fails else 0)
