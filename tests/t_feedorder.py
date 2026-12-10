"""The Tea order (Dec 2026, index.html): within one day, posts with a real time sort newest first and sit above
older posts that only have a day, so a read shared at 11:44 is not buried under an earlier habit post.
Clock pinned to Nov 13 2026 3:42pm, no network."""
import os, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0
def ck(name,ok,detail=None):
    global fails
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED="""
localStorage.setItem('h3-whoami','Nina');
localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));
localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:{id:'a',name:'OOTD',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'ootd'}}));
localStorage.setItem('h3c-log-Nina',JSON.stringify({'2026-11-13':{a:1}}));
localStorage.setItem('h3c-shr-Nina',JSON.stringify([{id:'r1',u:'https://example.com/book',l:'Book read',at:'2026-11-13T19:30:00.000Z'}]));
"""
# Dec 9 2026: the case Nina hit. OOTD ticked at 3:30pm, photo added at 3:31pm. The photo must sit on top and show its time.
import json
PIC_AT=int(datetime.datetime(2026,11,13,15,31,0).timestamp()*1000)
TICK_AT=int(datetime.datetime(2026,11,13,15,30,0).timestamp()*1000)
SEED2=SEED+"""
localStorage.setItem('h3c-ts-Nina',JSON.stringify({'2026-11-13':{a:%d}}));
localStorage.setItem('h3c-pic-Nina',JSON.stringify({p1:{day:'2026-11-13',hid:'a',cap:'',at:%d,sh:true}}));
""" % (TICK_AT,PIC_AT)
with sync_playwright() as pw:
    b=pw.chromium.launch(); n=0
    for w in (360,390,430):
        n+=1
        page=b.new_context(viewport={'width':w,'height':800}).new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED)
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(500)
        t=page.evaluate("[...document.querySelectorAll('.feed')].map(e=>e.innerText)")
        i_read=next((i for i,x in enumerate(t) if 'shared a read' in x),-1)
        i_ootd=next((i for i,x in enumerate(t) if 'OOTD' in x),-1)
        ck(f'{w} both posts present',i_read>=0 and i_ootd>=0,t)
        ck(f'{w} timed read sits above the day-only habit post',0<=i_read<i_ootd,t)
    m=0
    for w in (360,390,430):
        page=b.new_context(viewport={'width':w,'height':800}).new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED2)
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(500)
        t=page.evaluate("[...document.querySelectorAll('.feed')].map(e=>e.innerText)")
        i_pic=next((i for i,x in enumerate(t) if 'added a photo' in x),-1)
        i_ootd=next((i for i,x in enumerate(t) if 'OOTD' in x and 'added a photo' not in x),-1)
        ck(f'{w} photo present',i_pic>=0,t); m+=1
        ck(f'{w} newer photo sits above the earlier OOTD tick',0<=i_pic<i_ootd,t); m+=1
        ck(f'{w} photo shows its time',i_pic>=0 and '3:31' in t[i_pic],t[i_pic] if i_pic>=0 else t); m+=1
    print(f'{n*2+m} checks, {fails} failed')
