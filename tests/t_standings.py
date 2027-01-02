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
        ck(f'{w} the page says why', 'Nina has the Moon.\nExtra credit: 2 checks.' in t, t)
        ck(f'{w} nothing is wider than the phone', ev('document.documentElement.scrollWidth<=innerWidth'))
        if SHOTS: pg.screenshot(path=os.path.join(SHOTS, f'standings-{w}.png'))
        ev("put('Kellye','2026-12-21',0);put('Kellye','2026-12-22',5)")
        ck(f'{w} two on the same points and checks share first', ev("raceRows(null,'2026-12-21',todayK()).filter(x=>x.rank===1).map(x=>x.p).sort()") == ['Kellye', 'Nina'] and 'Kellye and Nina are tied.\nThe Moon is seeing them both.' in text())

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
        ck(f'{w} won on checks: the cover says so', m.locator('.magw').inner_text().split('\n')[-2:] == ['Kellye, by 2 checks.', 'The Moon asked for them by name.'] and 'Kellye took the week.' in m.inner_text() and '12:00am' not in m.inner_text(), m.inner_text())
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

        # one string: the race, a string that opens where it is, and a habit done in private
        look = lambda: ev("""(()=>{const m=document.querySelector('.rmoon').getBoundingClientRect(),q=p=>document.querySelector(`#race .rcol[data-p=${p}]`),c=p=>{const r=q(p).querySelector('.fb').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]};
          return {moon:[m.left+m.width/2,m.top+m.height/2,m.width/2],n:c('Nina'),k:c('Kellye'),l:c('Lauren'),beads:q('Kellye').querySelectorAll('.b').length,high:document.querySelector('.say').getBoundingClientRect().bottom,names:document.querySelector('#race .nm').getBoundingClientRect().top}})()""")
        say = lambda: pg.inner_text('.say div').replace('\n\n', '\n')
        ev("(()=>{for(const p of PEOPLE)D.log[p]={};put('Kellye','2026-12-21',4);put('Kellye','2026-12-23',2);put('Lauren','2026-12-22',1);put('Nina','2026-12-21',0,{Ninax:1});put('Nina','2026-12-22',0,{Ninax:1});ui.standMode='week'})()")
        go('#me'); go('#standings'); pg.wait_for_timeout(1500); r = look()
        ck(f'{w} three beads a day at most, and the higher score stands higher', r['beads'] == 5 and r['k'][1] < r['l'][1] < r['n'][1], r)
        ck(f'{w} the Moon stands behind the leader, clear of the headline and the names', abs(r['moon'][0] - r['k'][0]) < 2 and abs(r['moon'][1] - r['k'][1]) < r['moon'][2] and r['moon'][1] - r['moon'][2] >= r['high'] and r['moon'][1] + r['moon'][2] <= r['names'] + 1, r)
        ck(f'{w} nothing ranks anyone or counts a missed day', not re.search(r'of 7|streak|Showed up', pg.inner_text('.body')))
        ev("void(window.__was=document.getElementById('race'))")
        pg.click('#race .rcol[data-p=Kellye] .fb'); pg.wait_for_timeout(1500)
        days = lambda: ev("[...document.querySelectorAll('#race .me .dy')].map(d=>[...d.children].map(x=>x.textContent).join(' '))")
        ck(f'{w} a tap opens the string where it is', ev("document.getElementById('race')===window.__was") and say() == 'Kellye, 55 points\n2 days of showing off' and days() == ['Mon 30', 'Wed 25'], (say(), days()))
        ck(f'{w} everyone else steps back, and the rule and the way on are there', ev("getComputedStyle(document.querySelector('#race .rcol[data-p=Nina]')).visibility") == 'hidden' and '20 for showing up, 5 for each encore.' in pg.inner_text('.rmore') and pg.locator('.rmore a[href="#person/Kellye"]').count() == 1)
        ck(f'{w} what opened is not under the tabs, and nothing is wider than the phone', ev("document.querySelector('.rmore').getBoundingClientRect().bottom<=document.querySelector('nav').getBoundingClientRect().top&&document.documentElement.scrollWidth<=innerWidth"))
        ev('render()'); ck(f'{w} a redraw leaves it open', say().startswith('Kellye, 55') and days() == ['Mon 30', 'Wed 25'])
        pg.keyboard.press('Escape'); pg.wait_for_timeout(1000)
        ck(f'{w} and it closes back to the race', say() == 'Kellye has the Moon.\nBy 35, if anyone asks.' and pg.locator('.rmore').count() == 0 and abs(look()['k'][0] - r['k'][0]) < 1, say())
        pg.click('#race .gh'); pg.wait_for_timeout(1000)
        ck(f'{w} at 0 with a private habit: it says so, and asks first', say() == "You've been doing it in private.\nOnly you can see this." and 'Ready to go public with Mine?' in pg.inner_text('.rmore') and ev("D.habits.Nina.Ninax.shared") is False, say())
        pg.click('.rmore [data-act=rclose]'); pg.wait_for_timeout(1000)
        ck(f'{w} keeping it private changes nothing', ev("D.habits.Nina.Ninax.shared") is False and pg.locator('#race .gh').count() == 1)
        ck(f"{w} a friend's private habit never shows", ev("(put('Lauren','2026-12-22',0,{Laurenx:1}),render(),document.querySelectorAll('#race .gh').length===1&&!document.querySelector('#race .rcol[data-p=Lauren] .hid'))"))
        pg.click('#race .gh'); pg.wait_for_timeout(1000); pg.click('[data-act=rshare]'); pg.wait_for_timeout(2600)
        ck(f'{w} one yes shares it, and you climb', ev("D.habits.Nina.Ninax.shared") is True and pg.locator('#race .gh').count() == 0 and ev("document.querySelector('#race .rcol[data-p=Nina] .nm b').textContent") == '40')
        ev("void(D.habits.Nina.Ninax.shared=false)")

        # the cover: first on The Tea on its Monday, opening once, and every one of them on the wall
        pg.clock.set_system_time(datetime.datetime(2026, 12, 21, 9, 0) + SLIDE)
        ev("(()=>{for(const p of PEOPLE)D.log[p]={};for(const p of ['Kellye','Lauren','Nina'])put(p,'2026-12-15',1);put('Lauren','2026-12-08',1);put('Lauren','2026-12-09',1)})()")
        go('#me'); go('#coven')
        ck(f'{w} on its Monday the cover comes first, and only once', ev("document.querySelector('.topcov').nextElementSibling.classList.contains('viberow')&&document.querySelectorAll('.feed[data-key^=\"win:coven:'+addDays(todayK(),-7)+'\"]').length===1") and pg.locator('.topcov.magfirst').count() == 1)
        ck(f'{w} three share it: three faces under one Moon', pg.locator('.topcov .tri .f3').count() == 3 and pg.locator('.topcov .ln path').count() == 3 and 'The Moon is not exclusive.' in pg.inner_text('.topcov'))
        ck(f'{w} its Moon is the one of the Monday it came out', ev("document.querySelector('.topcov .mo img').src===joinMoon('2026-12-21')&&joinMoon('2026-12-21')!==joinMoon('2026-12-28')"))
        go('#me'); pg.wait_for_timeout(900); go('#coven'); ck(f'{w} it opens out of a circle one time', pg.locator('.topcov').count() == 1 and pg.locator('.topcov.magfirst').count() == 0)
        go('#standings'); pg.click('[data-act=stand][data-v=season]'); pg.wait_for_timeout(200)
        ck(f'{w} the season has every cover, newest first', ev("[...document.querySelectorAll('.wall .magw i')].map(x=>x.textContent)") == ['Week 2', 'Week 1'])
        ck(f'{w} and says who leads it', say() == 'Lauren leads the season,\ntwo covers deep.', say())
        pg.click('.wall a >> nth=1'); pg.wait_for_timeout(300)
        ck(f'{w} a cover on the wall opens its post', pg.locator(sl('.feed[data-key="win:coven:2026-12-07"]')).count() == 1 and pg.locator('[data-act=rx]').count() == 3 and pg.locator('nav a.on[data-tab=coven]').count() == 1)
        for bad in ('coven:2026-12-08', 'nobody:2026-12-07', 'x', 'coven:2027-12-27'):
            go('#cover/' + bad); ck(f'{w} no cover at {bad}', pg.locator('.mag').count() == 0)
        # Safari with its own bar leaves less room (Jan 1, 2027, seen on a Mac): the whole race still fits over the tabs, and closing stays in reach
        pg.set_viewport_size({'width': w, 'height': 690})
        for name, js in (('one leader', "put('Kellye',k,5)"), ('a tie', "put('Kellye',k,5);put('Nina',k,5)"), ('ahead on checks', "put('Kellye',k,5);put('Nina',k,i?5:4)")):
            ev("(()=>{for(const p of PEOPLE)D.log[p]={};D.log.Kellye={};const a=weekStart(todayK());for(let i=0,k=a;k<=todayK();i++,k=addDays(k,1)){" + js + "}ui.raceWho=null;ui.standMode='week';_raceRoom=0})()")
            go('#me'); ev("scrollTo(0,0)"); go('#standings'); pg.wait_for_timeout(1500)
            r = ev("(()=>{const b=e=>document.querySelector(e).getBoundingClientRect();return {names:Math.max(...[...document.querySelectorAll('.rcol .nm b')].map(e=>e.getBoundingClientRect().bottom)),nav:b('nav').top,moon:b('.rmoon').top,say:b('.say').bottom}})()")
            ck(f'{w} {name}: every score is above the tabs on a short screen', r['names'] <= r['nav'] and r['moon'] >= r['say'], r)
            pg.click('#race .rcol[data-p=Kellye] .fb'); pg.wait_for_timeout(1600)
            r = ev("(()=>{const b=e=>document.querySelector(e).getBoundingClientRect();return {x:b('.say .x').top,head:b('.pghd').bottom,more:b('.rmore').bottom,nav:b('nav').top}})()")
            ck(f'{w} {name}: an open string fits, and its X is under the header, not behind it', r['x'] >= r['head'] and r['more'] <= r['nav'], r)
            ck(f'{w} {name}: no ring around the X after a tap', not ev("document.querySelector('.say .x').matches(':focus-visible')"))
            pg.keyboard.press('Escape'); pg.wait_for_timeout(700)
        # the days before it starts: everybody is at 0 whatever they did, and the page says when it starts
        pre = ctx.new_page(); pre.on('pageerror', lambda e: errs.append(str(e)))
        pre.clock.install(time=datetime.datetime.combine(START, datetime.time(18, 30)) - datetime.timedelta(days=1))
        pre.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        pre.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina','{\"setup\":true}');")
        pre.goto('file://' + APP + '#standings'); pre.wait_for_timeout(500); pre.evaluate(SETUP)
        pre.evaluate("(()=>{for(let i=-6;i<0;i++)put('Kellye',addDays(RACE_START,i),3);render()})()"); pre.wait_for_timeout(300)
        t = pre.inner_text('.body')
        ck(f'{w} before it starts, the page says when', f"It starts {START.strftime('%B')} {START.day}." in t and 'Nobody has scored' not in t, t)
        ck(f'{w} and everybody is at 0', pre.evaluate("raceRows(null,weekStart(todayK()),todayK()).every(r=>!r.pts)"))
        if SHOTS: pre.screenshot(path=os.path.join(SHOTS, f'standings-before-{w}.png'))
        pre.click('[data-act=stand][data-v=season]'); pre.wait_for_timeout(200); t = pre.inner_text('.body')
        ck(f'{w} Season counts no days yet', 'It starts' in t and 'Showed up' not in t, t); pre.close()
        ck(f'{w} no errors', not errs, errs); ctx.close()
    b.close()
print(f'{checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
