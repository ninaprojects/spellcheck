"""The two archives (round1.html and old-app.html, the Round 2 app) open, say they are read only,
link back to the app, and never write to the shared database, even when someone types or taps."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from h import *
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, detail if detail is not None else '')
ROOT = os.path.join(HERE, '..')
with sync_playwright() as pw:
    for name, cls, label in [('old-app.html', '.r2-banner', 'Round 2 archive'), ('round1.html', '.r1-banner', 'Round 1 archive')]:
        fb = seed_nina(); fb['recalData/recal:Nina'] = fb['recalData/r2:recal:Nina']  # Round 1 keys have no r2: prefix
        e = Env(pw, fb); e.open(os.path.abspath(os.path.join(ROOT, name))); pg = e.page
        ban = pg.locator(cls)
        ck(f'{name}: read-only banner shows', ban.count() == 1 and label in ban.inner_text() and 'read only' in ban.inner_text(), ban.count())
        ck(f'{name}: banner links back to the app', ban.count() == 1 and ban.locator('a').get_attribute('href') == 'index.html' and 'Back to Spell Check' in ban.locator('a').inner_text())
        pg.evaluate("window.__SETS = []")
        pg.evaluate("(async()=>{ try{ await storage.set('recal:Nina', '{}', true); await storage.set('recal-fcm-token:Nina', 'x', true); await storage.delete('recal:Nina', true); }catch(e){} })()")
        for sel in ['.toggle', '.water-btn', '.react-chip']:
            el = pg.locator(sel).first
            if el.count():
                try: el.click(timeout=800, force=True)
                except Exception: pass
        pg.wait_for_timeout(600)
        ck(f'{name}: nothing is written to the shared database', pg.evaluate("(window.__SETS||[]).length") == 0, pg.evaluate("window.__SETS"))
        ck(f"{name}: data still reads (Nina's Day 1 is there)", pg.evaluate("(async()=>{const r=await storage.get('recal:Nina',true);return !!(r&&r.value)})()"))
        errs = [x for x in e.errors if 'ServiceWorker' not in x and 'Failed to load resource' not in x]
        ck(f'{name}: opens without errors', not errs, errs)
        e.close()
print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
