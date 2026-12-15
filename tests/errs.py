"""Error sweep for the habit tracker (index.html): open every page with a seeded person and check nothing throws.
Firebase and every outside lookup are blocked, so the app runs on its local cache only. Prints 'unexpected errors: []' when clean."""
import os
from playwright.sync_api import sync_playwright
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'index.html')))
SEED = """
  localStorage.setItem('h3-whoami','Nina');
  localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Libra',moon:'Pisces',rising:'Leo'}}));
  localStorage.setItem('h3c-habits-Nina',JSON.stringify({a:{id:'a',name:'Move',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01',preset:'move'},b:{id:'b',name:'Read',type:'yesno',days:[1,1,1,1,1,1,1],shared:false,created:1,createdDay:'2026-11-01',preset:'read'}}));
  localStorage.setItem('h3c-habits-Kellye',JSON.stringify({c:{id:'c',name:'Water',type:'yesno',days:[1,1,1,1,1,1,1],shared:true,created:1,createdDay:'2026-11-01'}}));
"""
ROUTES = ['#today', '#sky', '#coven', '#standings', '#photos', '#habits', '#habit/a', '#charms/a', '#edit/a', '#add', '#me', '#person/Kellye', '#signin', '#today']
with sync_playwright() as pw:
    b = pw.chromium.launch(); ctx = b.new_context(viewport={'width': 390, 'height': 844}); pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: errs.append('console: ' + m.text) if m.type == 'error' and 'Failed to load resource' not in m.text and 'net::' not in m.text else None)
    pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    pg.add_init_script(SEED)
    pg.goto('file://' + APP + '#today'); pg.wait_for_timeout(800)
    for r in ROUTES:
        pg.evaluate(f"location.hash='{r}'"); pg.wait_for_timeout(250)
    print('pages opened:', len(ROUTES))
    print('unexpected errors:', [e for e in errs if 'ServiceWorker' not in e and 'firebase is not defined' not in e])  # Firebase is blocked on purpose here
    b.close()
