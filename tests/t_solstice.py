"""The winter solstice (index.html, SKY_DAYS, SOLSTICE_DAYS, solCard, SOL_TEA). On Dec 21, 2026 the sky tag names the
solstice and keeps the sign change, the sky card wears Gold night with a sun mark, and Today has the full-width Solstice
spell: tapping lights it, the who's-in line follows, the tick is saved as shared, The Tea posts an approved line, the
coven ring does not change, Reduce Motion stills it, and nothing shows on other days. Every outside request is blocked.
Never touches the real database."""
import os, sys, json, datetime, tempfile
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:300])
PROF = {'setup': True}
INIT = "localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',%s);" % json.dumps(json.dumps(PROF))

def tag_on(b, day, w=375, shot=None):
    ctx = b.new_context(viewport={'width': w, 'height': 760}, has_touch=True); p = ctx.new_page()
    p.clock.install(time=datetime.datetime(2026, 12, day, 10, 0))
    p.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(INIT); errs = []; p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('file://' + APP + '#today'); p.wait_for_selector('.tc .tag'); p.clock.run_for(500)
    t = p.evaluate("document.querySelector('.tc .tag').textContent")
    fit = p.evaluate("(()=>{const g=document.querySelector('.tc .tag').getBoundingClientRect(),c=document.querySelector('.tc').getBoundingClientRect();return g.left>=c.left-1&&g.right<=c.right+1})()")
    if shot: p.locator('.tc').first.screenshot(path=shot)
    ctx.close(); return t, fit, errs

with sync_playwright() as pw:
    b = pw.chromium.launch()
    shot = os.path.join(tempfile.gettempdir(), 'solstice_tag.png')
    t, fit, errs = tag_on(b, 21, shot=shot)
    ck('Dec 21 tag names the winter solstice and the sign change', t == 'Winter solstice, Sun enters Capricorn', t)
    ck('the tag fits inside the sky card at 375px', fit)
    ck('no page errors on Dec 21', not errs, errs)
    t2, _, _ = tag_on(b, 23)
    ck('Dec 23 tag is unchanged', t2 == 'Full Moon in Cancer', t2)
    t3, fit3, _ = tag_on(b, 21, w=320)
    ck('the tag still fits at 320px', fit3)
    b.close()

def today(b, day, motion=None, w=375):
    kw={'reduced_motion':motion} if motion else {}
    ctx = b.new_context(viewport={'width': w, 'height': 900}, has_touch=True, **kw); p = ctx.new_page()
    p.clock.install(time=datetime.datetime(2026, 12, day, 17, 0))
    p.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(INIT); errs = []; p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('file://' + APP + '#today'); p.wait_for_selector('.covdeck'); p.clock.run_for(500)
    return ctx, p, errs

def order(p):
    return p.evaluate("buildFeed().map(x=>x.id)")

with sync_playwright() as pw:
    b = pw.chromium.launch()
    # The Tea: a candle sorts by when it was lit, not under every timed post of the day (Nina, Dec 21)
    ctx, p, errs = today(b, 21)
    p.evaluate("(()=>{const at=new Date(2026,11,21,11,0).getTime();D.log.Lauren={'2026-12-21':{'_spell_2026-12-21':1}};D.ts.Lauren={'2026-12-21':{'_spell_2026-12-21':at}};})()")
    p.click('.solx'); p.clock.run_for(300)
    ck('the tick saves its time', p.evaluate("D.ts.Nina['2026-12-21']['_sol_2026-12-21']>0"))
    ck('The Tea: a new candle is the top post', order(p)[0] == 'sl:Nina2026-12-21', order(p))
    p.evaluate("delete D.ts.Nina['2026-12-21']")
    ck('The Tea: a candle lit before the fix still sorts above the morning', order(p)[0] == 'sl:Nina2026-12-21', order(p))
    ck('and claims no time', p.evaluate("buildFeed()[0].ms===undefined"))
    p.evaluate("location.hash='#coven'"); p.clock.run_for(800)
    ck('the top post draws without errors', not errs and p.evaluate("SOL_TEA.some(l=>document.body.innerText.includes(l.replace('{name}','Nina')))"), errs)
    p.evaluate("location.hash='#today'"); p.clock.run_for(800); p.click('.solx'); p.clock.run_for(300)
    ck('unlighting takes the post and the time away', p.evaluate("!((D.ts.Nina||{})['2026-12-21']||{})['_sol_2026-12-21']") and 'sl:Nina2026-12-21' not in order(p))
    ctx.close()
    ctx, p, errs = today(b, 21)
    ck('Dec 21: the sky card wears Gold night', p.evaluate("document.querySelector('.tc').classList.contains('sol')"))
    ck('Dec 21: the sky tag has the sun mark', p.evaluate("!!document.querySelector('.tc .tag .solsun svg')"))
    ck('Dec 21: the Solstice spell card shows above the coven row', p.evaluate("(()=>{const s=document.querySelector('.solx'),d=document.querySelector('.covdeck');return !!s&&!!(s.compareDocumentPosition(d)&Node.DOCUMENT_POSITION_FOLLOWING)})()"))
    ck('the card has the approved words', p.evaluate("document.querySelector('.solx .sollab').textContent==='Tonight only'&&document.querySelector('.solx .solttl').textContent==='Solstice spell'&&document.querySelector('.solx .solrit').textContent===SOL_RITUAL"))
    ck('nobody lit yet line', p.evaluate("document.querySelector('.solx .solwho').textContent")=='Nobody\u2019s lit theirs yet. Go first.')
    ring0 = p.evaluate("document.querySelector('.cring b').textContent")
    fits = p.evaluate("(()=>{const c=document.querySelector('.solx').getBoundingClientRect();return [...document.querySelectorAll('.solx .solrit,.solx .solwho,.solx .solttl')].every(e=>{const r=e.getBoundingClientRect();return r.left>=c.left&&r.right<=c.right+1})})()")
    ck('the words fit inside the card at 375px', fits)
    ck('the tap line shows until it is lit', p.evaluate("(document.querySelector('.solx .soltap')||{}).textContent")=='Tap to light yours')
    ck('the candle button is 44px', p.evaluate("Math.round(document.querySelector('.solck').getBoundingClientRect().width)")==44)
    p.click('.solck'); p.clock.run_for(300)
    ck('a tap lights it', p.evaluate("document.querySelector('.solx').classList.contains('on')&&val('Nina','_sol_2026-12-21','2026-12-21')===1"))
    ck('the burst plays right after the tap', p.evaluate("document.querySelectorAll('.solburst .solsp').length")==10)
    ck('the tick is saved as shared', p.evaluate("sharedHid('_sol_2026-12-21')"))
    ck('the coven ring does not change', p.evaluate("document.querySelector('.cring b').textContent")==ring0)
    ck('who line after Nina lights it', p.evaluate("document.querySelector('.solx .solwho').textContent")=='Nina lit theirs. Waiting on Kellye, Lauren and Carolina.')
    p.evaluate("location.hash='#coven'"); p.wait_for_selector('.covsub, .feed, .tea', timeout=5000) if False else p.clock.run_for(800)
    tea = p.evaluate("document.body.innerText")
    ck('The Tea posts an approved solstice line', any(x.replace('{name}','Nina') in tea for x in p.evaluate("SOL_TEA")), tea[:400])
    p.evaluate("location.hash='#today'"); p.clock.run_for(2500)
    ck('the burst does not replay on a later redraw', p.evaluate("document.querySelectorAll('.solburst .solsp').length")==0)
    p.click('.solck'); p.clock.run_for(300)
    ck('a second tap unlights it', p.evaluate("!document.querySelector('.solx').classList.contains('on')&&!(val('Nina','_sol_2026-12-21','2026-12-21')>=1)"))
    p.click('.solx .solrit'); p.clock.run_for(300)
    ck('a tap on the words lights it, once', p.evaluate("document.querySelector('.solx').classList.contains('on')&&val('Nina','_sol_2026-12-21','2026-12-21')===1"))
    ck('the tap line goes away once lit', p.evaluate("!document.querySelector('.solx .soltap')"))
    p.click('.solx .solttl'); p.clock.run_for(300)
    ck('a second tap on the card unlights it and the line is back', p.evaluate("!document.querySelector('.solx').classList.contains('on')&&!!document.querySelector('.solx .soltap')"))
    p.click('.solx .soltap'); p.clock.run_for(300)
    ck('a tap on the line itself lights it', p.evaluate("document.querySelector('.solx').classList.contains('on')"))
    ck('no page errors', not errs, errs)
    ctx.close()
    ctx, p, errs = today(b, 21, motion='reduce')
    ck('Reduce Motion: the card does not move', p.evaluate("getComputedStyle(document.querySelector('.solx .solfl')).animationName==='none'&&getComputedStyle(document.querySelector('.solx'),'::before').animationName==='none'"))
    ctx.close()
    for d in (20, 22):
        ctx, p, errs = today(b, d)
        ck(f'Dec {d}: no Solstice spell and no Gold night', p.evaluate("!document.querySelector('.solx')&&!document.querySelector('.tc.sol')"))
        ctx.close()
    ctx, p, errs = today(b, 21, w=320)
    ck('320px: the words still fit', p.evaluate("(()=>{const c=document.querySelector('.solx').getBoundingClientRect();return [...document.querySelectorAll('.solx .solrit,.solx .solwho')].every(e=>{const r=e.getBoundingClientRect();return r.left>=c.left&&r.right<=c.right+1})})()"))
    ctx.close()
    b.close()
print(f'{checks - fails}/{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
