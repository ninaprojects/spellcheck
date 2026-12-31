"""Standings rules (Nina, Dec 31, 2026; index.html). The first three checks a day score, 10 each. Level on points, more checks is ahead;
still level is a tie. The coven habit scores only in the coven. A group counts from the day it was started. A season ends on the Monday
on or after the equinox or solstice, the first one in March 2027. The iPhone app's Data/Race.swift follows the same rules."""
import os, datetime
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
SHOTS = os.environ.get('SHOTS')
fails = 0; checks = 0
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
        pg.clock.install(time=datetime.datetime(2026, 12, 23, 9, 30))
        pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        pg.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');")
        pg.goto('file://' + APP + '#standings'); pg.wait_for_timeout(500)
        pg.evaluate(SETUP); ev = pg.evaluate
        text = lambda: (ev('render()'), pg.inner_text('.body'))[1]

        ev("put('Nina','2026-12-22',5,{Ninax:1})")
        ck(f'{w} five checks score three, and a private one never counts', ev("pointsFor('Nina','2026-12-21','2026-12-27')") == {'pts': 30, 'days': 1, 'checks': 5}, ev("pointsFor('Nina','2026-12-21','2026-12-27')"))
        ev("for(let i=0;i<7;i++)put('Lauren',addDays('2026-12-14',i),5)")
        ck(f'{w} 210 is the most a week can score', ev("pointsFor('Lauren','2026-12-14','2026-12-20').pts") == 210)

        ev("put('Kellye','2026-12-21',2);put('Kellye','2026-12-22',1)")
        r = ev("raceRows(null,'2026-12-21',todayK()).map(x=>[x.p,x.pts,x.checks,x.rank])")
        ck(f'{w} level on points: more checks is ahead, not more days', r[0] == ['Nina', 30, 5, 1] and r[1] == ['Kellye', 30, 3, 2] and [x[3] for x in r[2:]] == [3, 3], r)
        t = text()
        ck(f'{w} the page says why', 'Nina leads. Same points as Kellye, 2 more checks.' in t, t)
        ck(f'{w} nothing is wider than the phone', ev('document.documentElement.scrollWidth<=innerWidth'))
        if SHOTS: pg.screenshot(path=os.path.join(SHOTS, f'standings-{w}.png'))
        ev("put('Kellye','2026-12-21',0);put('Kellye','2026-12-22',5)")
        ck(f'{w} two on the same points and checks share first', ev("raceRows(null,'2026-12-21',todayK()).filter(x=>x.rank===1).map(x=>x.p).sort()") == ['Kellye', 'Nina'] and ' are tied. ' in text())

        ev("put('Nina','2026-12-22',1,{'_coven_2026-12-21':1,'_spell_2026-12-21':1})")
        g = "{id:'sage',began:new Date(2026,11,22,15).getTime(),people:['Nina','Kellye']}"
        ck(f'{w} the coven habit scores in the coven', ev("pointsFor('Nina','2026-12-22','2026-12-22').pts") == 30)
        ck(f'{w} but not in another group, where the spell still does', ev(f"pointsFor('Nina','2026-12-22','2026-12-22',{g}).pts") == 20)
        ck(f'{w} a coven habit alone is no day in another group', ev(f"(put('Nina','2026-12-23',0,{{'_coven_2026-12-21':1}}),pointsFor('Nina','2026-12-23','2026-12-23',{g}).days)") == 0)
        ev("put('Kellye','2026-12-21',5)")
        ck(f'{w} a group counts from the day it was started', ev(f"raceStart({g})") == '2026-12-22' and ev(f"raceRows({g},'2026-12-21',todayK()).find(x=>x.p==='Kellye').pts") == 30)
        ck(f'{w} the coven, and a group with no date, count from the season', ev("[raceStart(null),raceStart({id:'coven',began:Date.now()}),raceStart({id:'x',began:0})]") == ['2026-11-05'] * 3)

        ck(f'{w} seasons turn on a Monday, the first in March 2027', ev("['2026-12-31','2027-03-21','2027-03-22','2027-06-20','2027-06-21','2027-09-26','2027-09-27','2027-12-26','2027-12-27'].map(raceSeason)")
           == ['2026-11-05', '2026-11-05', '2027-03-22', '2027-03-22', '2027-06-21', '2027-06-21', '2027-09-27', '2027-09-27', '2027-12-27'], ev("['2027-03-22','2027-06-21','2027-09-27','2027-12-27'].map(raceSeason)"))
        pg.click('[data-act=stand][data-v=season]'); pg.wait_for_timeout(200)
        ck(f'{w} Season counts days from its own start', 'of 49 days' in pg.inner_text('.body'), pg.inner_text('.body'))
        ck(f'{w} no errors', not errs, errs); ctx.close()
    b.close()
print(f'{checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
