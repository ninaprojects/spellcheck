"""Charms, stage 1 (index.html): the rules for every charm (milestones, comeback, perfect week, New Moon, Full Moon, your moon),
the chain and Next up on a habit's page, See all (#charms/<id>), the milestone reveal card and its rotating lines, the small
charm that floats up on Today, the "Charm tomorrow" hint, and the approved wording word for word.
Runs with Firebase blocked, on the local cache, with the clock pinned. Never touches the real database."""
import os, json, sys, datetime as dt
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name)
D=lambda s:dt.date.fromisoformat(s)
def days(a,b,skip=()):
    out=[];d=D(a)
    while d<=D(b):
        if d.isoformat() not in skip: out.append(d.isoformat())
        d+=dt.timedelta(1)
    return out
E=[1]*7
H={
 'a':{'id':'a','name':'Move','type':'yesno','days':E,'shared':True,'created':1,'createdDay':'2026-11-09','preset':'move'},   # the long one
 'c':{'id':'c','name':'Stretch','type':'yesno','days':E,'shared':False,'created':2,'createdDay':'2026-12-09'},             # new, two misses in a row
 'd':{'id':'d','name':'Lift','type':'yesno','days':[1,0,1,0,1,0,0],'shared':False,'created':3,'createdDay':'2026-11-30'},   # Mon Wed Fri
 'e':{'id':'e','name':'Run','type':'yesno','days':E,'perWeek':3,'shared':False,'created':4,'createdDay':'2026-11-30'},      # three times a week
 'f':{'id':'f','name':'Read','type':'yesno','days':E,'shared':False,'created':5,'createdDay':'2026-12-06'},                # six in a row, today open
 'g':{'id':'g','name':'Floss','type':'yesno','days':E,'shared':False,'created':6,'createdDay':'2026-12-06'},               # six in a row, today open
 'h':{'id':'h','name':'Walk','type':'yesno','days':E,'shared':False,'created':7,'createdDay':'2026-12-07'},                # six in a row with today done
 'j':{'id':'j','name':'Journal','type':'yesno','days':E,'shared':False,'created':8,'createdDay':'2026-12-08'},             # did Dec 8 to 10, missed 11, today open
 'm':{'id':'m','name':'Midweek','type':'yesno','days':E,'shared':False,'created':9,'createdDay':'2026-12-02'},             # made on a Wednesday
}
LOG={}
def put(hid,ks):
    for k in ks: LOG.setdefault(k,{})[hid]=1
put('a',days('2026-11-09','2026-12-11',skip=('2026-11-14','2026-11-22','2026-12-01')))
put('c',['2026-12-09'])                                   # missed the 10th and 11th
put('d',['2026-11-30','2026-12-02','2026-12-04','2026-12-07','2026-12-09'])   # one whole week, then Mon and Wed
put('e',['2026-11-30','2026-12-03','2026-12-05','2026-12-08'])               # three last week, one this week
put('f',days('2026-12-06','2026-12-11')); put('g',days('2026-12-06','2026-12-11'))
put('h',days('2026-12-07','2026-12-12'))
put('j',days('2026-12-08','2026-12-10'))
put('m',days('2026-12-02','2026-12-06'))                  # every day of a week it did not exist for on Monday
def seed(page,big3,extra=''):
    page.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3-claimed:Nina','1');"
      "if(!sessionStorage.getItem('seeded')){sessionStorage.setItem('seeded','1');"
      "localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:%s}));"
      "localStorage.setItem('h3c-habits-Nina',JSON.stringify(%s));localStorage.setItem('h3c-log-Nina',JSON.stringify(%s));}%s"%(json.dumps(big3),json.dumps(H),json.dumps(LOG),extra))
def open_(b,w=390,scheme='light',big3=None,motion='no-preference'):
    ctx=b.new_context(viewport={'width':w,'height':844},device_scale_factor=1,color_scheme=scheme,timezone_id='America/Los_Angeles',reduced_motion=motion,has_touch=True)
    page=ctx.new_page(); page.clock.install(time=dt.datetime(2026,12,12,17,15))   # 9:15am in Los Angeles
    page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    seed(page,big3 or {'sun':'Libra','moon':'Pisces','rising':''}); errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.deck')
    return ctx,page,errs
def go(page,h,sel):
    page.evaluate(f"location.hash='{h}'"); page.wait_for_selector(sel)
N=lambda page,i:page.evaluate(f"charmSnap(D.habits.Nina['{i}'])")
with sync_playwright() as pw:
    b=pw.chromium.launch()
    ctx,page,errs=open_(b)
    ck('the test clock is Sat Dec 12 2026',page.evaluate("todayK()")=='2026-12-12')
    # ---- the wording, word for word from the copy library ----
    names=page.evaluate("Object.fromEntries(Object.entries(CH).map(([k,v])=>[k,[v.n,v.got||'',v.how||'']]))")
    want={'m7':["It's a thing now",'',''],'m14':['Suspiciously consistent','',''],'m30':['Main character month','',''],'m60':['Not a phase','',''],'m100':['Triple digits','',''],
     'back':['Back like she never left','Took a day. Came back hotter.','This one finds you'],
     'week':['Flawless, actually','Never once left us hanging, all week',"One whole week, every planned day. That's it."],
     'newmoon':['Clean slate','Done while the Moon was hiding','Catch the next New Moon. Fresh start, built in.'],
     'fullmoon':['No filter','Did it with the lights all the way on','Catch the next Full Moon. Lights on.'],
     'mine':['Home turf','The Moon was at your place. You delivered.','The Moon is coming to your sign. Be there.']}
    ck('charm names and small text match the approved copy',names==want)
    rv=page.evaluate("CH_REVEAL")
    ck('five milestones, four reveal lines each',sorted(rv.keys(),key=int)==['7','14','30','60','100'] and all(len(v)==4 for v in rv.values()))
    ck('reveal lines match the approved copy (spot checks)',rv['7'][1]=='One week down. Somebody alert the group chat.' and rv['60'][0]=="Sixty days. So it wasn't a phase. We love being right about you." and rv['100'][3]=="A hundred days. We've never seen anyone go this long, and we have questions." and rv['30'][2]=="Thirty days. We'd like to speak to whoever raised you. Good job, them." and rv['14'][3]=='Fourteen days running. That kind of stamina, we\'re simply noting it.')
    src=open(APP,encoding='utf-8').read(); blk=src[src.index('const CH_MILES='):src.index('function viewDetail(id){')]+src[src.index('/* ---------- Charms, stage 1'):src.index('</style>')]
    ck('no em dashes and no "spell" or "cast" in the charm code',chr(8212) not in blk and 'spell' not in blk.lower().replace('spellcheck','') and 'cast' not in blk.lower())
    ck('the app never speaks as "I" in a charm line',not any((' I ' in ' '+x+' ') for v in want.values() for x in v) and not any(' I ' in ' '+l for v in rv.values() for l in v))
    # ---- the rules ----
    a=N(page,'a'); ev=page.evaluate("charmEvents('Nina',D.habits.Nina.a)")
    day=lambda c:[e['k'] for e in ev if e['c']==c]
    ck('7 days in a row earns the milestone once, on the day it happened',a.get('m7')==1 and day('m7')==['2026-11-21'] and 'm14' not in a)
    ck('a comeback is one missed day, then back the next: three of them',day('back')==['2026-11-15','2026-11-23','2026-12-02'])
    ck('a perfect week is every planned day, Monday to Sunday',day('week')==['2026-11-29'])
    ck('Full Moon of Nov 24 2026, done that day',day('fullmoon')==['2026-11-24'])
    ck('New Moon of Dec 8 2026 (Pacific), done that day; the Nov 8 one was before the habit existed',day('newmoon')==['2026-12-08'])
    ck('your moon: once per visit of the Moon to your Moon sign',len(day('mine'))==1 and page.evaluate(f"moonSign('{day('mine')[0]}')")=='Pisces')
    ck('events come back oldest first',[e['k'] for e in ev]==sorted(e['k'] for e in ev))
    ck('missing a day never takes a charm away: the 7 day charm survived three misses',a.get('m7')==1 and page.evaluate("streak('Nina',D.habits.Nina.a)")==10)
    c=N(page,'c'); ck('two misses in a row is not a comeback, and nothing yet for a new habit',c=={})
    d=N(page,'d'); ck('a habit planned three days a week earns the perfect week with three ticks',d.get('week')==1 and page.evaluate("charmEvents('Nina',D.habits.Nina.d).find(e=>e.c==='week').k")=='2026-12-04')
    e=N(page,'e'); ck('a times-a-week habit earns it the day it hits its number',e.get('week')==1 and page.evaluate("charmEvents('Nina',D.habits.Nina.e).find(e=>e.c==='week').k")=='2026-12-05')
    ck('a times-a-week habit has no day milestones and no comeback',page.evaluate("charmList('Nina',D.habits.Nina.e).join()")=='week,newmoon,fullmoon,mine')
    ck('a daily habit has all ten',page.evaluate("charmList('Nina',D.habits.Nina.a).join()")=='back,week,newmoon,fullmoon,mine,m7,m14,m30,m60,m100')
    ck('a habit made midweek does not get that first partial week',N(page,'m').get('week') is None)
    ck('the streak the charms count is the streak the app shows',page.evaluate("Object.values(D.habits.Nina).filter(h=>!h.perWeek).every(h=>{let cur=0;const t=todayK();for(let k=h.createdDay;k<=t;k=addDays(k,1)){if(!counts(h,k))continue;if(isDone('Nina',h,k))cur++;else if(k!==t)cur=0;}return cur===streak('Nina',h);})"))
    # ---- the habit page ----
    # ---- the habit page: one slim strand and one Next up line (the slim system, Dec 15 2026) ----
    go(page,'#habit/a','.chstrip')
    tx=page.inner_text('#app')
    st=page.locator('.chstrip')
    ck('habit page: name, streak, strand, count and See all',page.locator('.chead .h1').inner_text()=='Move' and page.locator('.cstreak b').inner_text()=='10' and st.locator('.chn').inner_text().strip().lower()=='8 charms' and st.locator('.link').inner_text().strip().lower()=='see all')
    ck('the whole strand is the link to See all, 44px tall',st.get_attribute('href')=='#charms/a' and page.evaluate("document.querySelector('.chstrip').tagName")=='A' and page.evaluate("document.querySelector('.chstrip').getBoundingClientRect().height")>=44)
    ck('the strand shows the last six earned and the next milestone',st.locator('.chm.on').count()==6 and st.locator('.chm.nx').count()==1 and st.locator('.chm.off').count()==0)
    ck('the strand says what it shows to a screen reader','8 charms earned' in (st.get_attribute('aria-label') or ''))
    ck('the strand is slim: the charms take under 110px of the page, was about 400',page.evaluate("(()=>{const a=document.querySelector('.chstrip').getBoundingClientRect(),b=document.querySelector('.nx1').getBoundingClientRect();return a.height+b.height;})()")<110)
    nx=page.locator('.nx1'); ck('Next up is one line: the closest charm, with its bar',nx.count()==1 and 'Suspiciously consistent' in nx.inner_text() and '4 DAYS TO GO' in nx.inner_text().upper() and nx.locator('u i').count()==1 and 'Next up:' in nx.locator('.sr').inner_text())
    ck('"Longest" is still on the page and "Yes or no" is gone','Longest: 10 days.' in tx and 'Yes or no' not in tx)
    go(page,'#habit/e','.chstrip'); ck('a weekly habit page works and counts weeks','week' in page.locator('.cstreak').inner_text() and page.locator('.nx1').count()==1)
    go(page,'#habit/c','.chstrip'); ck('a habit with no charms shows an empty strand and 0 charms',page.locator('.chstrip .chn').inner_text().strip().lower()=='0 charms' and page.locator('.chstrip .chm.on').count()==0)
    # ---- the art: every charm is a cut stone (Nina, Dec 15 2026) ----
    ck('every charm is drawn as a faceted stone, the moons and the perfect week too',page.evaluate("Object.keys(CH).every(c=>(CH_ART[CH[c].art].match(/class=\"fz\"/g)||[]).length>=12)"))
    ck('no flat discs or bars are left',page.evaluate("!Object.values(CH_ART).some(a=>/class=\"(en|pl|m)\"/.test(a))"))
    # ---- ways in: Today, the Habits tab, Me ----
    go(page,'#today','.deck')
    tr=page.locator('.chstrip.today'); ck('Today: one strand under Your habits that opens The jewel box',tr.count()==1 and tr.get_attribute('href')=='#charms' and tr.locator('.chn').inner_text().strip().lower()=='15 charms' and page.evaluate("(()=>{let n=document.querySelector('.chstrip.today').nextElementSibling;if(n.classList.contains('hint1'))n=n.nextElementSibling;return n.classList.contains('deck');})()"))
    ck('Today: the strand shows one of each kind, not six of the same',page.evaluate("(()=>{const k=charmKinds(charmAll('Nina'),8).map(e=>e.c);return new Set(k).size===k.length&&k.length===document.querySelectorAll('.chstrip.today .chm').length;})()"))
    ck('Today: the cards themselves did not gain a second thing to tap',page.locator('.deck .htile .hg').count()==0 and page.locator('.deck .htile a').count()==0)
    go(page,'#habits','.hcard')
    ck('Habits tab: small stones and the count beside the streak',page.locator('.hcard').first.locator('.hg').get_attribute('aria-label')=='8 charms' and page.locator('.hcard').first.locator('.hg svg').count()==3 and page.locator('.hcard').first.locator('.hg b').inner_text()=='8')
    ck('Habits tab: a habit with no charms shows no stones',page.evaluate("[...document.querySelectorAll('.hcard')].find(c=>c.querySelector('.name').textContent==='Stretch').querySelector('.hg')===null"))
    go(page,'#me','.jbx')
    ck('Me: The jewel box card sits under the Big 3 and above Shared habits',page.evaluate("(()=>{const j=document.querySelector('.jbx');return !!j.previousElementSibling.querySelector('.b3, .b3c, [data-act=b3edit]')&&/Shared habits/.test(j.nextElementSibling.textContent.slice(0,20));})()"))
    ck('Me: it is one link with the title and the total',page.locator('.jbx').get_attribute('href')=='#charms' and page.locator('.jbx .hsec').inner_text()=='The jewel box' and page.locator('.jbx .jtop span').inner_text().strip().lower()=='15 charms')
    ck('Me: the card is slim and its title row is not the page header class (that one adds the iPhone safe area as padding: the card was huge on Nina\'s phone)',page.evaluate("(()=>{const j=document.querySelector('.jbx');return j.getBoundingClientRect().height<100&&!j.querySelector('.top')&&getComputedStyle(j.querySelector('.jtop')).paddingTop==='0px'&&getComputedStyle(j.querySelector('.jtop')).paddingLeft==='0px';})()"))
    # ---- the one-time hint for press and hold (Dec 15 2026, wording approved by Nina) ----
    go(page,'#today','.deck')
    hn=page.locator('.hint1')
    ck('Today: the hint shows once, word for word, with Got it',hn.count()==1 and hn.locator('span').inner_text()=="Tap it to check it off. Hold it to open it. You're a natural." and hn.locator('button').inner_text().strip().lower()=='got it')
    ck('the hint sits right above the cards and Got it is 44px tall',page.evaluate("document.querySelector('.hint1').nextElementSibling.classList.contains('deck')") and page.evaluate("document.querySelector('.hint1 button').getBoundingClientRect().height")>=44)
    ck('the hint does not cause sideways scroll',page.evaluate("document.documentElement.scrollWidth")<=390)
    hn.locator('button').click(); page.clock.run_for(200)
    ck('Got it closes it for good on this phone',page.locator('.hint1').count()==0 and page.evaluate("localStorage.getItem('h3-hint-hold')")=='1' and page.evaluate("render();document.querySelectorAll('.hint1').length")==0)
    page.evaluate("localStorage.removeItem('h3-hint-hold');render()"); ck('(reset for the next check: the hint is back)',page.locator('.hint1').count()==1)
    # ---- opening a habit from its card (Dec 15 2026) ----
    go(page,'#habits','.hcard')
    page.locator('.hcard').first.locator('.d7').click(); page.wait_for_function("location.hash==='#habit/a'")
    ck('Habits tab: tapping anywhere on the card opens the habit',page.locator('.chead .h1').inner_text()=='Move')
    go(page,'#today','.deck')
    hold=lambda id,ms,dx=0:page.evaluate("""([id,dx])=>{const t=document.querySelector('.deck [data-id="'+id+'"]').closest('.htile'),r=t.getBoundingClientRect(),o={bubbles:true,isPrimary:true,button:0,clientX:r.left+20,clientY:r.top+20};t.dispatchEvent(new PointerEvent('pointerdown',o));if(dx)t.dispatchEvent(new PointerEvent('pointermove',Object.assign({},o,{clientX:o.clientX+dx})));}""",[id,dx]) or page.clock.run_for(ms)
    was=page.evaluate("isDone('Nina',D.habits.Nina.c,todayK())")
    hold('c',300); page.evaluate("document.dispatchEvent(new PointerEvent('pointerup',{bubbles:true}))"); page.clock.run_for(400)
    ck('Today: a short press does not open the habit',page.evaluate("location.hash")=='#today')
    hold('c',600,30); ck('Today: moving the finger (a scroll) cancels the hold',page.evaluate("location.hash")=='#today')
    page.evaluate("document.dispatchEvent(new PointerEvent('pointerup',{bubbles:true}))")
    hold('c',600); page.wait_for_function("location.hash==='#habit/c'")
    ck('Today: press and hold a card opens that habit',page.locator('.chead .h1').inner_text()=='Stretch')
    ck('using the hold once also retires the hint',page.evaluate("localStorage.getItem('h3-hint-hold')")=='1')
    page.evaluate("document.querySelector('.top a.link').click()"); page.clock.run_for(100)
    ck('the tap that ends a hold lands on nothing: it does not press Back or tick anything',page.evaluate("location.hash")=='#habit/c' and page.evaluate("isDone('Nina',D.habits.Nina.c,todayK())")==was)
    page.clock.run_for(1000); page.evaluate("document.querySelector('.top a.link').click()"); page.wait_for_function("location.hash!=='#habit/c'")
    ck('and the next tap works as usual',True)
    go(page,'#today','.deck'); page.clock.run_for(1000)
    page.click('.deck [data-act=tog][data-id=c]'); ck('Today: a plain tap still ticks',page.evaluate("isDone('Nina',D.habits.Nina.c,todayK())")!=was)
    page.click('.deck [data-act=tog][data-id=c]')
    go(page,'#me','.jbx')
    # ---- The jewel box: every habit together ----
    page.click('.jbx'); page.wait_for_function("document.querySelector('.chall .h1')&&document.querySelector('.chall .h1').textContent==='The jewel box'")
    ck('The jewel box: title, total, the big charm and all ten compartments',page.locator('.chall .h1').inner_text()=='The jewel box' and page.locator('.chall .chcount').inner_text().strip().lower()=='15 charms' and page.locator('.chslide').count()==10 and page.locator('.chcell').count()==10)
    ck('The jewel box: counts add up across habits',page.evaluate("(()=>{const n={};charmAll('Nina').forEach(e=>{n[e.c]=(n[e.c]||0)+1;});return [...document.querySelectorAll('.chslide')].every(s=>+s.dataset.x===(n[s.dataset.c]||0));})()"))
    ck('The jewel box: opened from Me, the Me tab stays lit and Back goes to Me',page.locator('nav a.on').get_attribute('data-tab')=='me' and page.locator('.top a.link').first.get_attribute('href')=='#me')
    rows=page.locator('.bycard .byh'); ck('The jewel box: a row per habit with charms, most first, each 44px and a link',rows.count()==page.evaluate("Object.values(D.habits.Nina).filter(h=>charmEvents('Nina',h).length).length") and rows.first.get_attribute('href')=='#charms/a' and 'Move' in rows.first.inner_text() and page.evaluate("[...document.querySelectorAll('.byh')].every(r=>r.getBoundingClientRect().height>=44)"))
    rows.first.click(); page.wait_for_function("location.hash==='#charms/a'&&document.querySelector('.chall .h1')&&document.querySelector('.chall .h1').textContent==='Move'")
    ck('a habit opened from The jewel box goes back to it',page.locator('.chall .h1').inner_text()=='Move' and page.locator('.top a.link').first.get_attribute('href')=='#charms' and page.locator('.bycard').count()==0)
    go(page,'#today','.deck'); page.click('.chstrip.today'); page.wait_for_function("document.querySelector('.chall .h1')&&document.querySelector('.chall .h1').textContent==='The jewel box'")
    ck('The jewel box: opened from Today, Back goes to Today',page.locator('.top a.link').first.get_attribute('href')=='#today' and page.locator('nav a.on').get_attribute('data-tab')=='today')
    page.evaluate("D.habits.Kellye={k1:{id:'k1',name:'Yoga',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-09'}};D.log.Kellye={'2026-11-24':{k1:1},'2026-12-08':{k1:1}};location.hash='#person/Kellye'"); page.wait_for_timeout(400)
    ck('charms stay private: nothing of them on a friend\'s page',page.locator('.hg').count()==0 and page.locator('.chstrip').count()==0 and page.locator('.jbx').count()==0)
    # ---- See all ----
    for w in (360,390,430):
        cx,p2,er=open_(b,w)
        go(p2,'#charms/a','.chtray')
        def title_is(pg,s):
            pg.clock.run_for(900)
            try: pg.wait_for_function("s=>document.querySelector('.chhero .cht').textContent.startsWith(s)",arg=s,timeout=4000); return True
            except Exception: return False
        ck(f'{w} See all: ten compartments, the big one starts on the latest charm',p2.locator('.chcell').count()==10 and p2.locator('.chslide').count()==10 and p2.locator('.chhero .cht').inner_text().startswith('Clean slate'))
        ck(f'{w} the earned line is the cheeky one, with sparkles',p2.locator('.chhero .chs').inner_text()=='Done while the Moon was hiding' and 'lit' in p2.locator('.chhero').get_attribute('class'))
        ck(f'{w} the track opens centred on that charm, with snap points',p2.evaluate("(()=>{const t=document.querySelector('.chtrack'),i=[...t.children].findIndex(e=>e.dataset.c==='newmoon');return Math.abs(t.scrollLeft-i*150)<2&&getComputedStyle(t).scrollSnapType.startsWith('x')&&getComputedStyle(t.children[0]).scrollSnapAlign==='center';})()"))
        ck(f'{w} the centre charm is full size and its neighbours are smaller',p2.evaluate("(()=>{const t=document.querySelector('.chtrack'),i=[...t.children].findIndex(e=>e.dataset.c==='newmoon');const s=e=>new DOMMatrix(getComputedStyle(e).transform).a;return s(t.children[i])>.99&&s(t.children[i+1])<.6;})()"))
        p2.click('.chcell[data-id=m30]')
        ck(f'{w} tap a compartment: the track glides to a milestone not earned yet',title_is(p2,'Main character month') and p2.locator('.chhero .chs').inner_text()=='30 days in a row' and 'lit' not in p2.locator('.chhero').get_attribute('class') and p2.locator('.chcell.sel').get_attribute('data-id')=='m30' and p2.locator('.chcell[data-id=m30]').get_attribute('aria-pressed')=='true')
        p2.click('.chcell[data-id=back]')
        ck(f'{w} a charm earned three times shows its count',title_is(p2,'Back like she never left') and '3' in p2.locator('.chhero .cht .ct').inner_text() and '3' in p2.locator('.chcell[data-id=back] .ct').inner_text())
        p2.evaluate("charmStep(1)"); ck(f'{w} one step moves to the next charm',title_is(p2,'Flawless, actually'))
        p2.evaluate("document.querySelector('.chtrack').scrollLeft=4*150"); ck(f'{w} dragging the track updates the name, the line and the tray without a redraw',title_is(p2,'Home turf') and p2.locator('.chcell.sel').get_attribute('data-id')=='mine' and p2.evaluate("ui.charm.c")=='mine')
        p2.evaluate("window.__n=document.querySelector('.chtrack');charmStep(1)"); ck(f'{w} moving along the track never rebuilds the page',title_is(p2,"It's a thing now") and p2.evaluate("window.__n===document.querySelector('.chtrack')"))
        p2.evaluate("charmGo('back',true);charmStep(-1)"); p2.clock.run_for(600); ck(f'{w} the track stops at the first charm, no wrap',p2.locator('.chhero .cht').inner_text().startswith('Back like she never left'))
        p2.evaluate("render()"); p2.clock.run_for(300); ck(f'{w} a redraw keeps your place',p2.locator('.chhero .cht').inner_text().startswith('Back like she never left') and p2.evaluate("document.querySelector('.chtrack').scrollLeft")<2)
        p2.focus('.chtrack'); p2.keyboard.press('ArrowRight'); ck(f'{w} arrow keys move it too',title_is(p2,'Flawless, actually'))
        ck(f'{w} milestones are labelled with their number',p2.evaluate("[...document.querySelectorAll('.chcell i')].map(i=>i.textContent).join()")=='7,14,30,60,100')
        ck(f'{w} every compartment is a real button with a name, 44px or more',p2.evaluate("[...document.querySelectorAll('.chcell')].every(c=>c.tagName==='BUTTON'&&c.getAttribute('aria-label')&&c.getBoundingClientRect().height>=44&&c.getBoundingClientRect().width>=44)"))
        ck(f'{w} no sideways scroll, and the tray fits on the first screen',p2.evaluate("document.documentElement.scrollWidth")<=w and p2.evaluate("document.querySelector('.chtray').getBoundingClientRect().bottom+scrollY")<844)
        go(p2,'#charms/c','.chtray')
        p2.click('.chcell[data-id=fullmoon]'); ck(f'{w} not earned yet: the how-to line',title_is(p2,'No filter') and p2.locator('.chhero .chs').inner_text()=='Catch the next Full Moon. Lights on.' and 'how' in p2.locator('.chhero .chs').get_attribute('class'))
        p2.click('.chcell[data-id=back]'); ck(f'{w} the comeback charm stays a mystery until earned',title_is(p2,'Back like she never left') and p2.locator('.chhero .chs').inner_text()=='This one finds you')
        go(p2,'#charms','.chtray'); ck(f'{w} The jewel box: no sideways scroll',p2.evaluate("document.documentElement.scrollWidth")<=w)
        go(p2,'#me','.jbx'); ck(f'{w} Me: no sideways scroll',p2.evaluate("document.documentElement.scrollWidth")<=w)
        go(p2,'#habit/a','.chstrip'); ck(f'{w} habit page: no sideways scroll',p2.evaluate("document.documentElement.scrollWidth")<=w)
        ck(f'{w} no page errors',not er); cx.close()
    go(page,'#charms/e','.chtray'); ck('See all for a weekly habit: four compartments',page.locator('.chcell').count()==4)
    page.evaluate("ui.src='habits';render()"); ck('See all keeps the Habits tab lit when you came from Habits',page.locator('nav a.on').get_attribute('data-tab')=='habits')
    page.evaluate("ui.src='today';render()"); ck('and the Today tab when you came from Today',page.locator('nav a.on').get_attribute('data-tab')=='today')
    go(page,'#charms/zzz','.body'); ck('See all for a habit that is not yours says so','That habit is not here.' in page.inner_text('#app'))
    # ---- your moon falls back to the Sun sign ----
    cx,p3,er=open_(b,big3={'sun':'Libra','moon':'','rising':''})
    ck('no Moon sign: your moon uses the Sun sign',p3.evaluate("charmSign('Nina')")=='Libra' and all(p3.evaluate(f"moonSign('{k}')")=='Libra' for k in p3.evaluate("charmEvents('Nina',D.habits.Nina.a).filter(e=>e.c==='mine').map(e=>e.k)")))
    cx.close()
    cx,p3,er=open_(b,big3={'sun':'','moon':'','rising':''})
    go(p3,'#charms/a','.chtray'); ck('no signs at all: the charm is left out, nothing breaks',p3.evaluate("charmSign('Nina')") is None and p3.locator('.chcell').count()==9 and not er)
    cx.close()
    # ---- Today: the hint, the small charm, the reveal ----
    go(page,'#today','.deck')
    hint=page.evaluate("[...document.querySelectorAll('.deck .htile')].filter(t=>t.querySelector('.hwh')).map(t=>t.querySelector('.name').textContent)")
    ck('"Charm tomorrow" only on the habit that is a day away, with its gold dot',hint==['Walk'] and page.locator('.htile .hdot').count()==1 and page.locator('.htile .hwh').inner_text()=='Charm tomorrow')
    ck('nothing has popped up on its own',page.locator('.chrev').count()==0 and page.locator('.chpop').count()==0)
    page.click('[data-act=tog][data-id=j]'); page.wait_for_selector('.chpop')
    ck('a comeback earned on Today floats up from its card, no pop-up',page.locator('.chpop').count()==1 and page.locator('.chrev').count()==0 and 'Back like she never left' in page.locator('.chpop .sr').inner_text())
    page.clock.run_for(2500); ck('and it clears itself',page.locator('.chpop').count()==0)
    page.click('[data-act=tog][data-id=f]'); page.wait_for_selector('.chrev')
    rt=page.locator('.chrev')
    ck('day 7: the reveal card',rt.locator('.chlab').inner_text().lower()=='7 days in a row' and rt.locator('.cht').inner_text()=="It's a thing now" and rt.locator('.chs').inner_text()==rv['7'][0] and rt.locator('.pill').inner_text().strip().lower()=='lock it in')
    ck('the reveal is a dialog and focus moves into it',rt.get_attribute('role')=='dialog' and page.evaluate("document.activeElement&&document.activeElement.classList.contains('chrev')"))
    ck('the hint on a done card is light enough to read on teal',page.evaluate("getComputedStyle(document.querySelector('.htile.full .hwh')).color")=='rgb(255, 243, 208)')
    ck('the reveal does not animate again on a redraw',page.evaluate("render();document.querySelector('.chrev').classList.contains('in')") is False)
    page.click('.chrev .pill')
    st=json.loads(page.evaluate("localStorage.getItem('h3-charms:Nina')"))
    ck('Lock it in closes it and remembers, on this phone only',page.locator('.chrev').count()==0 and st['seen']['f']==[7] and st['rot']['7']==1 and not any('charm' in k for k in page.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('h3c-'))")))
    page.click('[data-act=tog][data-id=f]'); page.click('[data-act=tog][data-id=f]'); page.clock.run_for(300)
    ck('undo and redo does not show it twice',page.locator('.chrev').count()==0)
    page.click('[data-act=tog][data-id=g]'); page.wait_for_selector('.chrev')
    ck('the next 7 day reveal uses the next line',page.locator('.chrev .chs').inner_text()==rv['7'][1])
    page.keyboard.press('Escape'); ck('Escape closes it too',page.locator('.chrev').count()==0)
    ck('ticking the long habit earns nothing new and shows nothing',page.evaluate("(()=>{document.querySelector('[data-act=tog][data-id=a]').click();return document.querySelectorAll('.chrev').length;})()")==0)
    ck('no page errors',not errs); ctx.close()
    # ---- dark mode and Reduce Motion ----
    ctx,page,errs=open_(b,scheme='dark',motion='reduce')
    go(page,'#charms/a','.chtray'); ck('dark: an earned gold setting and a soft empty one',page.evaluate("getComputedStyle(document.querySelector('.chcell .chm.off .bz, .chcell .chm.off .pl, .chcell .chm.off .m')).fill")=='rgb(46, 42, 76)')
    go(page,'#today','.deck'); page.click('[data-act=tog][data-id=j]'); page.wait_for_selector('.chpop')
    ck('Reduce Motion: the small charm shows without moving',page.evaluate("getComputedStyle(document.querySelector('.chpop')).animationName")=='none')
    page.click('[data-act=tog][data-id=f]'); page.wait_for_selector('.chrev'); ck('Reduce Motion: the reveal does not animate',page.evaluate("getComputedStyle(document.querySelector('.chrev')).animationName")=='none')
    ck('dark: no page errors',not errs); ctx.close()
    b.close()
print(f't_charms.py: {checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
