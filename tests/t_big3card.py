"""Big 3 ask on the Today sky card (Dec 2026, index.html): while her Sun, Moon and Rising are empty, the sky card carries one
pill (#b3ask) with the approved words "Tell us your signs", three empty sign slots and a plus. Any tap on it opens the Big 3
editor on her profile. It goes away once any of the three is set. The old standalone card is gone.
Clock pinned to Nov 13 2026, Firebase blocked. Never touches the real database."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
def new(b,w,prof,extra=''):
    ctx=b.new_context(viewport={'width':w,'height':800})
    page=ctx.new_page(); page.clock.install(time=datetime.datetime(2026,11,13,12,0,0))
    page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    page.add_init_script(f"localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({json.dumps(prof)}));{extra}")
    errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    return ctx,page,errs
def load(page,h='#today'):
    page.goto('file://'+os.path.abspath(APP)+h); page.reload(); page.wait_for_selector('nav'); page.wait_for_timeout(300)
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx,page,errs=new(b,w,{'setup':True})
        load(page)
        ask=page.locator('#b3ask')
        ck(f'{w} ask shows with no Big 3',ask.count()==1)
        ck(f'{w} it sits inside the sky card',page.locator('.tc #b3ask').count()==1)
        ck(f'{w} the old standalone card is gone',page.locator('#b3hint').count()==0)
        ck(f'{w} visible words are the approved ones',ask.text_content().replace('\u263f','').replace('+','').strip().lower().startswith('tell us your signs'),ask.text_content())
        ck(f'{w} screen reader label is Add your Big 3',ask.get_attribute('aria-label')=='Add your Big 3')
        ck(f'{w} three slots',page.locator('#b3ask .b3dots i').count()==3)
        ck(f'{w} words are all caps',page.evaluate("getComputedStyle(document.querySelector('#b3ask .b3k')).textTransform")=='uppercase')
        ck(f'{w} words come before the slots',page.evaluate("(()=>{const k=document.querySelector('#b3ask .b3k').getBoundingClientRect(),d=document.querySelector('#b3ask .b3dots').getBoundingClientRect();return k.left<d.left})()"))
        bx=ask.bounding_box()
        ck(f'{w} tap target is at least 44px tall',bx and bx['height']>=44,bx)
        ck(f'{w} fits inside the card',page.evaluate("(()=>{const a=document.querySelector('#b3ask').getBoundingClientRect(),c=document.querySelector('.tc').getBoundingClientRect();return a.left>=c.left&&a.right<=c.right})()"))
        ck(f'{w} birth details card does not show at the same time',page.locator('#birthhint').count()==0)
        ck(f'{w} no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} Read your sky is still the only underlined link in the card',page.locator('.tc a.tlink').count()==1)
        # every part of the pill opens the editor
        for part in ('#b3ask','#b3ask .b3k','#b3ask .b3dots i:nth-child(2)','#b3ask .b3plus'):
            load(page)
            page.locator(part).first.click(); page.wait_for_timeout(400)
            ck(f'{w} tapping {part} opens her profile',page.evaluate("location.hash")=='#me',page.evaluate("location.hash"))
            ck(f'{w} {part}: the Sun field is open and focused',page.locator('#b-sun').count()==1 and page.evaluate("document.activeElement&&document.activeElement.id")=='b-sun')
        ck(f'{w} no page errors',not errs,errs)
        ctx.close()
    for prof,label in (({'setup':True,'big3':{'sun':'Leo'}},'Sun'),({'setup':True,'big3':{'moon':'Aries'}},'Moon'),({'setup':True,'big3':{'rising':'Virgo'}},'Rising')):
        ctx,page,errs=new(b,390,prof)
        load(page)
        ck(f'ask gone once {label} is set',page.locator('#b3ask').count()==0)
        ck(f'sky card still shows with {label} set',page.locator('.tc').count()==1 and page.locator('.tc a.tlink').count()==1)
        ctx.close()
print(f't_big3card.py: {checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
