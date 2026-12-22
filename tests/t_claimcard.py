"""Claim your name card and joining on a ticket (step 6 prep, Dec 2026, index.html).
A coven member whose phone has not seen her sign in gets a card on Today she cannot dismiss (four approved lines,
one per day) and a pink dot on the Me tab. The card never loads sign-in; it opens #signin. Signing in (or claiming)
marks the phone and joins her to the coven on her join ticket, and every write that makes is replayed against the
real firebase-rules.json. Fake Firebase and fake sign-in inside the page. Never touches the real database."""
import os, sys, json, subprocess, tempfile, datetime
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:400])

LINES = [
    ('Claim your name, {name}', "Two minutes and it's yours for good. Then the coven moves somewhere private, and you're coming with us."),
    ('Make it official, {name}', 'Sign in once so your name, your streaks and your tea stay yours when we move somewhere private.'),
    ('One tiny favor, witch', 'Sign in and claim {name}. Two minutes, zero homework, and this card finally leaves you alone.'),
    ('We need you to commit', 'Not like that. Just sign in and claim your name. Two minutes, no feelings required.'),
]

def tree(kellye_claimed=True, ticket=True):
    t = {
        'claims': {'Nina': 'uNina'},
        'codes': {'COVENABC': {'g': 'coven', 'n': 'The coven'}},
        'groups': {'coven': {'info': {'name': 'The coven', 'by': 'uNina', 'at': 1},
                             'members': {'uNina': {'seat': '1', 'code': 'COVENABC', 'at': 1}}, 'seats': {'1': 'uNina'}}},
        'users': {'uNina': {'person': 'Nina', 'at': 1, 'groups': {'coven': 1}}},
        'staged': {},
        'recalData': {},
    }
    if kellye_claimed:
        t['claims']['Kellye'] = 'uKellye'
        t['users']['uKellye'] = {'person': 'Kellye', 'at': 2, 'how': 'google'}
    if ticket:
        t['staged']['Kellye'] = {'g': 'coven', 'code': 'COVENABC', 'seat': '2'}
    return t

STUB = r"""
(function(){
  const T = window.__T = JSON.parse(window.__SEED); const W = window.__W = []; window.__authCalls = 0;
  const parts = p => String(p || '').split('/').filter(Boolean);
  const get = p => { let n = T; for (const k of parts(p)) { if (n == null || typeof n !== 'object') return null; n = n[k]; } return n === undefined ? null : JSON.parse(JSON.stringify(n)); };
  const put = (p, v) => { const ks = parts(p); let n = T; for (let i = 0; i < ks.length - 1; i++) { if (typeof n[ks[i]] !== 'object' || n[ks[i]] === null) n[ks[i]] = {}; n = n[ks[i]]; } if (v === null || v === undefined) delete n[ks[ks.length - 1]]; else n[ks[ks.length - 1]] = JSON.parse(JSON.stringify(v)); };
  const snap = v => ({ val: () => v, exists: () => v !== null });
  const ref = p => ({
    once() { return Promise.resolve(snap(get(p))); }, on(e, cb) { setTimeout(() => cb(snap(get(p))), 0); }, off() {},
    set(v) { W.push({ op: 'set', path: parts(p).join('/'), value: v }); put(p, v); return Promise.resolve(); },
    update(o) { const base = parts(p).join('/'); const ups = {}; for (const k in o) ups[(base ? base + '/' : '') + parts(k).join('/')] = o[k]; W.push({ op: 'update', path: base, value: ups }); for (const k in ups) put(k, ups[k]); return Promise.resolve(); },
    transaction(fn) { const v = fn(get(p)); if (v === undefined) return Promise.resolve({ committed: false }); W.push({ op: 'set', path: parts(p).join('/'), value: v }); put(p, v); return Promise.resolve({ committed: true }); },
    remove() { W.push({ op: 'remove', path: parts(p).join('/') }); put(p, null); return Promise.resolve(); }
  });
  let user = window.__USER ? { uid: window.__USER, providerData: [{ providerId: 'google.com' }], reload() { return Promise.resolve(); } } : null;
  const auth = { get currentUser() { return user; }, onAuthStateChanged(cb) { setTimeout(() => cb(user), 0); return () => {}; }, signOut() { user = null; return Promise.resolve(); } };
  window.firebase = { initializeApp() {}, database() { return { ref }; }, auth() { window.__authCalls++; return auth; }, messaging() { return { getToken() { return Promise.resolve(null); }, onMessage() {} }; } };
  firebase.auth.GoogleAuthProvider = function () {}; firebase.auth.RecaptchaVerifier = function () { this.clear = function () {}; };
  firebase.database.ServerValue = { TIMESTAMP: 1 };
})();
"""

def open_app(b, who='Kellye', user='uKellye', t=None, claimed_here=False, hash='#today', width=390, day=(2026, 12, 14, 12, 0, 0)):
    ctx = b.new_context(viewport={'width': width, 'height': 844}); pg = ctx.new_page()
    pg.clock.install(time=datetime.datetime(*day))
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    def handler(route):
        u = route.request.url
        if 'firebase-app-compat' in u: route.fulfill(status=200, content_type='application/javascript', body=STUB)
        elif u.startswith('http'):
            if 'firebasejs' in u: route.fulfill(status=200, content_type='application/javascript', body='')
            else: route.abort()
        else: route.continue_()
    pg.route('**/*', handler)
    seed = "window.__SEED=%s;window.__USER=%s;localStorage.setItem('h3-whoami',%s);localStorage.setItem('h3c-prof-'+%s,JSON.stringify({setup:true}));" % (json.dumps(json.dumps(t or tree())), json.dumps(user), json.dumps(who), json.dumps(who))
    if claimed_here: seed += "localStorage.setItem('h3-claimed:'+%s,'1');" % json.dumps(who)
    pg.add_init_script(seed)
    pg.goto('file://' + APP + hash); pg.wait_for_timeout(800)
    return ctx, pg, errs

def val(pg, path):
    return pg.evaluate("(p=>{let n=window.__T;for(const k of p.split('/')){if(n==null)return null;n=n[k];}return n===undefined?null:n;})", path)

with sync_playwright() as pw:
    b = pw.chromium.launch()
    # ---------- the card ----------
    for w in (360, 390, 430):
        ctx, pg, errs = open_app(b, width=w)
        card = pg.locator('.claimcard')
        ck(f'{w}: the card shows on Today for a coven member this phone has not seen sign in', card.count() == 1)
        txt = ' '.join(card.inner_text().split()) if card.count() else ''
        ck(f'{w}: it shows one of the four approved lines, with her name', any(t.replace('{name}', 'Kellye') in txt and bd.replace('{name}', 'Kellye') in txt for t, bd in LINES), txt)
        ck(f'{w}: it sits right under the Today heading', pg.evaluate("(()=>{const h=document.querySelector('.body .pghd');return !!h&&h.nextElementSibling&&h.nextElementSibling.classList.contains('claimcard')})()"))
        ck(f'{w}: the action is a Claim my name pill that opens #signin', pg.locator('#claimgo').count() == 1 and pg.locator('#claimgo').get_attribute('href') == '#signin' and 'claim my name' in pg.locator('#claimgo').inner_text().lower())
        ck(f'{w}: there is no way to dismiss it', card.locator('button, [data-act]').count() == 0 and 'not now' not in txt.lower())
        ck(f'{w}: the Me tab has a pink dot', pg.locator('nav a[href="#me"] .pdot').count() == 1)
        ck(f'{w}: Today never loads sign-in', pg.evaluate('window.__authCalls') == 0)
        ck(f'{w}: nothing sideways', pg.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        ck(f'{w}: the pill is at least 44px tall', pg.locator('#claimgo').bounding_box()['height'] >= 44)
        ck(f'{w}: no errors', not errs, errs)
        ctx.close()
    ctx, pg, errs = open_app(b)
    shown = pg.evaluate("[0,1,2,3].map(i=>claimLine(addDays(todayK(),i))[0])")
    ck('the four lines rotate, a different one each day', len(set(shown)) == 4, shown)
    ck('the same day always shows the same line', pg.evaluate("claimLine(todayK())[0]===claimLine(todayK())[0]"))
    ck('each person has her own order', pg.evaluate("(()=>{const r=[];for(const p of COVEN){me=p;r.push(claimLine(todayK())[0]);}me='Kellye';return new Set(r).size>1})()"))
    ck('no em dashes in the lines', not any('\u2014' in t + bd for t, bd in LINES))
    ctx.close()
    ctx, pg, errs = open_app(b, claimed_here=True)
    ck('once this phone has seen her sign in, no card', pg.locator('.claimcard').count() == 0)
    ck('and no dot on Me', pg.locator('nav a[href="#me"] .pdot').count() == 0)
    ctx.close()
    ctx, pg, errs = open_app(b, who='Erin', user=None)
    ck('someone who is not in the coven never sees it', pg.locator('.claimcard').count() == 0)
    ctx.close()
    ctx, pg, errs = open_app(b, who='', user=None, hash='#signin')
    ck('a brand new person on sign-in sees no way back (nothing to go back to)', pg.locator('#siback').count() == 0)
    ctx.close()

    # ---------- signing in joins her on the ticket ----------
    ctx, pg, errs = open_app(b)
    pg.evaluate("window.__W.length=0")
    pg.click('#claimgo'); pg.wait_for_timeout(900)
    ck('tapping the card opens sign-in', pg.evaluate('ui.route') == 'signin')
    ck('sign-in has a way back to the app', pg.locator('#siback').count() == 1 and pg.locator('#siback').inner_text().strip().lower() == 'back to spell check')
    ck('the way back is at least 44px tall', (pg.locator('#siback').bounding_box() or {}).get('height', 0) >= 44)
    ck('signing in marks this phone', pg.evaluate("localStorage.getItem('h3-claimed:Kellye')") == '1')
    ck('she is now a member, in her seat', (val(pg, 'groups/coven/members/uKellye') or {}).get('seat') == '2' and val(pg, 'groups/coven/seats/2') == 'uKellye')
    ck('the group is on her account', val(pg, 'users/uKellye/groups/coven') is not None)
    ck('she and Nina are friends both ways', val(pg, 'friends/uKellye/uNina') is not None and val(pg, 'friends/uNina/uKellye') is not None)
    ck('the ticket is used up', val(pg, 'staged/Kellye') is None)
    ck('her account record kept its name', (val(pg, 'users/uKellye') or {}).get('person') == 'Kellye')
    writes = pg.evaluate('window.__W')
    pg.click('#siback'); pg.wait_for_timeout(400)
    ck('Back to Spell Check lands on Today', pg.evaluate('ui.route') == 'today')
    ck('back on Today the card is gone', pg.locator('.claimcard').count() == 0 and pg.locator('nav a[href="#me"] .pdot').count() == 0)
    ck('no errors while joining', not errs, errs)
    ctx.close()
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': tree(), 'writes': writes}, f); fn = f.name
    js = r"""
const path=require('path');const t=require(path.join(process.argv[1],'node_modules','targaryen'));
const rules=require(path.join(process.argv[2],'firebase-rules.json'));const {seed,writes}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let data=seed,bad=[],n=0;
for(const w of writes){const db=t.database(rules,data).as({uid:'uKellye'});let r;
  if(w.op==='update'){const ups={};for(const k in w.value)ups['/'+k]=w.value[k];r=db.update('/',ups);}
  else r=w.op==='remove'?db.write(w.path,null):db.write(w.path,w.value);
  n++;if(!r.allowed)bad.push(w.op+' '+(w.path||Object.keys(w.value).join(',')));else data=r.newDatabase.snapshot('/').val();}
console.log(JSON.stringify({bad,n}));
"""
    r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), fn], capture_output=True, text=True)
    try: out = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: out = {'bad': ['no result: ' + r.stderr[-200:]], 'n': 0}
    ck('every write from joining passes firebase-rules.json', not out['bad'] and out['n'] >= 1, out)

    # ---------- claiming from scratch joins too ----------
    ctx, pg, errs = open_app(b, t=tree(kellye_claimed=False), hash='#signin')
    pg.wait_for_timeout(500)
    if pg.locator('[data-si="pick:Kellye"]').count():
        pg.click('[data-si="pick:Kellye"]'); pg.click('[data-si=ask]'); pg.wait_for_selector('.si-ask'); pg.click('[data-si=claim]'); pg.wait_for_timeout(800)
    ck('claiming Kellye saves the claim', val(pg, 'claims/Kellye') == 'uKellye')
    ck('claiming joins her on the ticket', (val(pg, 'groups/coven/members/uKellye') or {}).get('seat') == '2' and val(pg, 'staged/Kellye') is None)
    ck('claiming marks this phone', pg.evaluate("localStorage.getItem('h3-claimed:Kellye')") == '1')
    ck('no errors while claiming', not errs, errs)
    ctx.close()

    # ---------- no ticket, or a seat someone else holds: nothing breaks ----------
    ctx, pg, errs = open_app(b, t=tree(ticket=False), hash='#signin'); pg.wait_for_timeout(600)
    ck('no ticket: sign-in still works and nothing is joined', pg.evaluate("localStorage.getItem('h3-claimed:Kellye')") == '1' and val(pg, 'groups/coven/members/uKellye') is None and not errs, errs)
    ctx.close()
    taken = tree(); taken['groups']['coven']['seats']['2'] = 'uSomeone'
    ctx, pg, errs = open_app(b, t=taken, hash='#signin'); pg.wait_for_timeout(600)
    ck('a held seat: no join, and the ticket stays for Nina to sort out', val(pg, 'groups/coven/members/uKellye') is None and val(pg, 'staged/Kellye') is not None and not errs, errs)
    ctx.close()
    b.close()

print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
