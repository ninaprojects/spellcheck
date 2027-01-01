"""Standings rules (Nina, Dec 31, 2026; index.html). The first check of a day scores 20, the next two 5 each. Level on points, more checks is ahead;
still level is a tie. The coven habit scores only in the coven. A group counts from the day it was started. A season ends on the Monday
on or after the equinox or solstice, the first one in March 2027. The iPhone app's Data/Race.swift follows the same rules."""
import os, re, datetime
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
SHOTS = os.environ.get('SHOTS')
fails = 0; checks = 0
# The weeks below are written as December 2026 and slide, so that Dec 7 is the Monday the race goes live, whatever that day is set to.
START = datetime.date.fromisoformat(re.search(r"const RACE_START='([\d-]+)'", open(APP).read()).group(1))
SLIDE = START - datetime.date(2026, 12, 7)
def sl(x):
    if isinstance(x, str): return re.sub(r'2026-12-\d\d', lambda m: (datetime.date.fromisoformat(m.group(0)) + SLIDE).isoformat(), x)
    return [sl(y) for y in x] if isinstance(x, list) else x
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:400])

# n things done on a day: 'h0', 'h1' ... are shared habits, five each
SETUP = """()=>{
  for(const p of PEOPLE){D.habits[p]={};for(let i=0;i<5;i++){const id=p+i;D.habits[p][id]={id,name:'H'+i,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:i+1,createdDay:'2026-11-01'};}
    D.habits[p][p+'x']={id:p+'x',name:'Mine',type:'yesno',days:[1,1,1,1,1,1,1],shared:false,created:9,createdDay:'2026-11-01'};D.log[p]={};}
  window.put=(p,k,n,extra)=>{D.log[p][k]={...Object.fromEntries(Array.from({length:n},(_,i)=>[p+i,1])),...(extra||{})};};
}"""

with sync_playwright() as pw:
    b = pw.chromium.launch()
    for w, scheme in ((360, 'light'), (390, 'light'), (430, 'dark')):
        ctx = b.new_context(viewport={'width': w, 'height': 844}, color_scheme=scheme); pg = ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.clock.install(time=datetime.datetime(2026, 12, 23, 9, 30) + SLIDE)
        pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        pg.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');")
        pg.goto('file://' + APP + '#standings'); pg.wait_for_timeout(500)
        pg.evaluate(SETUP); ev = lambda js: pg.evaluate(sl(js))
        text = lambda: (ev('render()'), pg.inner_text('.body'))[1]

        ev("put('Nina','2026-12-22',5,{Ninax:1})")
        ck(f'{w} five checks score three, and a private one never counts', ev("pointsFor('Nina','2026-12-21','2026-12-27')") == {'pts': 30, 'days': 1, 'checks': 5}, ev("pointsFor('Nina','2026-12-21','2026-12-27')"))
        ev("for(let i=0;i<7;i++)put('Lauren',addDays('2026-12-14',i),5)")
        ck(f'{w} 210 is the most a week can score', ev("pointsFor('Lauren','2026-12-14','2026-12-20').pts") == 210)

        ck(f'{w} the first check of a day is 20, then 5 and 5', ev("[0,1,2,3,4].map(n=>(put('Carolina','2026-12-22',n),pointsFor('Carolina','2026-12-22','2026-12-22').pts))") == [0, 20, 25, 30, 30]); ev("D.log.Carolina={}")
        ev("put('Kellye','2026-12-21',3)")
        r = ev("raceRows(null,'2026-12-21',todayK()).map(x=>[x.p,x.pts,x.checks,x.rank])")
        ck(f'{w} level on points: more checks is ahead', r[0] == ['Nina', 30, 5, 1] and r[1] == ['Kellye', 30, 3, 2] and [x[3] for x in r[2:]] == [3, 3], r)
        t = text()
        ck(f'{w} the page says why', 'Nina leads. Same points as Kellye, 2 more checks.' in t, t)
        ck(f'{w} nothing is wider than the phone', ev('document.documentElement.scrollWidth<=innerWidth'))
        if SHOTS: pg.screenshot(path=os.path.join(SHOTS, f'standings-{w}.png'))
        ev("put('Kellye','2026-12-21',0);put('Kellye','2026-12-22',5)")
        ck(f'{w} two on the same points and checks share first', ev("raceRows(null,'2026-12-21',todayK()).filter(x=>x.rank===1).map(x=>x.p).sort()") == ['Kellye', 'Nina'] and ' are tied. ' in text())

        ev("put('Nina','2026-12-22',1,{'_coven_2026-12-21':1,'_spell_2026-12-21':1})")
        g = "{id:'sage',began:new Date('2026-12-22T15:00').getTime(),people:['Nina','Kellye']}"
        ck(f'{w} the coven habit scores in the coven', ev("pointsFor('Nina','2026-12-22','2026-12-22').pts") == 30)
        ck(f'{w} but not in another group, where the spell still does', ev(f"pointsFor('Nina','2026-12-22','2026-12-22',{g}).pts") == 25)
        ck(f'{w} a coven habit alone is no day in another group', ev(f"(put('Nina','2026-12-23',0,{{'_coven_2026-12-21':1}}),pointsFor('Nina','2026-12-23','2026-12-23',{g}).days)") == 0)
        ev("put('Kellye','2026-12-21',5)")
        ck(f'{w} a group counts from the day it was started', ev(f"raceStart({g})") == sl('2026-12-22') and ev(f"raceRows({g},'2026-12-21',todayK()).find(x=>x.p==='Kellye').pts") == 30)
        ck(f'{w} the coven, and a group with no date, count from the season', ev("[raceStart(null),raceStart({id:'coven',began:Date.now()}),raceStart({id:'x',began:0})]") == [START.isoformat()] * 3)

        ck(f'{w} seasons turn on a Monday, the first in March 2027', ev("[RACE_START,'2027-03-21','2027-03-22','2027-06-20','2027-06-21','2027-09-26','2027-09-27','2027-12-26',addDays('2027-12-26',1)].map(raceSeason)")
           == [START.isoformat()] * 2 + ['2027-03-22', '2027-03-22', '2027-06-21', '2027-06-21', '2027-09-27', '2027-09-27', '2027-12-27'], ev("['2027-03-22','2027-06-21','2027-09-27','2027-12-27'].map(raceSeason)"))
        # last week's winner is a post in The Tea, as a magazine cover
        ev("""()=>{loaded=true;for(const p of PEOPLE)D.log[p]={};put('Kellye','2026-12-15',5);put('Nina','2026-12-15',3);put('Lauren','2026-12-08',1);put('Nina','2026-12-22',1);}""")
        wins = lambda: ev("buildFeed().filter(x=>x.id.startsWith('win:')).map(x=>[x.id,x.at,x.who])")
        ck(f'{w} one cover for each finished week in the feed, on the Monday after', wins() == sl([['win:coven:2026-12-14', '2026-12-21b', 'Kellye'], ['win:coven:2026-12-07', '2026-12-14b', 'Lauren']]), wins())
        go = lambda h: (ev(f"location.hash='{h}'"), pg.wait_for_timeout(300))
        go('#coven'); m = pg.locator(sl('.feed[data-key="win:coven:2026-12-14"]'))
        ck(f'{w} won on checks: the cover says so', m.locator('.magw').inner_text().split('\n')[-1] == 'Kellye, by 2 checks.' and 'Kellye took the week.' in m.inner_text() and '12:00am' not in m.inner_text(), m.inner_text())
        ck(f'{w} it can be reacted to and talked about', m.locator('[data-act=rx]').count() == 3 and m.locator('[data-act=cmtopen],.rxrow .link,.rxrow button').count() > 3)
        ck(f'{w} the cover is 3 to 4 and nothing is wider than the phone', ev("(()=>{const r=document.querySelector('.mag').getBoundingClientRect();return Math.abs(r.width/r.height-.75)<.01&&document.documentElement.scrollWidth<=innerWidth})()"))
        ev("put('Nina','2026-12-15',5);render()")
        ck(f'{w} a tie puts both on it', ev("[...document.querySelectorAll('.feed[data-key=\"win:coven:2026-12-14\"] .magp span')].length") == 2 and 'Kellye and Nina, tied.' in m.inner_text() and 'Kellye and Nina took the week.' in m.inner_text(), m.inner_text())
        ck(f'{w} a group has no cover from before it began', ev("weekCover({id:'sage',began:new Date('2026-12-22T00:00').getTime(),people:PEOPLE,name:'x'},'2026-12-14')") is None)
        ev("loaded=false"); ck(f'{w} no cover before the check-ins are in', wins() == []); ev("loaded=true;put('Nina','2026-12-22',1)")
        go('#standings')
        pg.click('[data-act=stand][data-v=season]'); pg.wait_for_timeout(200)
        ck(f'{w} nobody scores from before the race went live', ev("(put('Lauren',addDays(RACE_START,-1),3),raceRows(null,'2026-11-05',todayK()).find(x=>x.p==='Lauren').checks)") == 1)
        ck(f'{w} Season counts days from its own start', 'of 17 days' in pg.inner_text('.body'), pg.inner_text('.body'))
        ck(f'{w} no errors', not errs, errs); ctx.close()
    b.close()
print(f'{checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
