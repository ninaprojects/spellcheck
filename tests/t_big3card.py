"""One ask in the Today sky card (Dec 2026, index.html): while there is no birth date, the sky card carries one pill
(#birthask) with the approved words "Add birth details", three sign slots and a plus. Any tap on it opens the birth details
form on Me. Slots show any sign already set. It goes away once a birth date is saved. There is no separate Big 3 ask and no
standalone card. Saving birth details fills empty Big 3 signs (existing birthCalcUpdate). File name kept from the old card test.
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
def new(b,w,prof):
    ctx=b.new_context(viewport={'width':w,'height':800})
    page=ctx.new_page(); page.clock.install(time=datetime.datetime(2026,11,13,12,0,0))
    page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    page.add_init_script(f"localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({json.dumps(prof)}));")
    errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    return ctx,page,errs
def load(page,h='#today'):
    page.goto('file://'+os.path.abspath(APP)+h); page.reload(); page.wait_for_selector('nav'); page.wait_for_timeout(300)
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx,page,errs=new(b,w,{'setup':True})
        load(page)
        ask=page.locator('#birthask')
        ck(f'{w} ask shows with no birth date',ask.count()==1)
        ck(f'{w} it sits inside the sky card',page.locator('.tc #birthask').count()==1)
        ck(f'{w} no Big 3 pill and no standalone cards',page.locator('#b3ask').count()==0 and page.locator('#b3hint').count()==0 and page.locator('#birthhint').count()==0)
        ck(f'{w} visible words are Add birth details',ask.locator('.b3k').text_content().strip()=='Add birth details',ask.text_content())
        ck(f'{w} three slots',page.locator('#birthask .b3dots i').count()==3)
        ck(f'{w} words are all caps',page.evaluate("getComputedStyle(document.querySelector('#birthask .b3k')).textTransform")=='uppercase')
        ck(f'{w} words come before the slots',page.evaluate("(()=>{const k=document.querySelector('#birthask .b3k').getBoundingClientRect(),d=document.querySelector('#birthask .b3dots').getBoundingClientRect();return k.left<d.left})()"))
        bx=ask.bounding_box()
        ck(f'{w} tap target is at least 44px tall',bx and bx['height']>=44,bx)
        ck(f'{w} fits inside the card',page.evaluate("(()=>{const a=document.querySelector('#birthask').getBoundingClientRect(),c=document.querySelector('.tc').getBoundingClientRect();return a.left>=c.left&&a.right<=c.right})()"))
        ck(f'{w} no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} Read your sky is still the only underlined link in the card',page.locator('.tc a.tlink').count()==1)
        for part in ('#birthask','#birthask .b3k','#birthask .b3dots i:nth-child(2)','#birthask .b3plus'):
            load(page)
            page.locator(part).first.click(); page.wait_for_timeout(400)
            ck(f'{w} tapping {part} opens the birth form',page.evaluate("location.hash")=='#me/settings' and page.locator('#bd-date').count()==1,page.evaluate("location.hash"))
        ck(f'{w} no page errors',not errs,errs)
        ctx.close()
    # slots show signs already set
    ctx,page,errs=new(b,390,{'setup':True,'big3':{'sun':'Leo','moon':'Sagittarius','rising':'Scorpio'}})
    load(page)
    ck('pill still shows with signs set and no birth date',page.locator('#birthask').count()==1)
    ck('slots show the set signs',page.locator('#birthask .b3dots span.sl.on').count()==3)
    ctx.close()
    ctx,page,errs=new(b,390,{'setup':True,'big3':{'sun':'Leo'}})
    load(page)
    ck('one set sign fills one slot',page.locator('#birthask .b3dots span.sl.on').count()==1)
    ctx.close()
    ctx,page,errs=new(b,390,{'setup':True,'birth':{'date':'1991-02-14'}})
    load(page)
    ck('pill gone once a birth date is saved',page.locator('#birthask').count()==0)
    ck('sky card still shows',page.locator('.tc').count()==1 and page.locator('.tc a.tlink').count()==1)
    ctx.close()
print(f't_big3card.py: {checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
