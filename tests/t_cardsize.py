"""One card anatomy and equal rows on Today (Dec 15 2026, index.html): every card in Your habits is the same height as the tallest one, and so is
every card in the coven row, so a long name or an extra line never leaves cards of different sizes. A deck with only short
cards stays short."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
H={'m':{'id':'m','name':'Move 30 min','type':'yesno','days':[1,0,1,1,1,1,1],'created':1,'createdDay':'2026-12-01','preset':'move'},
   's':{'id':'s','name':'The Morning Show 8 min','type':'yesno','days':[1]*7,'created':2,'createdDay':'2026-12-01','preset':'show'},
   'w':{'id':'w','name':'Water','type':'number','target':48,'unit':'oz','step':8,'days':[1]*7,'created':3,'createdDay':'2026-12-01','preset':'water'},
   'u':{'id':'u','name':'100 sit-ups','type':'number','target':100,'unit':'reps','step':25,'days':[1]*7,'created':4,'createdDay':'2026-12-01'},
   'g':{'id':'g','name':'Read','type':'yesno','days':[1]*7,'created':5,'createdDay':'2026-12-01','preset':'read','groupId':'grp-read','shared':True}}
K={'kg':{'id':'kg','name':'Read','type':'yesno','days':[1]*7,'created':5,'createdDay':'2026-12-01','preset':'read','groupId':'grp-read','shared':True}}
SHORT={'a':{'id':'a','name':'Move','type':'yesno','days':[1]*7,'created':1,'createdDay':'2026-12-01','preset':'move'},
   'b':{'id':'b','name':'Read','type':'yesno','days':[1]*7,'created':2,'createdDay':'2026-12-01','preset':'read'},
   'c':{'id':'c','name':'Stretch','type':'yesno','days':[1]*7,'created':3,'createdDay':'2026-12-01'},
   'd':{'id':'d','name':'Sleep','type':'yesno','days':[1]*7,'created':4,'createdDay':'2026-12-01'}}
def init(hab,extra=''):
    return "localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');localStorage.setItem('h3c-habits-Nina',JSON.stringify(%s));localStorage.setItem('h3c-log-Nina',JSON.stringify({'2026-12-15':{'w':48,'u':25}}));localStorage.setItem('h3-claimed:Nina','1');localStorage.setItem('h3-hint-hold','1');%s"%(json.dumps(hab),extra)
def heights(p,sel): return p.evaluate("s=>[...document.querySelectorAll(s)].map(e=>e.offsetHeight)",sel)
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for scheme in ('light','dark'):
        for w in (360,390,430):
            t=f'{scheme} {w}'
            ctx=b.new_context(viewport={'width':w,'height':844},color_scheme=scheme,has_touch=True,is_mobile=True); p=ctx.new_page()
            p.clock.install(time=datetime.datetime(2026,12,15,18,0))
            p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            p.add_init_script(init(H,"localStorage.setItem('h3c-habits-Kellye',JSON.stringify(%s));"%json.dumps(K))); errs=[]; p.on('pageerror',lambda e: errs.append(str(e)))
            p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_timeout(700)
            hs=heights(p,'.deck:not(.covdeck) > .htile')
            ck(f'{t} Your habits cards are all the same height',len(hs)==4 and max(hs)-min(hs)<=2,hs)
            cs=heights(p,'.covdeck > .htile')
            ck(f'{t} coven cards are all the same height',len(cs)>=3 and max(cs)-min(cs)<=2,cs)
            dk=p.locator('.deck:not(.covdeck)').inner_text().lower()
            ck(f'{t} one card anatomy: short names, Curtain up, Rest day, goal moved off the name',all(x in dk for x in ['morning show','curtain up','rest day','move']) and 'move 30 min' not in dk and 'the morning show 8 min' not in dk,dk)
            ck(f'{t} the rest day card is quiet and last',p.evaluate("(()=>{const c=[...document.querySelectorAll('.deck:not(.covdeck)>.htile')];const l=c[c.length-1];return l.classList.contains('rest')&&getComputedStyle(l).borderStyle.includes('dashed')})()"))
            ck(f'{t} tapping the Morning Show card starts the show',(p.locator('.deck [data-act=showopen]').click() or True) and p.locator('#show:not([hidden])').count()==1)
            ck(f'{t} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            ck(f'{t} no errors',not errs,errs); ctx.close()
            ctx=b.new_context(viewport={'width':w,'height':844},color_scheme=scheme); p=ctx.new_page()
            p.clock.install(time=datetime.datetime(2026,12,15,18,0))
            p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            p.add_init_script(init(SHORT)); p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_timeout(700)
            hs=heights(p,'.deck:not(.covdeck) > .htile')
            ck(f'{t} a deck of short cards stays short (under 90px)',hs and max(hs)<90 and max(hs)-min(hs)<=2,hs); ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed'); print('ALL PASSED' if not fails else f'{fails} FAILED')
raise SystemExit(1 if fails else 0)
