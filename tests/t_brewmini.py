"""Brew collapse (Dec 2026, index.html): once answered, the brew card is one slim row (label, four dots, Edit, one line of the answer).
Tap opens the full card, Hide folds it, Edit opens the box, Save folds it. Unanswered stays full. Clock pinned Nov 10 2026, no network."""
import os, json
from datetime import datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=''):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,str(detail)[:300])
LONG='A very long answer about a morning run and a slow coffee and a quiet walk with the dog around the whole block twice'
def seed(page,mine):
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
        ck(f'{w} no sideways scroll',pa.evaluate("document.documentElement.scrollWidth<=window.innerWidth"))
        pa.click('.brewmini .bmans'); pa.wait_for_timeout(200)
        ck(f'{w} tap opens the full card with the question',pa.locator('.brewmini').count()==0 and pa.evaluate(H)>100 and pa.evaluate(H)<=220 and 'A very long' in pa.inner_text('.brewcard') and pa.locator('.brewopen .con .n').count()==4 and pa.locator('.brewopen .skytag').count()==0 and 'hide' in pa.inner_text('.brewcard').lower())
        pa.click('.brewcard [data-act=brewfull]'); pa.wait_for_timeout(200)
        ck(f'{w} Hide folds it again',pa.locator('.brewmini').count()==1)
        pa.click('.brewmini [data-act=brewopen]'); pa.wait_for_selector('#bi')
        ck(f'{w} Edit opens the box with the answer',pa.input_value('#bi').startswith('A very long'))
        pa.click('[data-act=brewclose]'); pa.wait_for_timeout(100); pa.click('.brewmini [data-act=brewopen]'); pa.wait_for_selector('#bi')
        pa.fill('#bi','Short new answer'); pa.click('[data-act=brewsave]'); pa.wait_for_timeout(400)
        ck(f'{w} Save folds it and shows the new answer',pa.locator('.brewmini').count()==1 and 'Short new answer' not in pa.inner_text('.bmans'))
        pa.click('.brewmini [data-act=brewopen]'); pa.wait_for_selector('#bi'); pa.click('[data-act=brewclose]'); pa.wait_for_timeout(200)
        ck(f'{w} Cancel folds it',pa.locator('.brewmini').count()==1)
        ck(f'{w} no page errors',not errs,errs)
print(f'{checks} checks, {fails} failed')
