"""Vibe check (Dec 12 2026, index.html): the Coven bubbles, composer, Tea posts, friend sheet, Twin it, Undo, your own
sheet, Clear, the Today dots and the settings switch. Clock pinned to Sat Dec 12 2026 9:30am, no network."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
SHOTS=os.environ.get('VIBE_SHOTS')
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
H={'a':{'id':'a','name':'Move','type':'yesno','days':[1]*7,'shared':True,'created':1,'createdDay':'2026-12-01','preset':'move'}}
def ms(d,h,m): return int(datetime.datetime(2026,12,d,h,m).timestamp()*1000)
def vib(i,t,at,**kw): return {'l':[dict(id=i,t=t,c='chaos',n=at,at=at,**kw)]}
INIT="localStorage.setItem('h3-whoami','Nina');if(!localStorage.getItem('seeded')){localStorage.setItem('seeded','1');"
for p in ['Nina','Kellye','Lauren','Carolina']: INIT+=f"localStorage.setItem('h3c-prof-{p}','{{\"setup\":true}}');"
INIT+=f"localStorage.setItem('h3c-habits-Nina',JSON.stringify({json.dumps(H)}));localStorage.setItem('h3-b3hint:Nina',String(Date.now()));"
for p,v in [('Kellye',vib('k1','one iced coffee from greatness',ms(12,8,40))),('Lauren',vib('l1','one text away from a bad idea',ms(11,20,0))),('Carolina',vib('c1','horizontal',ms(11,8,0)))]:
    INIT+=f"localStorage.setItem('h3c-vibe-{p}',JSON.stringify({json.dumps(v)}));"
INIT+="}"
def get(page,k): return json.loads(page.evaluate(f"localStorage.getItem('{k}')") or 'null')
def mine(page): return (get(page,'h3c-vibe-Nina') or {}).get('l',[])
def shot(page,w,n):
    if SHOTS and w==390: page.wait_for_timeout(450); page.screenshot(path=os.path.join(SHOTS,n+'.png'))
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx=b.new_context(viewport={'width':w,'height':800},device_scale_factor=2 if SHOTS else 1); page=ctx.new_page()
        page.clock.install(time=datetime.datetime(2026,12,12,9,30))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(INIT)
        errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
        url='file://'+os.path.abspath(APP)
        wide=lambda: page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.goto(url+'#today'); page.wait_for_selector('.habit')
        ck(f'{w} Today dots only on friends with a live vibe',page.locator('.strip .vdot').count()==2)
        ck(f'{w} Today has no bubbles',page.locator('.viberow').count()==0)
        shot(page,w,'1-today')
        page.click('.strip .av[data-p=Kellye]')
        ck(f'{w} tapping a dotted circle opens her vibe',page.locator('#vibesheet .vsay').inner_text()=='Kellye is one iced coffee from greatness.' and page.url.endswith('#today'))
        page.click('#vibesheet .scrim',position={'x':5,'y':5})
        ck(f'{w} tapping outside closes it',page.locator('#vibesheet').count()==0)
        page.goto(url+'#coven'); page.wait_for_selector('.viberow')
        row=page.locator('.viberow').inner_text()
        ck(f'{w} row asks you, shows live vibes, drops the expired one','Nina is…\xa0?' in row and 'bad idea' in row and 'horizontal' not in row,row)
        ck(f'{w} row sits above the sub-nav',page.evaluate("document.querySelector('.viberow').nextElementSibling.classList.contains('seg')"))
        ck(f'{w} row fits the screen',wide())
        shot(page,w,'2-coven')
        ck(f'{w} the time stamp lines up under the words, not the avatar',page.evaluate("(()=>{const f=document.querySelector('.feed[data-key^=\\'vb:\\']');return Math.abs(f.querySelector('.fts').getBoundingClientRect().left-f.querySelector('.vq').getBoundingClientRect().left)<1.5})()"))
        ck(f'{w} The Tea has a vibe post per live or recent vibe',page.locator('.feed[data-key^="vb:"]').count()==3)
        pool=page.evaluate("VIBES.map(c=>c[2])")
        ck(f'{w} each tab holds 255 to 270 lines, none twice, none over 40',[len(p) for p in pool]==[263,269,270,270] and len({x.lower() for p in pool for x in p})==1072 and all(len(x)<=40 for p in pool for x in p))
        dy=page.evaluate("Array.from({length:101},(_,n)=>VIBES.map(c=>vibeLines(c,n)))")
        ok=all(17<=len(a)<=18 and len(set(a))==len(a) for r in dy for a in r) and all(8<=k<=9 and dy[n+1][c][k:]==dy[n][c][:len(dy[n+1][c])-k] and not set(dy[n+1][c][:k])&set(dy[n][c]) for n in range(100) for c in range(4) for k in [len(set(dy[n+1][c])-set(dy[n][c]))])
        ck(f'{w} half the lines are new each day, shown first',ok)
        runs=lambda x,c:[n for n in range(5,35) if x in dy[n][c]]
        ck(f'{w} each line shows two days in every 30, so it rests four weeks',all(len(runs(x,c))==2 and all((x in dy[n][c])==(x in dy[n+30][c]) for n in range(71)) for c in range(4) for x in pool[c]))
        ck(f'{w} the swap happens at midnight on her own date',page.evaluate("[[11,21,23,59],[11,22,0,0],[11,22,23,59],[11,23,0,0]].map(([m,d,h,i])=>vibeDay(new Date(2026,m,d,h,i)))")==[5,6,6,7] and page.evaluate("[13,14,15].map(d=>vibeDay(new Date(2027,2,d,12)))")==[87,88,89])
        # composer
        page.click('.viberow [data-p=Nina]')
        ck(f'{w} composer opens with Cozy and 6 stickers, post dimmed',page.locator('.vtabs button.on').inner_text().lower()=='cozy' and page.locator('.vline').count()==6 and page.locator('[data-act=vibepost]').is_disabled())
        seen=[]
        for i in range(3):
            seen+=page.locator('.vline').all_inner_texts(); page.click('[data-act=vibeshuf]')
        full=page.evaluate("vibeLines(VIBES[0],vibeDay())")
        ck(f'{w} Shuffle shows every line of the day before repeating',seen==full and len(seen) in (17,18) and page.locator('.vline').all_inner_texts()==seen[:6],seen)
        top=lambda: page.evaluate("document.querySelector('.vfill').getBoundingClientRect().top+','+document.querySelector('.vbs').offsetHeight")
        still=top()
        page.click('.vline >> nth=1')
        ck(f'{w} a picked sticker moves into the sentence',page.locator('.vfill.stuck').count()==1 and page.locator('.vline.on[aria-pressed=true]').count()==1)
        ck(f'{w} the sticker flies and nothing else moves',page.evaluate("document.getAnimations().some(a=>a.id==='vfly')") and top()==still,(still,top()))
        page.click('.vline.on')
        ck(f'{w} tapping the empty spot puts it back',page.locator('.vline.on').count()==0 and page.locator('[data-act=vibepost]').is_disabled())
        page.emulate_media(reduced_motion='reduce'); page.click('.vline >> nth=2')
        ck(f'{w} Reduce Motion: no flight',page.locator('.vfill.stuck').count()==1 and not page.evaluate("document.getAnimations().some(a=>a.id==='vfly')"))
        page.click('.vline.on'); page.emulate_media(reduced_motion='no-preference')
        ck(f'{w} sheet has no sideways scroll',page.evaluate("(()=>{const e=document.querySelector('.vbs');return e.scrollWidth<=e.clientWidth})()"))
        page.click('[data-act=vibecat][data-id=chaos]'); pick=page.locator('.vline').first.inner_text(); page.click('.vline >> nth=0')
        ck(f'{w} a line fills the sentence',' '.join(page.locator('.vfill').inner_text().split())==f'Nina is {pick}.' and not page.locator('[data-act=vibepost]').is_disabled())
        shot(page,w,'3-compose')
        page.click('#vibe-in'); page.keyboard.type('napping with intent')
        ck(f'{w} typing fills the sentence, hides the lines, counts',' '.join(page.locator('.vfill').inner_text().split())=='Nina is napping with intent.' and page.locator('.vpick').is_hidden() and page.locator('.vcount').inner_text()=='19/40')
        ck(f'{w} the box keeps focus',page.evaluate("document.activeElement.id")=='vibe-in')
        page.click('[data-act=vibepost]')
        ck(f'{w} posting saves it and closes',len(mine(page))==1 and mine(page)[0]['t']=='napping with intent' and page.locator('#vibesheet').count()==0,mine(page))
        first=mine(page)[0]['id']
        ck(f'{w} bubble and Tea post show it','napping with intent' in page.locator('.viberow').inner_text() and page.locator(f'.feed[data-key="vb:Nina:{first}"]').count()==1)
        # quiet edit
        page.click('.viberow [data-p=Nina]')
        ck(f'{w} your bubble now opens your own vibe',page.locator('#vibesheet .vring').count()==1 and 'hours left of this behavior.' in page.locator('#vibesheet').inner_text())
        page.click('[data-act=vibenew]'); page.click('#vibe-in'); page.keyboard.type('awake, allegedly'); page.click('[data-act=vibepost]')
        ck(f'{w} a quick change replaces the post',len(mine(page))==1 and mine(page)[0]['id']==first and mine(page)[0]['t']=='awake, allegedly',mine(page))
        # friend sheet, reaction, reply
        page.click('.viberow [data-p=Kellye]')
        page.click('#vibesheet [data-act=rx][data-k=heart]')
        ck(f'{w} heart from the sheet counts',page.locator('#vibesheet [data-k=heart]').inner_text().strip()=='♡ 1')
        page.click('#vibe-reply'); page.keyboard.type('get it'); page.keyboard.press('Enter')
        c=get(page,'h3c-cmt-Nina')
        ck(f'{w} reply saves as a comment on her post',c['vb:Kellye:k1'][0]['t']=='get it' and c['vb:Kellye:k1'][0]['o']=='Kellye' and page.locator('#vibesheet .vsaid').count()==1,c)
        shot(page,w,'4-friend')
        ck(f'{w} sheet fits the screen',wide())
        # twin and undo
        page.click('[data-act=vibetwin]')
        txt=page.locator('#vibesheet').inner_text()
        ck(f'{w} twin moment','Kellye and Nina are one iced coffee from greatness.' in txt and 'Same brain, two hotties.' in txt and mine(page)[-1].get('tw')=='Kellye',txt)
        shot(page,w,'5-twinned')
        page.click('[data-act=vibeundo]')
        ck(f'{w} Undo puts your old vibe back',[e['t'] for e in mine(page)]==['awake, allegedly'] and 'tw' not in mine(page)[-1],mine(page))
        page.click('[data-act=vibetwin]'); page.click('#vibesheet .scrim',position={'x':5,'y':5})
        ck(f'{w} twins fuse into one bubble',page.locator('.viberow .vtwin').count()==1 and 'twins' in page.locator('.vtag').inner_text() and wide())
        shot(page,w,'6-twins')
        page.click('.viberow [data-p=Kellye]')
        ck(f'{w} no Twin it once you match',page.locator('[data-act=vibetwin]').count()==0)
        page.click('#vibesheet .vhopb[data-p=Nina]')
        shot(page,w,'7-mine')
        page.click('[data-act=vibeclear]')
        ck(f'{w} Clear removes the bubble and its post',mine(page)[-1].get('x')==1 and 'Nina is…\xa0?' in page.locator('.viberow').inner_text() and page.locator(f'.feed[data-key="vb:Nina:{mine(page)[-1]["id"]}"]').count()==0,mine(page))
        page.goto(url+'#coven/standings') if False else page.goto(url+'#standings'); page.wait_for_selector('.viberow')
        ck(f'{w} the row stays on Standings',page.locator('.viberow').count()==1)
        # midnight: your bubble asks again, a friend's stays until 24 hours
        page.goto(url+'#coven'); page.wait_for_selector('.viberow'); page.click('.viberow [data-p=Nina]'); page.click('.vline >> nth=0'); page.click('[data-act=vibepost]')
        page.clock.set_system_time(datetime.datetime(2026,12,13,0,5)); page.goto(url+'#photos'); page.wait_for_selector('.viberow')
        r=page.locator('.viberow').inner_text()
        ck(f'{w} after midnight your bubble asks again, a friend keeps hers','Nina is…\xa0?' in r and 'greatness' in r,r)
        page.goto(url+'#me/settings'); page.wait_for_selector('.vsw')
        ck(f'{w} switch starts on',page.locator('.vsw').get_attribute('aria-checked')=='true')
        page.click('.vsw')
        ck(f'{w} switch turns off and stays',page.locator('.vsw').get_attribute('aria-checked')=='false' and get(page,'h3c-notifpref-Nina')=={'vibe':False})
        shot(page,w,'8-settings')
        ck(f'{w} no page errors',not errs,errs)
        ctx.close()
    b.close()
print(f'{checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
