"""Polish (Dec 12 2026, index.html): teal done color in the habit calendar and day picker, Pause and Archive as text links
with the short archive confirm, and the optional photo picker on setup step 1. Clock pinned, no network."""
import os, json, datetime, tempfile
from playwright.sync_api import sync_playwright
from PIL import Image
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
tmp=tempfile.mkdtemp(); img=os.path.join(tmp,'a.jpg'); Image.new('RGB',(900,900),(40,160,140)).save(img)
H={'w':{'id':'w','name':'Water','type':'yesno','days':[1,1,1,1,1,0,0],'shared':True,'created':1,'createdDay':'2026-12-01'}}
LOG={'2026-12-10':{'w':1},'2026-12-09':{'w':1}}
def ctx(b,w,prof):
    p=b.new_context(viewport={'width':w,'height':850}).new_page()
    p.clock.install(time=datetime.datetime(2026,12,12,10,0,0))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(f"localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',{json.dumps(json.dumps(prof))});localStorage.setItem('h3c-habits-Nina',{json.dumps(json.dumps(H))});localStorage.setItem('h3c-log-Nina',{json.dumps(json.dumps(LOG))});")
    return p
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        p=ctx(b,w,{'setup':True}); errs=[]; p.on('pageerror',lambda e: errs.append(str(e)))
        p.goto('file://'+os.path.abspath(APP)+'#habit/w'); p.wait_for_selector('.heat')
        done=p.evaluate("getComputedStyle(document.querySelector('.heat div[aria-label^=\"Done\"]')).backgroundColor")
        ck(f'{w} calendar done days are teal',done=='rgb(143, 211, 199)',done)
        ck(f'{w} legend dot is teal',p.evaluate("[...document.querySelectorAll('.small span')].some(s=>s.textContent.includes('Done')&&getComputedStyle(s.querySelector('i')).backgroundColor==='rgb(143, 211, 199)')"))
        pz=p.locator('[data-act=pause]')
        ck(f'{w} Pause is a text link',pz.get_attribute('class')=='link')
        p.goto('file://'+os.path.abspath(APP)+'#edit/w'); p.wait_for_selector('.days')
        on=p.evaluate("getComputedStyle(document.querySelector('.days button.on')).borderColor")
        ck(f'{w} day picker on is teal',on=='rgb(124, 203, 190)',on)
        a=p.locator('[data-act=askarch]')
        ck(f'{w} Archive is a text link with no explainer line',a.get_attribute('class')=='link' and 'Archiving takes' not in p.locator('#app').inner_text())
        a.click(); p.wait_for_selector('[data-act=archive]')
        ck(f'{w} short archive confirm','Archive Water?' in p.locator('#app').inner_text() and 'Your streak stays saved, no hard feelings.' in p.locator('#app').inner_text())
        ck(f'{w} no boxed buttons left',p.evaluate("document.querySelectorAll('.pill.out').length")==0)
        ck(f'{w} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        # setup step 1
        p2=ctx(b,w,{}); e2=[]; p2.on('pageerror',lambda e: e2.append(str(e)))
        p2.goto('file://'+os.path.abspath(APP)+'#setup'); p2.wait_for_selector('#sn')
        ck(f'{w} step 1 has the photo circle and Add a photo','Add a photo' in p2.locator('.supic').text_content() and p2.locator('.supic label.phbig[for=pf]').count()==1)
        ck(f'{w} step 1 offers Skip the photo before a photo','skip the photo' in p2.locator('#app').text_content().lower())
        p2.set_input_files('#pf',img); p2.wait_for_selector('.supic .phbig img')
        ck(f'{w} after a photo: Change photo, no Skip, no no-photo line','Change photo' in p2.locator('.supic').text_content() and 'skip the photo' not in p2.locator('#app').text_content().lower() and 'No photo yet' not in p2.locator('#app').inner_text())
        ph=json.loads(p2.evaluate("localStorage.getItem('h3c-photo-Nina')") or 'null')
        ck(f'{w} photo saved the same way as on Me',ph and ph.get('d','').startswith('data:image/jpeg'))
        ck(f'{w} no page errors',not errs and not e2,errs+e2)
        p.context.close(); p2.context.close()
    print(f'{checks} checks, {fails} failed')
