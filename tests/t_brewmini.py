"""Brew collapse (Dec 2026, index.html): once answered, the brew card is one slim row (label, four dots, Edit, one line of the answer).
Tap opens the full card, Hide folds it, Edit opens the box, Save folds it. Unanswered stays full. Clock pinned Nov 10 2026, no network."""
import os, json
from datetime import datetime
from playwright.sync_api import sync_playwright
from brewseed import BREW_SEED
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=''):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,str(detail)[:300])
LONG='A very long answer about a morning run and a slow coffee and a quiet walk with the dog around the whole block twice'
def seed(page,mine):
    page.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    page.add_init_script("""localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));
      localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:{id:'a',name:'Move',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'move'}}));""")
    if mine: page.add_init_script("localStorage.setItem('h3c-qa-Nina',%s);"%json.dumps(json.dumps({'2026-11-10':{'t':LONG,'at':1}})))
H="(()=>{const e=document.querySelector('.brewcard');return e?Math.round(e.getBoundingClientRect().height):0})()"
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        pages={}
        for mine in (False,True):
            page=b.new_context(viewport={'width':w,'height':800}).new_page()
            page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            page.clock.install(time=datetime(2026,11,10,12,0,0)); seed(page,mine)
            errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
            page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.strip'); page.wait_for_timeout(300)
            pages[mine]=(page,errs)
        pu,_=pages[False]; pa,errs=pages[True]
        ck(f'{w} unanswered stays full with Spill it',pu.locator('.brewcard:not(.brewmini)').count()==1 and 'spill it' in pu.inner_text('.brewcard').lower())
        ck(f'{w} unanswered card is not tall',pu.evaluate(H)<=230,pu.evaluate(H))
        ck(f'{w} answered card is the slim row',pa.locator('.brewcard.brewmini').count()==1)
        ck(f'{w} slim row is short (two lines at most)',pa.evaluate(H)<=110,pa.evaluate(H))
        ck(f'{w} slim row shows at most two lines of the question, not the answer',pa.evaluate("(()=>{const e=document.querySelector('.bmans');return e.textContent.length>10&&!e.textContent.startsWith('A very long')&&e.getBoundingClientRect().height<=48})()"))
        ck(f'{w} slim row question is in the serif',pa.evaluate("/Serif|Georgia/i.test(getComputedStyle(document.querySelector('.bmans')).fontFamily)"))
        ck(f'{w} no sideways scroll',pa.evaluate("document.documentElement.scrollWidth<=window.innerWidth"))
        pa.click('.brewmini .bmans'); pa.wait_for_selector('#brewsheet'); pa.wait_for_timeout(200)
        sh=pa.inner_text('#brewsheet')
        ck(f'{w} tap opens the pop-out with the question and her answer',pa.locator('.brewmini').count()==1 and 'A very long' in sh and 'Not yet' in sh,sh)
        ck(f'{w} pop-out has stars and four dots, no sky line',pa.locator('#brewsheet .skytag').count()==0 and pa.locator('#brewsheet .brewstar').count()>3 and pa.locator('#brewsheet .con .n').count()==4)
        ck(f'{w} unanswered card has no sky line',pu.locator('.brewcard .skytag').count()==0)
        VIS="(sel=>[...document.querySelectorAll(sel)].filter(e=>getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0).length)"
        ck(f'{w} slim row stars can be seen, not just in the page',pa.evaluate(VIS+"('.brewmini .brewstar')")>3,pa.evaluate(VIS+"('.brewmini .brewstar')"))
        ck(f'{w} full card stars can be seen (Dec 16, option C)',pu.evaluate(VIS+"('.brewcard .brewstar')")>3,pu.evaluate(VIS+"('.brewcard .brewstar')"))
        ck(f'{w} full card has no moon (the sky card has it)',pu.evaluate(VIS+"('.brewcard .brewmoon')")==0)
        ck(f'{w} brew card has the night gradient, not flat',all('radial-gradient' in q.evaluate("getComputedStyle(document.querySelector('.brewcard')).backgroundImage") for q in (pu,pa)))
        ck(f'{w} no brew star sits on the question line ends',pu.evaluate("document.querySelectorAll('.brewcard .brewstar.nt1,.brewcard .brewstar.nt2').length")==2 and pu.evaluate("getComputedStyle(document.querySelector('.brewcard .brewstar.nt1')).top")!='40%')
        ck(f'{w} pop-out fits the screen and does not scroll sideways',pa.evaluate("(()=>{const r=document.querySelector('#brewsheet .bs').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight&&document.documentElement.scrollWidth<=innerWidth})()"))
        pa.keyboard.press('Escape'); pa.wait_for_timeout(200)
        ck(f'{w} Escape closes the pop-out',pa.locator('#brewsheet').count()==0)
        pa.click('.brewmini .bmans'); pa.wait_for_selector('#brewsheet'); pa.mouse.click(5,5); pa.wait_for_timeout(200)
        ck(f'{w} tapping outside closes the pop-out',pa.locator('#brewsheet').count()==0)
        pa.click('.brewmini .bmans'); pa.wait_for_selector('#brewsheet'); pa.click('#brewsheet [data-act=brewopen]'); pa.wait_for_selector('#bi')
        ck(f'{w} Edit mine opens the box with the answer',pa.locator('#brewsheet').count()==0 and pa.input_value('#bi').startswith('A very long'))
        pa.fill('#bi','Short new answer'); pa.click('[data-act=brewsave]'); pa.wait_for_timeout(400)
        ck(f'{w} Save folds it and shows the new answer',pa.locator('.brewmini').count()==1 and 'Short new answer' not in pa.inner_text('.bmans'))
        pa.click('.brewmini .bmans'); pa.wait_for_selector('#brewsheet'); pa.click('#brewsheet [data-act=brewopen]'); pa.wait_for_selector('#bi'); pa.click('[data-act=brewclose]'); pa.wait_for_timeout(200)
        ck(f'{w} Cancel folds it',pa.locator('.brewmini').count()==1)
        ck(f'{w} no page errors',not errs,errs)
print(f'{checks} checks, {fails} failed')
