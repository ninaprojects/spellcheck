"""Weekly spell tick (Dec 12 2026, index.html). The spell is one tick for the whole week: once done on any day of the
week it stays done on Today until the week ends, the coven wheel keeps counting it, untick clears it for the week, and
a new week starts unticked. Each tick is still logged on the day it happened. Clock pinned, Firebase blocked."""
import os, datetime, json
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED=("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Leo'}}));"
      "localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:{id:'a',name:'Move 30 min',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'move'}}));")
def mk(b,when,log):
    ctx=b.new_context(viewport={'width':390,'height':1400}); p=ctx.new_page(); errs=[]
    p.on('pageerror',lambda e: errs.append(str(e)))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.clock.install(time=when); p.add_init_script(SEED+"localStorage.setItem('h3c-log-Nina',JSON.stringify("+json.dumps(log)+"));")
    p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_selector('.covsec',timeout=15000); p.wait_for_timeout(400)
    return ctx,p,errs
SPELL="document.querySelector('.covsec [data-id^=\"_spell_\"]')"
def log(p): return p.evaluate("JSON.parse(JSON.stringify(D.log.Nina||{}))")
with sync_playwright() as pw:
    b=pw.chromium.launch()
    # find a week that has a spell (a New or Full Moon), starting from Nov 10 2026
    day=datetime.datetime(2026,11,10,13,0,0); info=None
    for i in range(0,60,7):
        ctx,p,errs=mk(b,day+datetime.timedelta(days=i),{})
        info=p.evaluate("(()=>{const t=todayK();return {t,wk:weekStart(t),ev:!!weekEvent(t),has:!!"+SPELL+"}})()")
        ctx.close()
        if info['ev'] and info['has']: break
    ck('found a week with a spell',info and info['has'],info)
    wk=info['wk']; sid='_spell_'+wk
    y,m,d=map(int,wk.split('-')); first=datetime.datetime(y,m,d,13,0,0)
    # ticked on the first day of the week, checked again three days later
    later=first+datetime.timedelta(days=3)
    ctx,p,errs=mk(b,later,{wk:{sid:1}})
    ck('spell done earlier this week shows ticked today',p.evaluate(SPELL+".classList.contains('on')"))
    ck('aria says done',p.evaluate(SPELL+".getAttribute('aria-pressed')")=='true')
    ck('coven wheel counts it',p.locator('.cring b').text_content().strip().startswith('1/'))
    p.evaluate(SPELL+".click()"); p.wait_for_timeout(300)
    ck('untick clears it',not p.evaluate(SPELL+".classList.contains('on')"))
    ck('untick clears the earlier day in the log',sid not in (log(p).get(wk) or {}),log(p))
    p.evaluate(SPELL+".click()"); p.wait_for_timeout(300)
    t=p.evaluate("todayK()")
    ck('tick again logs today',(log(p).get(t) or {}).get(sid)==1,log(p))
    ck('ticked again',p.evaluate(SPELL+".classList.contains('on')"))
    ck('no page errors',not errs,errs)
    ctx.close()
    # ticked on two days by the old behaviour: untick clears both
    ctx,p,errs=mk(b,later,{wk:{sid:1},(first+datetime.timedelta(days=1)).strftime('%Y-%m-%d'):{sid:1}})
    p.evaluate(SPELL+".click()"); p.wait_for_timeout(300)
    L=log(p); ck('untick clears every day this week',all(sid not in v for v in L.values()),L)
    ctx.close()
    # a tick from last week never carries into the next week
    ctx,p,errs=mk(b,first+datetime.timedelta(days=7),{wk:{sid:1}})
    has=p.evaluate("!!"+SPELL)
    if has: ck('new week starts unticked',not p.evaluate(SPELL+".classList.contains('on')"))
    ck('no page errors next week',not errs,errs)
    ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed')
if fails: raise SystemExit(1)
