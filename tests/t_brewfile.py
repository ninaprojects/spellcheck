"""Brew questions in brew.json (Dec 17 2026, index.html and brew.json). The app keeps the last good copy on the phone (h3-brew),
then reads brew.json. Checks: the file is well formed; the app served over http loads it, saves its copy and shows the card;
offline it uses the copy; with no copy and no file the card hides and the push Worker's schedule is never written with an empty
brew; a broken file never replaces a good copy; a newer file replaces the copy and fills a day the old copy left blank.
The repo is served on 127.0.0.1, Firebase is an in-memory stub, every other outside address is blocked. Clock pinned to Dec 17 2026."""
import os, re, json, datetime, threading, functools, http.server, socketserver
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.abspath(os.path.join(HERE,'..'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])

# 1. The file itself
TEXT=open(os.path.join(ROOT,'brew.json'),encoding='utf-8').read()
try: B=json.loads(TEXT); ok=True
except Exception as e: B={}; ok=False
ck('brew.json is valid JSON',ok)
ck('it has the phase, season, sky and skyRx parts',isinstance(B.get('phase'),dict) and isinstance(B.get('season'),dict) and isinstance(B.get('sky'),dict) and isinstance(B.get('skyRx'),str))
PH=['New Moon','Waxing crescent','First quarter','Waxing gibbous','Full Moon','Waning gibbous','Last quarter','Waning crescent']
ck('every moon phase has a pool',all(isinstance(B.get('phase',{}).get(p),list) for p in PH),list(B.get('phase',{})))
entries=[e for pool in list(B.get('phase',{}).values())+list(B.get('season',{}).values()) for e in pool]
good=lambda e: isinstance(e,str) and e.strip() or (isinstance(e,list) and len(e)==2 and isinstance(e[0],str) and e[0].strip() and isinstance(e[1],str) and re.fullmatch(r'\d{4}-\d\d-\d\d',e[1]))
ck('every entry is a question or a [question, date] pair',all(good(e) for e in entries),[e for e in entries if not good(e)][:3])
texts=[e if isinstance(e,str) else e[0] for e in entries]
ck('no question appears twice',len(texts)==len(set(texts)),[t for t in texts if texts.count(t)>1][:3])
allq=texts+list(B.get('sky',{}).values())+[B.get('skyRx','')]
ck('no em dashes or exclamation points',not [q for q in allq if '\u2014' in q or '!' in q])
ck('sky questions are keyed by date',all(re.fullmatch(r'\d{4}-\d\d-\d\d',k) for k in B.get('sky',{})))
html=open(os.path.join(ROOT,'index.html'),encoding='utf-8').read()
ck('no question is left inside index.html',not [q for q in texts[:5]+texts[-5:] if q in html])
ck('the season keys are the ones brewSeason uses',set(B.get('season',{}))<=set(re.findall(r"\?'(\w+)'",html[html.index('function brewSeason'):html.index('function brewSeason')+300])))

# 2. The app, served over http
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
srv=socketserver.TCPServer(('127.0.0.1',0),functools.partial(Q,directory=ROOT)); PORT=srv.server_address[1]
threading.Thread(target=srv.serve_forever,daemon=True).start()
URL=f'http://127.0.0.1:{PORT}/index.html'
STUB=r"""
(function(){
  const store=window.__FB={};window.__SETS=[];
  const snap=v=>({exists(){return v!=null;},val(){return v==null?null:v;}});
  window.firebase={initializeApp(){},database(){return{ref(path){return{
    once(){return Promise.resolve(snap(store[path]));},
    on(e,cb){setTimeout(()=>cb(snap(store[path])),0);},off(){},
    set(v){window.__SETS.push(path);store[path]=v;return Promise.resolve();}};}};},
    messaging(){return{getToken(){return Promise.resolve(null);},onMessage(){}};}};
})();
"""
INIT="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));"
def new(b,brew='file',copy=None,w=390):
    """brew: 'file' serves brew.json, 'off' fails it, 'bad' serves broken JSON, or a string served as the file."""
    ctx=b.new_context(viewport={'width':w,'height':844}); page=ctx.new_page(); page.clock.install(time=datetime.datetime(2026,12,17,9,0,0))
    def route(r):
        u=r.request.url
        if 'firebase-app-compat' in u: return r.fulfill(status=200,content_type='application/javascript',body=STUB)
        if u.startswith(f'http://127.0.0.1:{PORT}/brew.json'):
            if brew=='file': return r.continue_()
            if brew=='off': return r.abort()
            if brew=='bad': return r.fulfill(status=200,content_type='application/json',body='{"phase": oops')
            return r.fulfill(status=200,content_type='application/json',body=brew)
        if u.startswith(f'http://127.0.0.1:{PORT}/') and not u.endswith('sw.js'): return r.continue_()
        return r.abort()
    page.route('**/*',route); page.add_init_script(INIT)
    if copy is not None: page.add_init_script("localStorage.setItem('h3-brew',%s)"%json.dumps(copy))
    errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    return ctx,page,errs
def open_(page): page.goto(URL+'#today'); page.wait_for_selector('nav'); page.wait_for_timeout(900)
card=lambda p: p.locator('.brewcard').count()==1
sched=lambda p: p.evaluate("window.__FB['recalData/h3-sched-Nina']")
TODAY='2026-12-17'
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx,p,errs=new(b,w=w); open_(p)
        ck(f'{w} first open, no copy yet: the card shows once brew.json arrives',card(p))
        ck(f'{w} the copy saved on the phone is the file, exactly',p.evaluate("localStorage.getItem('h3-brew')")==TEXT)
        s=sched(p); s=json.loads(s) if isinstance(s,str) else {}
        ck(f'{w} the push Worker gets a full brew schedule',len(s.get('brew',{}))>=5 and s.get('brew',{}).get(TODAY)==p.evaluate(f"brewQ('{TODAY}')"),s.get('brew'))
        ck(f'{w} no page errors',not errs,errs); ctx.close()

    ctx,p,errs=new(b,brew='off',copy=TEXT); open_(p)
    ck('offline with a copy: the card shows',card(p))
    ck('offline with a copy: the schedule is written from the copy',isinstance(sched(p),str) and json.loads(sched(p)).get('brew',{}).get(TODAY))
    ck('offline with a copy: no page errors',not errs,errs); ctx.close()

    ctx,p,errs=new(b,brew='off'); open_(p)
    ck('no copy and no file: the card hides',not card(p))
    ck('no copy and no file: the schedule is never written, so no empty brew',sched(p) is None,sched(p))
    p.evaluate("_schedAt=0;_schedLast='';writeSched()"); p.wait_for_timeout(200)
    ck('no copy and no file: writeSched still writes nothing when called',sched(p) is None)
    ck('no copy and no file: brewQ answers null',p.evaluate(f"brewQ('{TODAY}')") is None)
    ck('no copy and no file: no page errors',not errs,errs); ctx.close()

    ctx,p,errs=new(b,brew='bad',copy=TEXT); open_(p)
    ck('a broken file never replaces a good copy',card(p) and p.evaluate("localStorage.getItem('h3-brew')")==TEXT)
    ck('a broken file: no page errors',not errs,errs); ctx.close()

    ctx,p,errs=new(b,brew='bad'); open_(p)
    ck('a broken file and no copy: the card hides, no page errors',not card(p) and not errs and sched(p) is None,errs); ctx.close()

    ctx,p,errs=new(b,brew='{"phase":"nope","season":{}}',copy=TEXT); open_(p)
    ck('a file with the wrong shape is ignored',card(p) and p.evaluate("localStorage.getItem('h3-brew')")==TEXT); ctx.close()

    # A newer file fills a day the old copy left blank, and replaces the copy.
    old=json.loads(TEXT)
    for k in old['phase']: old['phase'][k]=old['phase'][k][:1]
    for k in old['season']: old['season'][k]=old['season'][k][:1]
    OLD=json.dumps(old)
    ctx,p,errs=new(b,brew='off',copy=OLD); open_(p)
    blank=p.evaluate(f"brewQ('{TODAY}')"); ctx.close()
    ctx,p,errs=new(b,copy=OLD); open_(p)
    ck('setup: the old copy has no question today',blank is None,blank)
    ck('a newer file replaces the copy and fills today',p.evaluate(f"brewQ('{TODAY}')") and p.evaluate("localStorage.getItem('h3-brew')")==TEXT and card(p))
    s=sched(p); s=json.loads(s) if isinstance(s,str) else {}
    ck('the schedule is rewritten from the newer file',s.get('brew',{}).get(TODAY)==p.evaluate(f"brewQ('{TODAY}')"),s.get('brew'))
    ck('newer file: no page errors',not errs,errs); ctx.close()
    b.close()
srv.shutdown()
print(f't_brewfile.py: {checks} checks, {fails} failed')
