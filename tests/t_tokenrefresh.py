"""Push address refresh and launch cleanup (Dec 2026, index.html). The installed Home Screen app re-saves this phone's
push address when it is stale, quietly (no Saved pill, no redraw). A browser tab never takes the address away from the
phone: it saves only when this device was never set up. The In progress banner and the Connections row are gone.
Clock pinned to Nov 13 2026, Firebase replaced by an in-memory stub. Never touches the real database."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
TP='recalData/recal-fcm-token:Nina'
STUB=r"""
(function(){
  const store=window.__FB={};window.__SETS=[];window.__SYNCSEEN=[];
  const snap=v=>({exists(){return v!=null;},val(){return v==null?null:v;}});
  window.firebase={initializeApp(){},database(){return{ref(path){return{
    once(){return Promise.resolve(snap(store[path]));},
    on(e,cb){setTimeout(()=>cb(snap(store[path])),0);},off(){},
    set(v){window.__SETS.push(path);store[path]=v;return Promise.resolve();}};}};},
    messaging(){return{getToken(){return Promise.resolve('new-token');},onMessage(){}};}};
  Object.defineProperty(Notification,'permission',{get:()=>'granted'});
  Object.defineProperty(navigator,'serviceWorker',{value:{ready:Promise.resolve({}),register(){return Promise.resolve({});},addEventListener(){}},configurable:true});
  window.addEventListener('DOMContentLoaded',()=>{const el=document.getElementById('sync');if(el)new MutationObserver(()=>{if(el.textContent)window.__SYNCSEEN.push(el.textContent);}).observe(el,{childList:true,characterData:true,subtree:true});});
})();
"""
def new(b,w,installed,flag,age_h=0,saved=None):
    ctx=b.new_context(viewport={'width':w,'height':800})
    page=ctx.new_page(); page.clock.install(time=datetime.datetime(2026,11,13,12,0,0))
    page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    page.add_init_script(STUB)
    mm="const _mm=window.matchMedia.bind(window);window.matchMedia=q=>/standalone/.test(q)?{matches:true,addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}}:_mm(q);" if installed else ""
    fl=f"localStorage.setItem('h3-notif-on:Nina','1');localStorage.setItem('h3-notif-at:Nina',String(Date.now()-{int(age_h*3600e3)}));" if flag else ""
    sv=f"window.__FB[{json.dumps(TP)}]={json.dumps(saved)};" if saved is not None else ""
    page.add_init_script(f"localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({{setup:true}}));{mm}{fl}{sv}")
    errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    return ctx,page,errs
def load(page,h='#today'):
    page.goto('file://'+os.path.abspath(APP)+h); page.wait_for_selector('nav'); page.wait_for_timeout(2600)
def tok(page): return page.evaluate(f"window.__FB[{json.dumps(TP)}]")
def sets(page): return page.evaluate(f"window.__SETS.filter(p=>p==={json.dumps(TP)}).length")
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx,page,errs=new(b,w,True,True,age_h=13,saved='old-token'); load(page)
        ck(f'{w} installed app, stale address: replaced',tok(page)=='new-token',tok(page))
        ck(f'{w} installed app, stale address: written exactly once',sets(page)==1,sets(page))
        ck(f'{w} installed app: no Saving or Saved pill',page.evaluate("window.__SYNCSEEN.length")==0,page.evaluate("window.__SYNCSEEN"))
        ck(f'{w} no page errors',not errs,errs); ctx.close()
        ctx,page,errs=new(b,w,True,True,age_h=13,saved='new-token'); load(page)
        ck(f'{w} installed app, same address: not written again',sets(page)==0,sets(page)); ctx.close()
        ctx,page,errs=new(b,w,True,True,age_h=1,saved='old-token'); load(page)
        ck(f'{w} installed app, refreshed an hour ago: left alone',tok(page)=='old-token' and sets(page)==0,tok(page)); ctx.close()
        ctx,page,errs=new(b,w,False,True,age_h=48,saved='old-token'); load(page)
        ck(f'{w} browser tab already set up: never replaces the phone address',tok(page)=='old-token' and sets(page)==0,tok(page)); ctx.close()
        ctx,page,errs=new(b,w,False,False,saved='old-token'); load(page)
        ck(f'{w} browser tab never set up: saves once',tok(page)=='new-token' and sets(page)==1,(tok(page),sets(page)))
        ck(f'{w} browser tab never set up: remembers it is set up',page.evaluate("localStorage.getItem('h3-notif-on:Nina')")=='1'); ctx.close()
        ctx,page,errs=new(b,w,True,True,age_h=1)
        load(page)
        txt=page.evaluate("document.body.innerText")
        ck(f'{w} no In progress banner on Today','In progress' not in txt and page.locator('.wipnote').count()==0)
        ck(f'{w} no sideways scroll on Today',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        load(page,'#me/settings')
        ck(f'{w} no Connections row on Settings',page.locator('a[href="#connections"]').count()==0 and 'Strava' not in page.evaluate("document.body.innerText"))
        ck(f'{w} Settings still lists Notifications',page.locator('text=Notifications').count()>=1)
        ck(f'{w} no sideways scroll on Settings',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ctx.close()
    b.close()
print(f't_tokenrefresh.py: {checks} checks, {fails} failed')
raise SystemExit(1 if fails else 0)
