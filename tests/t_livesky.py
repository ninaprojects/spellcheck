"""The living sky in Read your sky (index.html). One canvas sky that opens full screen, settles into the top of the
reading, moves through time on a dial, survives redraws, holds still under Reduce Motion, and dates New and Full Moons
by their true time. Every outside request is blocked. Never touches the real database."""
import os, sys, json, datetime
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:300])
PROF = {'setup': True, 'birth': {'date': '1992-02-27', 'time': '12:00', 'placeTz': 'America/Chicago', 'placeLat': 41.88, 'placeLon': -87.63, 'place': 'Sample city'}}
INIT = "localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',%s);" % json.dumps(json.dumps(PROF))
OFF = "(()=>{const c=document.querySelector('.lsky canvas');return c&&c._state().off})()"
FR = "document.querySelector('.lsky canvas')._frames"

def open_app(b, w=390, **kw):
    ctx = b.new_context(viewport={'width': w, 'height': 760}, has_touch=True, **kw); p = ctx.new_page()
    p.clock.install(time=datetime.datetime(2026, 12, 12, 9, 30))
    p.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script(INIT); errs = []; p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('file://' + APP + '#today'); p.wait_for_selector('.tc'); p.clock.run_for(500)
    return ctx, p, errs

def to_sky(p, ms=4500):
    p.evaluate("location.hash='#sky'"); p.wait_for_selector('.skybox'); p.clock.run_for(ms)

def drag(p, dx):
    bx = p.locator('.lsky canvas').bounding_box(); x = bx['x'] + bx['width'] / 2; y = bx['y'] + bx['height'] * .5
    p.mouse.move(x, y); p.mouse.down()
    for i in range(1, 11): p.mouse.move(x + dx * i / 10, y); p.clock.run_for(20)
    p.clock.run_for(200); p.mouse.up(); p.clock.run_for(1200)

with sync_playwright() as pw:
    b = pw.chromium.launch()
    ctx, p, errs = open_app(b, timezone_id='America/Los_Angeles')
    to_sky(p, 600)
    ck('opens as a full screen sky first', p.locator('canvas.lsky-fly').count() == 1)
    p.clock.run_for(5000)
    ck('then settles into the reading', p.locator('canvas.lsky-fly').count() == 0 and p.locator('.lsky canvas').count() == 1)
    ck('the sky is 240px tall', round(p.locator('.lsky').bounding_box()['height']) == 240)
    ck('no second corner moon on the card under it', not p.locator('.skybox .tc .m').is_visible())
    ck('no Today link while on today', not p.locator('.lsky-today').is_visible())
    drag(p, -90)
    ck('dragging left moves forward in time', p.evaluate(OFF) > 3, p.evaluate(OFF))
    ck('the way back says Today and sits on the left', p.locator('.lsky-today').inner_text().strip().upper() == '‹ TODAY' and 'l' in p.locator('.lsky-today').get_attribute('class').split())
    ck('the date is announced', 'Dec' in p.locator('.lsky canvas').get_attribute('aria-label'))
    p.evaluate("window.__cv=document.querySelector('.lsky canvas');render()"); p.clock.run_for(100)
    ck('a redraw carries the same sky across, at the same day', p.evaluate("window.__cv===document.querySelector('.lsky canvas')") and p.evaluate(OFF) > 3)
    p.locator('.lsky-today').tap(); p.clock.run_for(1500)
    ck('the link brings her back to today', p.evaluate(OFF) == 0 and not p.locator('.lsky-today').is_visible())
    drag(p, 90)
    ck('dragging right moves back, link says Today on the right', p.evaluate(OFF) < -3 and p.locator('.lsky-today').inner_text().strip().upper() == 'TODAY ›')
    p.locator('.lsky canvas').focus(); n = p.evaluate(OFF); p.keyboard.press('ArrowRight'); p.clock.run_for(100)
    ck('arrow keys move one day', p.evaluate(OFF) == round(n) + 1)
    p.clock.run_for(9000); a = p.evaluate(FR); p.clock.run_for(2000)
    ck('drawing stops when nothing moves', p.evaluate(FR) == a, [a, p.evaluate(FR)])
    p.locator('.skybox [data-act=skywho][data-p=Kellye]').click(); p.clock.run_for(600)
    ck('a friend tab shows one sky, already settled', p.locator('.lsky canvas').count() == 1 and p.locator('canvas.lsky-fly').count() == 0)
    p.locator('.skybox [data-act=skyclose].link').click(); p.clock.run_for(400)
    ck('closing leaves no sky behind', p.locator('.lsky').count() == 0 and p.locator('canvas.lsky-fly').count() == 0)

    ck('New Moon of Mar 8 2027 is dated the 8th, not the 7th', p.evaluate("[skyKind('2027-03-07'),skyKind('2027-03-08')]") == ['', 'new'])
    bad = p.evaluate("""(()=>{const out=[];let d='2026-11-01';while(d<'2027-12-20'){for(const e of quarterEvents(d,addDays(d,6)))if(/^(New|Full)/.test(e.name)){
      const hits=[-2,-1,0,1,2].map(i=>addDays(e.k,i)).filter(k=>/new|full|teal/.test(skyKind(k)));if(hits.length!==1)out.push([e.k,e.name,hits]);}d=addDays(d,7);}return out;})()""")
    ck('every New and Full Moon shows on exactly one day', not bad, bad)
    ck('no page errors', not errs, errs); ctx.close()

    ctx, p, errs = open_app(b, reduced_motion='reduce')
    to_sky(p, 200)
    ck('Reduce Motion: no full screen flight', p.locator('canvas.lsky-fly').count() == 0 and p.locator('.lsky canvas').count() == 1)
    p.clock.run_for(1500); a = p.evaluate(FR); p.clock.run_for(2000)
    ck('Reduce Motion: the sky is still', p.evaluate(FR) == a and p.evaluate(OFF) == 0)
    ck('Reduce Motion: no errors', not errs, errs); ctx.close()

    for w, scheme in ((360, 'light'), (430, 'dark')):
        ctx, p, errs = open_app(b, w, color_scheme=scheme); to_sky(p)
        ck(f'{w} {scheme}: no sideways scroll', p.evaluate("document.querySelector('.skybox .scroll').scrollWidth<=document.querySelector('.skybox .scroll').clientWidth"))
        sh = p.evaluate("getComputedStyle(document.querySelector('.lsky')).boxShadow")
        ck(f'{w} {scheme}: faint outline in dark mode only', ('rgba' in sh) == (scheme == 'dark'), sh)
        ck(f'{w} {scheme}: no errors', not errs, errs); ctx.close()
    b.close()
print(f't_livesky.py: {checks} checks, {fails} failed')
raise SystemExit(1 if fails else 0)
