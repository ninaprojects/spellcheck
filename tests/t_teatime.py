"""The Tea timestamps (Dec 2026, index.html): every post carries a gray day label (Today, Yesterday, Mon Nov 30), and a
habit post made after this release also carries the exact time, saved in h3-ts-<Person> when the habit is ticked.
Old posts keep the day only. Undo clears the time. Clock pinned to Nov 13 2026 3:42pm, no network."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED="""
localStorage.setItem('h3-whoami','Nina');
localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));
const hb=(id,n)=>({[id]:{id,name:n,type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'move'}});
localStorage.setItem('h3c-habits-Nina',JSON.stringify(hb('a','Move')));
localStorage.setItem('h3c-habits-Kellye',JSON.stringify(hb('k','Move')));
localStorage.setItem('h3c-log-Kellye',JSON.stringify({'2026-11-12':{k:1},'2026-11-10':{k:1}}));
"""
def feed(page): return page.evaluate("[...document.querySelectorAll('.feed')].map(e=>({t:e.innerText,ts:(e.querySelector('.fts')||{}).textContent||''}))")
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx=b.new_context(viewport={'width':w,'height':800}); page=ctx.new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED); errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
        page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.strip')
        page.click('[data-act=tog][data-id=a]'); page.wait_for_timeout(300)
        ts=page.evaluate("JSON.parse(localStorage.getItem('h3c-ts-Nina')||'null')")
        ck(f'{w} tick saves the time',ts and ts.get('2026-11-13',{}).get('a',0)>0,ts)
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(500)
        f=feed(page); labs=[x['ts'] for x in f]
        ck(f'{w} every post has a label',len(f)>=3 and all(labs),labs)
        ck(f'{w} new post shows Today with exact time',any(l.startswith('Today, ') and l.endswith('pm') for l in labs),labs)
        ck(f'{w} yesterday post shows day only','Yesterday' in labs,labs)
        ck(f'{w} older post shows weekday and date','Tue Nov 10' in labs,labs)
        ck(f'{w} no label wider than the card',page.evaluate("[...document.querySelectorAll('.fts')].every(e=>e.scrollWidth<=e.parentElement.clientWidth)"))
        ck(f'{w} stampLabel edge cases',page.evaluate("""(()=>{const t=todayK();const late=new Date(2026,10,12,23,50).getTime();
          return stampLabel(t,Date.now()).startsWith('Today, ')&&stampLabel(addDays(t,-1),Date.now())==='Yesterday, added today 3:42pm'&&stampLabel(addDays(t,-3),new Date(2026,10,12,9,2).getTime())==='Tue Nov 10, added yesterday 9:02am'&&stampLabel('2026-11-12',late)==='Yesterday, 11:50pm'&&stampLabel('',1)===''&&stampLabel(t,NaN)==='Today'&&stampLabel(t,new Date(2026,11,12,0,5).getTime())==='Today'})()"""))
        page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.strip')
        page.click('[data-act=tog][data-id=a]'); page.wait_for_timeout(300)
        ts=page.evaluate("JSON.parse(localStorage.getItem('h3c-ts-Nina')||'{}')")
        ck(f'{w} undo clears the time',not ts.get('2026-11-13'),ts)
        # the moon spell is not a habit, but its post carries a time too
        page.click('[data-id^="_spell_"]'); page.wait_for_timeout(300)
        ts=page.evaluate("JSON.parse(localStorage.getItem('h3c-ts-Nina')||'{}')")
        ck(f'{w} spell saves the time',any(k.startswith('_spell_') for k in ts.get('2026-11-13',{})),ts)
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(500)
        sp=[x['ts'] for x in feed(page) if 'Nina' in x['t'] and x['ts'].startswith('Today, ')]
        ck(f'{w} spell post shows the exact time',len(sp)==1,feed(page))
        page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.strip')
        page.click('[data-id^="_spell_"]'); page.wait_for_timeout(300)
        ts=page.evaluate("JSON.parse(localStorage.getItem('h3c-ts-Nina')||'{}')")
        ck(f'{w} undoing the spell clears the time',not ts.get('2026-11-13'),ts)
        ck(f'{w} group habit, vote and brew posts carry a time',page.evaluate("""(()=>{const wk=weekStart(todayK());
          D.habits.Kellye.g={id:'g',groupId:'g',groupOwner:'Kellye',name:'Walk',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:new Date(2026,10,11,9,5).getTime(),createdDay:'2026-11-11'};
          D.vote.Kellye[wk]='phone';const it=buildFeed();const L=i=>i&&stampLabel(String(i.at).slice(0,10),i.ms);
          return L(it.find(i=>i.id==='g:g'))==='Wed Nov 11, 9:05am'&&L(it.find(i=>i.id==='vote:'+wk))==='Mon Nov 9, 12:00am'})()"""))
        ck(f'{w} ties share a rank',page.evaluate("""(()=>{const d=document.createElement('div');d.innerHTML=viewStandings();
          const r=[...d.querySelectorAll('.rank')].map(e=>[+e.firstElementChild.textContent,e.lastElementChild.firstElementChild.textContent]);
          return r.length===4&&r.every(x=>x[0]===r.findIndex(y=>y[1]===x[1])+1)&&new Set(r.map(x=>x[0])).size<4})()"""))
        ck(f'{w} no page errors',not errs,errs); ctx.close()
print(f'{checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
