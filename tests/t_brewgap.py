"""Brew question pools (Dec 12 2026, index.html). The picker never repeats a question, so pools ran dry on Dec 12.
Questions added later carry a start date (['question','YYYY-MM-DD']) and only fill days from that date on, never
empty days already past. Checks: every day Dec 12 2026 to Jan 1 2027 has a question, no question repeats, past
empty days stay empty, and the card shows on Today. Clock pinned to Dec 12 2026, Firebase blocked."""
import datetime, os, time
os.environ['TZ']='America/Los_Angeles'; time.tzset() # the Moon turns on a different date in other zones, and with it the question
from playwright.sync_api import sync_playwright
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
from brewseed import BREW_SEED
APP=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','index.html')
with sync_playwright() as pw:
    b=pw.chromium.launch();p=b.new_page(viewport={'width':390,'height':900});errs=[]
    p.on('pageerror',lambda e:errs.append(str(e)))
    p.route('**/*',lambda q: q.abort() if q.request.url.startswith('http') else q.continue_())
    p.clock.install(time=datetime.datetime(2026,12,12,9,0,0))
    p.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    p.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}))")
    p.goto('file://'+os.path.abspath(APP)+'#today');p.wait_for_selector('#app');p.wait_for_timeout(800)
    days=p.evaluate("(()=>{const o=[];let k='2026-12-12';while(k<='2027-01-01'){o.push([k,brewQ(k)]);k=addDays(k,1)}return o})()")
    empty=[k for k,q in days if not q]
    ck('every day Dec 12 to Jan 1 has a brew question',not empty,empty)
    allq=p.evaluate("(()=>{const o=[];let k='2026-11-05';while(k<='2027-01-01'){const q=brewQ(k);if(q)o.push(q);k=addDays(k,1)}return o})()")
    ck('no question repeats',len(allq)==len(set(allq)))
    ck('every question is plain text, never the dated pair',all(isinstance(q,str) for q in allq))
    ck('an empty day already past stays empty (new questions never backfill)',p.evaluate("brewQ('2026-11-14')") is None)
    ck('questions that were live before keep their days',p.evaluate("brewQ('2026-12-10')") is not None)
    ck('a dated question never shows before its start date',p.evaluate("(()=>{let k='2026-11-05',bad=[];const dated=new Set([].concat(...Object.values(Q_PHASE),...Object.values(Q_SEASON)).filter(Array.isArray).map(x=>x[0]));while(k<'2026-12-12'){const q=brewQ(k);if(q&&dated.has(q))bad.push(k);k=addDays(k,1)}return bad.length===0})()"))
    # Aquarius season (Jan 20 to Feb 17 2027): its pool can fill without moving any other day
    aq=p.evaluate('''(()=>{const run=n=>{brewApply({phase:Q_PHASE,season:Object.assign({},Q_SEASON,{aqu:n}),sky:{}});const o={};let k=SEASON_START;while(k<='2027-03-01'){o[k]=brewQ(k);k=addDays(k,1)}return o};
      const had=Q_SEASON.aqu,none=run(undefined),empty=run([]),some=run([['aq one','2027-01-20'],['aq two','2027-01-20'],['aq three','2027-01-20']]);run(had);return {none,empty,some}})()''')
    ck('an empty or missing Aquarius pool changes nothing',aq['none']==aq['empty'])
    on=[k for k,q in aq['some'].items() if q and q.startswith('aq ')]
    ck('Aquarius questions show in Aquarius season only, each once',len(on)==3 and min(on)>='2027-01-20' and max(on)<='2027-02-17',on)
    ck('no day before Jan 20 moves',all(aq['some'][k]==aq['none'][k] for k in aq['none'] if k<'2027-01-20'))
    ck('the season turns on Jan 20 and Feb 18',p.evaluate("['2027-01-19','2027-01-20','2027-02-17','2027-02-18'].map(brewSeason)")==['cap','aqu','aqu',None])
    ck('brew.json has a place for Aquarius',isinstance(p.evaluate("Q_SEASON.aqu"),list))
    ck('brew card shows on Today',p.evaluate("!!document.querySelector('.brewcard')"))
    ck('no em dashes or exclamation points in any question',p.evaluate("[].concat(...Object.values(Q_PHASE),...Object.values(Q_SEASON)).map(x=>Array.isArray(x)?x[0]:x).every(q=>!/[\\u2014!]/.test(q))"))
    ck('no page errors',not errs,errs)
    b.close()
print(f't_brewgap.py: {checks} checks, {fails} failed')
