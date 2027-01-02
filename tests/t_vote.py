"""Next week's shared habit (Jan 2027, index.html): four round picks in one card on The Tea. One tap votes, your face lands on the
pick and the card closes to one line; a tap on the line opens the picks again. No sheet, no count. Clock pinned to Nov 13 2026, no network."""
import os, datetime, sys
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
SEED="""localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));"""
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx=b.new_context(viewport={'width':w,'height':800}); page=ctx.new_page()
        page.clock.install(time=datetime.datetime(2026,11,13,15,42,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(SEED); errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.seg'); page.wait_for_timeout(400)
        H=lambda: page.locator('.wkbox').bounding_box()['height']
        fits="(()=>{const c=document.querySelector('.wkbox').getBoundingClientRect();return [...document.querySelectorAll('.wkbox .av,.wkbox .vo,.wkbox .wy')].every(e=>{const r=e.getBoundingClientRect();return r.left>=c.left&&r.right<=c.right&&r.top>=c.top&&r.bottom<=c.bottom+1})})()"
        apart="(()=>{const a=document.querySelector('.wkline .wy').getBoundingClientRect(),b=document.querySelector('.wkline .wr').getBoundingClientRect();return a.right<=b.left})()"
        mine="D.vote.Nina[votingWeek(todayK())]"
        ck(f'{w} four picks, none chosen',page.locator('.wkpick').count()==4 and page.locator('.wkpick .vo.on').count()==0)
        ck(f'{w} picks are tappable size',page.evaluate("[...document.querySelectorAll('.wkpick')].every(r=>{const b=r.getBoundingClientRect();return b.height>=44&&b.width>=44})"))
        ck(f'{w} the open card is small',H()<=120,H())
        ck(f'{w} no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        page.evaluate("D.vote.Kellye={[votingWeek(todayK())]:'walk'};render()")
        page.locator('.wkpick').nth(1).click(); page.wait_for_timeout(700)
        ck(f'{w} once you voted it is one line with your pick',page.locator('.wkpick').count()==0 and page.inner_text('.wkline .wy').split('\n')==['Your pick','10 minute walk outside'],page.inner_text('.wkbox'))
        ck(f'{w} the line is slim, and tall enough to tap',44<=H()<=72,H())
        ck(f'{w} your face is beside the friend on that pick',page.evaluate("[...document.querySelectorAll('.wkline .vo.on .vf .av')].map(e=>e.textContent)")==['K','N'])
        ck(f'{w} read aloud: your pick and who is on it',page.locator('.wkline').get_attribute('aria-label')=='Your pick: 10 minute walk outside. Kellye and Nina',page.locator('.wkline').get_attribute('aria-label'))
        if w==390: page.locator('.vcard').screenshot(path='/tmp/vote_voted.png')
        page.locator('.wkline').click(); page.wait_for_timeout(200)
        ck(f'{w} a tap on the line opens the picks, and changes nothing',page.locator('.wkpick').count()==4 and page.evaluate(mine)=='walk')
        ck(f'{w} read aloud: the open pick',page.locator('.wkpick.on').get_attribute('aria-label')=='10 minute walk outside. Kellye and Nina' and page.locator('.wkpick.on').get_attribute('aria-checked')=='true')
        page.evaluate("render()"); ck(f'{w} a save coming in does not close it',page.locator('.wkpick').count()==4)
        page.evaluate("location.hash='#standings'"); page.wait_for_timeout(200); page.evaluate("location.hash='#coven'"); page.wait_for_timeout(200)
        ck(f'{w} leaving closes it',page.locator('.wkline').count()==1)
        for i,k in ((3,'water'),(0,'phone'),(2,'tidy')):
            page.locator('.wkline').click(); page.locator('.wkpick').nth(i).click(); page.wait_for_timeout(700)
            ck(f'{w} {k}: another tap moves it, one of your face, all of it inside the line',page.locator('.vf .mine').count()==1 and page.evaluate(mine)==k and page.evaluate(fits) and page.evaluate(apart) and H()<=72,[H(),page.evaluate(fits),page.evaluate(apart)])
        ck(f'{w} other picks are read aloud too','Your pick: Tidy 10 minutes. Nina. 10 minute walk outside. Kellye'==page.locator('.wkline').get_attribute('aria-label'),page.locator('.wkline').get_attribute('aria-label'))
        ck(f'{w} no page errors',not errs,errs); ctx.close()
print(f'{checks} checks, {fails} failed'); sys.exit(1 if fails else 0)
