"""Next week's shared habit (Jan 2027, index.html): four round picks in one card on The Tea. One tap votes and your face lands on the pick; another tap
moves it. No sheet, no count. Clock pinned to Nov 13 2026, no network."""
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
        say=lambda: page.inner_text('.wksay')
        ck(f'{w} four picks, none chosen',page.locator('.wkpick').count()==4 and page.locator('.wkpick.on').count()==0)
        ck(f'{w} says when it closes','Pick one by Sunday' in say(),say())
        ck(f'{w} picks are tappable size',page.evaluate("[...document.querySelectorAll('.wkpick')].every(r=>{const b=r.getBoundingClientRect();return b.height>=44&&b.width>=44})"))
        ck(f'{w} no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        h=page.locator('.vcard').bounding_box()['height']
        page.evaluate("D.vote.Kellye={[votingWeek(todayK())]:'walk'};render()")
        page.locator('.wkpick').nth(1).click(); page.wait_for_timeout(700)
        ck(f'{w} your face lands beside the friend on that pick',page.evaluate("[...document.querySelectorAll('.wkpick.on .vf .av')].map(e=>e.textContent)")==['K','N'])
        ck(f'{w} the full name and its line show',say().startswith('10 minute walk outside'),say())
        ck(f'{w} the card does not jump',abs(page.locator('.vcard').bounding_box()['height']-h)<=2)
        ck(f'{w} read aloud: who is on it',page.locator('.wkpick.on').get_attribute('aria-label')=='10 minute walk outside. Kellye and Nina' and page.locator('.wkpick.on').get_attribute('aria-checked')=='true',page.locator('.wkpick.on').get_attribute('aria-label'))
        if w==390: page.locator('.vcard').screenshot(path='/tmp/vote_voted.png')
        page.locator('.wkpick').nth(3).click(); page.wait_for_timeout(700)
        ck(f'{w} another tap moves it',page.locator('.vf .mine').count()==1 and page.evaluate("D.vote.Nina[votingWeek(todayK())]")=='water')
        ck(f'{w} no page errors',not errs,errs); ctx.close()
print(f'{checks} checks, {fails} failed'); sys.exit(1 if fails else 0)
