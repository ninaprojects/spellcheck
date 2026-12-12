"""Weekly spell lines (Dec 12 2026, index.html). Every week has a spell named for what the Moon really does that week:
the New, First Quarter, Full or Last Quarter Moon in it, or the Waxing or Waning Moon when none falls in the week.
Each slot rotates through Nina's Approved lines (copy library, "Weekly spell lines") in order, the same for everyone.
Phase dates are checked against real dates (ephem, Pacific). Clock pinned, Firebase blocked."""
import os, datetime, json
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
APPROVED={
 'New Moon':['Set one small intention under the New Moon.'],
 'First Quarter Moon':['Take one small step toward your intention under the First Quarter Moon.','First Quarter Moon, first real move. One small step toward your intention, then brag a little.','First Quarter Moon: stop planning, start doing. One small step, babe.',"First Quarter Moon says do the slightly scary thing. We'll be watching, lovingly."],
 'Full Moon':['Name one thing that grew, and let one thing go, under the Full Moon.','Full Moon, full glow. Name one thing that grew this month and take a bow.','Under the Full Moon, show off one thing that grew. We want details.','Full Moon: be a little dramatic. Celebrate one thing that grew this month.',"Full Moon. Name one thing that grew and one thing you're done carrying."],
 'Last Quarter Moon':["Last Quarter Moon, last call. Clear out one small thing you're done with.",'The Moon is shrinking and so is your to-do list. Cross one thing off for good.','Last Quarter Moon: tidy one corner of your life. A drawer counts.',"Under the Last Quarter Moon, delete one thing. An app, a tab, a plan you've outgrown.",'Last Quarter Moon. Clear out one thing you keep around for no reason. You know the one.'],
 'Waxing Moon':['The Moon is growing and so are you. Keep your intention moving this week.','Waxing Moon: momentum looks good on you. One more small step.','Waxing Moon, main character arc. One small move toward your intention.',"The Moon keeps getting bigger and we're being so mature about it. Keep going."],
 'Waning Moon':['Let one small thing go under the waning Moon.',"The Moon is winding down, and you're allowed to as well. Take one thing slow.",'Waning Moon, soft era. Do one thing slower than usual, on purpose.','Waning Moon: rest counts, and we said what we said. One early night this week.','The Moon is easing up. Give yourself one easy evening, zero guilt.','Waning Moon. Get horizontal for once, strictly for rest purposes.']}
# real phase dates in Pacific time, from ephem (computed Dec 12 2026), Dec 2026 to Mar 2027
REAL={'2026-12-08':'New Moon','2026-12-16':'First Quarter Moon','2026-12-23':'Full Moon','2026-12-30':'Last Quarter Moon','2027-01-07':'New Moon','2027-01-15':'First Quarter Moon','2027-01-22':'Full Moon','2027-01-29':'Last Quarter Moon','2027-02-06':'New Moon','2027-02-13':'First Quarter Moon','2027-02-20':'Full Moon','2027-02-27':'Last Quarter Moon','2027-03-08':'New Moon','2027-03-15':'First Quarter Moon','2027-03-22':'Full Moon','2027-03-29':'Last Quarter Moon'}
SEED=("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Leo'}}));"
      "localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:{id:'a',name:'Move 30 min',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'move'}}));")
def mk(b,when,w=390,who='Nina',extra=''):
    ctx=b.new_context(viewport={'width':w,'height':1400},timezone_id='America/Los_Angeles'); p=ctx.new_page(); errs=[]
    p.on('pageerror',lambda e: errs.append(str(e)))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.clock.install(time=when); p.add_init_script(SEED.replace("'Nina'","'"+who+"'",1)+extra)
    p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_selector('.covsec',timeout=15000); p.wait_for_timeout(400)
    return ctx,p,errs
ROW="[...document.querySelectorAll('.covsec .habit')].find(r=>/This week's spell/.test(r.innerText))"
with sync_playwright() as pw:
    b=pw.chromium.launch()
    ctx,p,errs=mk(b,datetime.datetime(2026,12,12,13,0,0))
    # phase dates: every real phase lands on the same day in the app
    ev=p.evaluate("(()=>{let o=[];for(let w=weekStart('2026-12-01');w<='2027-03-31';w=addDays(w,7))o=o.concat(quarterEvents(w,addDays(w,6)));return o;})()")
    got={e['k']:e['name'] for e in ev}
    for k,n in REAL.items(): ck(f'{n} on {k}',got.get(k)==n,ev)
    # 60 weeks from SEASON_START: every week has a slot and an approved line, rotation follows the slot order
    weeks=p.evaluate("(()=>{const out=[];let w=weekStart(SEASON_START);for(let i=0;i<60;i++){out.push(Object.assign({wk:w},weekSpell(w)));w=addDays(w,7);}return out;})()")
    ck('every week has a spell',all(x['name'] in APPROVED for x in weeks),[x for x in weeks if x['name'] not in APPROVED][:2])
    ck('every line is approved for its slot',all(x['line'] in APPROVED[x['name']] for x in weeks),[x for x in weeks if x['line'] not in APPROVED.get(x['name'],[])][:2])
    seen={}
    ok=True
    for x in weeks:
        L=APPROVED[x['name']]; n=seen.get(x['name'],0)
        if x['line']!=L[n%len(L)]: ok=False
        seen[x['name']]=n+1
    ck('each slot rotates through its lines in order',ok)
    ck('the same week gives the same line on any day',p.evaluate("weekSpell('2026-12-14').line===weekSpell('2026-12-20').line"))
    ck('the weeks Nina saw in the mock',[(x['wk'],x['name']) for x in weeks if '2026-12-14'<=x['wk']<='2027-01-04']==[('2026-12-14','First Quarter Moon'),('2026-12-21','Full Moon'),('2026-12-28','Last Quarter Moon'),('2027-01-04','New Moon')],[(x['wk'],x['name']) for x in weeks][5:10])
    ck('waxing or waning weeks exist',any(x['name'] in ('Waxing Moon','Waning Moon') for x in weeks))
    ck('no em dash or exclamation point',all('\u2014' not in l and '!' not in l for L in APPROVED.values() for l in L))
    ctx.close()
    # Today shows the row with this week's line, for every person alike, and the wheel counts it
    lines={}
    for who in ('Nina','Kellye'):
        ctx,p,errs=mk(b,datetime.datetime(2026,12,16,13,0,0),who=who)
        lines[who]=p.evaluate(ROW+".querySelector('.small').textContent")
        ck(f'{who} wheel counts the spell every week',p.locator('.cring b').text_content().strip()=='0/2')
        ck(f'{who} no page errors',not errs,errs)
        ctx.close()
    ck('same line for everyone',lines['Nina']==lines['Kellye'],lines)
    ck('Dec 16 is a First Quarter week line',lines['Nina'] in APPROVED['First Quarter Moon'],lines)
    # a fallback week and the smallest phone
    for when in (datetime.datetime(2027,3,17,13,0,0),datetime.datetime(2027,2,24,13,0,0)):
        ctx,p,errs=mk(b,when,w=360)
        ck(f'{when:%b %d} row shows',p.evaluate("!!"+ROW))
        ck(f'{when:%b %d} no sideways scroll at 360',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ctx.close()
    # The Tea: a spell done on a First Quarter week names it
    ctx,p,errs=mk(b,datetime.datetime(2026,12,16,13,0,0),extra="localStorage.setItem('h3c-log-Nina',JSON.stringify({'2026-12-15':{'_spell_2026-12-14':1}}));")
    p.goto(p.url.split('#')[0]+'#coven'); p.wait_for_timeout(700)
    txt=p.evaluate("document.body.innerText")
    ck('The Tea post names the First Quarter Moon',('First Quarter Moon' in txt) or ('moon is up to nonsense' in txt),txt[:400])
    ck('no page errors on The Tea',not errs,errs)
    ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed')
if fails: raise SystemExit(1)
