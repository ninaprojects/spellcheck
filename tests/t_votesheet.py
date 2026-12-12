"""Next week's coven habit vote as a pop-out sheet (Dec 2026, index.html). The Tea shows one short row (Vote, or Change after voting);
the four options open in a bottom sheet. Picking one saves the vote and closes it. Close with the scrim, Escape, or by voting.
Clock pinned to Nov 13 2026, no network."""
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
        ck(f'{w} no sheet at first',page.locator('#votesheet').count()==0)
        ck(f'{w} not voted: link says Vote',page.locator('[data-act=reopen]').inner_text().strip().lower()=='vote')
        card=page.locator('.card.bar').first.bounding_box()['height']
        ck(f'{w} card is short',card<140,card)
        page.click('[data-act=reopen]'); page.wait_for_selector('#votesheet .vrow')
        ck(f'{w} sheet has four options',page.locator('#votesheet .vrow').count()==4)
        ck(f'{w} rows are tappable size',page.evaluate("[...document.querySelectorAll('.vrow')].every(r=>r.getBoundingClientRect().height>=48)"))
        ck(f'{w} sheet fits the screen with no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth&&document.querySelector('#votesheet .vs').getBoundingClientRect().right<=innerWidth+1"))
        ck(f'{w} sheet is centered on the screen',page.evaluate("(()=>{const r=document.querySelector('#votesheet .vs').getBoundingClientRect();return Math.abs((r.top+r.bottom)/2-innerHeight/2)<=4&&r.top>=40&&innerHeight-r.bottom>=40})()"))
        page.keyboard.press('Escape'); page.wait_for_timeout(100)
        ck(f'{w} Escape closes it',page.locator('#votesheet').count()==0)
        page.click('[data-act=reopen]'); page.wait_for_selector('#votesheet .vrow')
        page.mouse.click(w//2,40); page.wait_for_timeout(100)
        ck(f'{w} tapping outside closes it',page.locator('#votesheet').count()==0)
        page.click('[data-act=reopen]'); page.wait_for_selector('#votesheet .vrow')
        if w==390: page.screenshot(path='/tmp/votesheet_open.png')
        name=page.locator('#votesheet .vrow').nth(1).locator('.vname').inner_text()
        page.locator('#votesheet .vrow').nth(1).click(); page.wait_for_timeout(300)
        ck(f'{w} voting closes the sheet',page.locator('#votesheet').count()==0)
        ck(f'{w} card shows the vote',('You voted: '+name) in page.inner_text('.card.bar'),page.inner_text('.card.bar'))
        ck(f'{w} link now says Change',page.locator('[data-act=reopen]').inner_text().strip().lower()=='change')
        page.click('[data-act=reopen]'); page.wait_for_selector('#votesheet .vrow')
        ck(f'{w} chosen row is marked',page.locator('#votesheet .vrow.on').count()==1 and page.locator('#votesheet .vrow.on .vname').inner_text()==name)
        ck(f'{w} voter initial shows on the chosen row',page.locator('#votesheet .vrow.on .vdot').inner_text().strip()=='N')
        if w==390: page.screenshot(path='/tmp/votesheet_voted.png')
        ck(f'{w} no page errors',not errs,errs); ctx.close()
print(f'{checks} checks, {fails} failed'); sys.exit(1 if fails else 0)
