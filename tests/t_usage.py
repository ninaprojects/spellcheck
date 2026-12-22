"""The usage counter (roadmap step 1c, Nina Dec 18, 2026, built Dec 20): small daily counts per person in
usage/<uid>/<date>/<name>, signed-in phones only, silent, never anything typed. Checks opens (with the 5 minute gap),
time of day, which app, notifications, app version, Read your sky (yours, by time of day, and a friend's), tabs, push taps
(from the link and from the service worker message), refused saves, app errors, the 180 day clean-up, that the old mode
counts nothing, and that every counter write passes firebase-rules.json as the person writing it.
Runs on a fake Firebase and a fake sign-in inside the page. Never touches the real database."""
import os, sys, json, re, subprocess, tempfile
from playwright.sync_api import sync_playwright
from brewseed import BREW_SEED
from pwwait import wait_js
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:400])

J = json.dumps
HAB_A = {'id': 'a', 'name': 'Move', 'type': 'yesno', 'days': [1]*7, 'shared': True, 'created': 1, 'createdDay': '2026-11-01', 'preset': 'move'}
PROF = {'setup': True, 'big3': {'sun': 'Aquarius', 'moon': '', 'rising': ''}}

def seed():
    return {
        'admins': {'uNina': True},
        'claims': {'Nina': 'uNina', 'Kellye': 'uKellye'},
        'codes': {'COVENABC': {'g': 'coven', 'n': 'The coven'}},
        'groups': {'coven': {
            'info': {'name': 'The coven', 'by': 'uNina', 'at': 1},
            'members': {'uNina': {'seat': '1', 'code': 'COVENABC', 'at': 1}, 'uKellye': {'seat': '2', 'code': 'COVENABC', 'at': 2}},
            'seats': {'1': 'uNina', '2': 'uKellye'}}},
        'friends': {'uNina': {'uKellye': {'via': 'coven', 'at': 1}}, 'uKellye': {'uNina': {'via': 'coven', 'at': 1}}},
        'users': {
            'uKellye': {'person': 'Kellye', 'at': 1, 'groups': {'coven': 2}, 'shared': {'name': 'Kellye', 'habits': J({}), 'prof': J({'setup': True})}},
            'uNina': {'person': 'Nina', 'at': 1, 'how': 'google', 'groups': {'coven': 1},
                      'shared': {'habits': J({'a': HAB_A}), 'prof': J(PROF)}},
        },
        'recalData': {},
    }

# A fake Firebase that understands increment (as {'.inc': n}) and can be told to refuse every save but the counter's.
STUB = r"""
(function(){
  const T = window.__T = JSON.parse(window.__SEED);
  const W = window.__W = [];
  const parts = p => String(p || '').split('/').filter(Boolean);
  const get = p => { let n = T; for (const k of parts(p)) { if (n == null || typeof n !== 'object') return null; n = n[k]; } return n === undefined ? null : JSON.parse(JSON.stringify(n)); };
  const put = (p, v) => { if (v && typeof v === 'object' && '.inc' in v) v = (+get(p) || 0) + v['.inc'];
    const ks = parts(p); let n = T; for (let i = 0; i < ks.length - 1; i++) { if (typeof n[ks[i]] !== 'object' || n[ks[i]] === null) n[ks[i]] = {}; n = n[ks[i]]; } if (v === null || v === undefined) delete n[ks[ks.length - 1]]; else n[ks[ks.length - 1]] = JSON.parse(JSON.stringify(v)); };
  const L = [];
  const fire = changed => L.forEach(l => { const a = parts(l.p).join('/'), b = parts(changed).join('/'); if (a === b || a.startsWith(b + '/') || b.startsWith(a + '/') || !b) setTimeout(() => l.cb(snap(get(l.p))), 0); });
  const snap = v => ({ val: () => v, exists: () => v !== null });
  const refuse = keys => window.__REFUSE && keys.some(k => !k.startsWith('usage/'));
  const ref = (p) => ({
    once() { return Promise.resolve(snap(get(p))); },
    on(ev, cb) { L.push({ p, cb }); setTimeout(() => cb(snap(get(p))), 0); },
    off() {},
    set(v) { const k = parts(p).join('/'); if (refuse([k])) return Promise.reject(new Error('PERMISSION_DENIED'));
      W.push({ op: 'set', path: k, value: v }); put(p, v); fire(p); return Promise.resolve(); },
    update(o) { const base = parts(p).join('/'); const ups = {}; for (const k in o) ups[(base ? base + '/' : '') + parts(k).join('/')] = o[k];
      if (refuse(Object.keys(ups))) return Promise.reject(new Error('PERMISSION_DENIED'));
      W.push({ op: 'update', path: base, value: ups }); for (const k in ups) put(k, ups[k]); for (const k in ups) fire(k); return Promise.resolve(); },
    transaction(fn) { const v = fn(get(p)); if (v === undefined) return Promise.resolve({ committed: false }); W.push({ op: 'set', path: parts(p).join('/'), value: v }); put(p, v); fire(p); return Promise.resolve({ committed: true }); },
    remove() { W.push({ op: 'remove', path: parts(p).join('/') }); put(p, null); fire(p); return Promise.resolve(); }
  });
  const user = window.__USER ? { uid: window.__USER, providerData: [{ providerId: 'google.com' }] } : null;
  const auth = { currentUser: user, onAuthStateChanged(cb) { setTimeout(() => cb(user), 0); return () => {}; }, signOut() { return Promise.resolve(); } };
  window.firebase = { initializeApp() {}, database() { return { ref }; }, auth() { return auth; }, messaging() { return { getToken() { return Promise.resolve(null); }, onMessage() {} }; } };
  firebase.auth.GoogleAuthProvider = function () {};
  firebase.database.ServerValue = { TIMESTAMP: 1, increment: n => ({ '.inc': n }) };
})();
"""

def open_app(pw, query='?data=new', hash='#today', ctx=None):
    b = None
    if ctx is None:
        b = pw.chromium.launch(); ctx = b.new_context(viewport={'width': 390, 'height': 844})
    pg = ctx.new_page()
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    def handler(route):
        u = route.request.url
        if 'firebase-app-compat' in u: route.fulfill(status=200, content_type='application/javascript', body=STUB)
        elif u.startswith('http'):
            if 'firebasejs' in u: route.fulfill(status=200, content_type='application/javascript', body='')
            else: route.abort()
        else: route.continue_()
    pg.route('**/*', handler)
    pg.add_init_script(BREW_SEED)
    pg.add_init_script("window.__SEED=%s;window.__USER='uNina';localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',%s);localStorage.setItem('h3c-habits-Nina',%s);"
                       % (J(J(seed())), J(J(PROF)), J(J({'a': HAB_A}))))
    pg.goto('file://' + APP + query + hash); pg.wait_for_timeout(900)
    return b, ctx, pg, errs

def counts(pg):
    return pg.evaluate("(()=>{const u=(window.__T.usage||{}).uNina||{};return u[todayK()]||{};})()")
def flush(pg):
    pg.evaluate("(()=>{if(U.t){clearTimeout(U.t);U.t=null;}usageFlush();})()"); pg.wait_for_timeout(150)

with sync_playwright() as pw:
    b, ctx, pg, errs = open_app(pw)
    wait_js(pg, 'DATA_NEW===true', timeout=5000)
    ck('time of day buckets', pg.evaluate("[4,5,11,12,16,17,21,22,0].map(usageBucket).join()") == 'late,morn,morn,aft,aft,eve,eve,late,late')
    ck('the app list in the code matches the one in the rules',
       re.search(r"const USAGE_RE=/(.*?)/;", open(APP).read()).group(1) == re.search(r"\$k\.matches\(/(.*?)/\)", open(os.path.join(HERE, '..', 'firebase-rules.json')).read()).group(1))
    flush(pg)
    c = counts(pg)
    bucket = pg.evaluate("usageBucket(NOW().getHours())")
    ver = pg.evaluate("usageVer()")
    csp = re.search(r"sha256-([A-Za-z0-9+/=]+)", open(APP).read()).group(1)
    ck('an open is counted', c.get('open') == 1, c)
    ck('the open has its time of day', c.get('o_' + bucket) == 1, c)
    ck('which app: a browser tab', c.get('app_web') == 1 and 'app_home' not in c, c)
    ck('notifications state is counted once per open', sum(v for k, v in c.items() if k.startswith('notif_')) == 1, c)
    ck('the app version is the script fingerprint', re.fullmatch(r'[A-Za-z0-9]{8}', ver) and ver == re.sub(r'[^A-Za-z0-9]', '', csp)[:8] and c.get('v_' + ver) == 1, (ver, c))
    ck('landing on Today counts the Today tab', c.get('tab_today') == 1, c)
    ck('the counter is silent: no Saving status', pg.evaluate("(document.getElementById('sync')||{}).textContent||''") == '')
    # tabs
    for h in ['#coven', '#standings', '#photos', '#habits', '#me', '#coven']:
        pg.evaluate(f"location.hash='{h}'"); pg.wait_for_timeout(250)
    flush(pg); c = counts(pg)
    ck('every tab is counted when it opens', c.get('tab_tea') == 2 and c.get('tab_standings') == 1 and c.get('tab_photos') == 1 and c.get('tab_habits') == 1 and c.get('tab_me') == 1, c)
    pg.evaluate("render();render();"); flush(pg)
    ck('a redraw is not a tab open', counts(pg).get('tab_tea') == 2)
    # Read your sky: yours by time of day, a friend's separately
    pg.evaluate("location.hash='#today'"); pg.wait_for_timeout(250)
    pg.evaluate("location.hash='#sky'"); pg.wait_for_timeout(300)
    pg.evaluate("location.hash='#today'"); pg.wait_for_timeout(250)
    pg.evaluate("ui.sky='Kellye';location.hash='#sky'"); pg.wait_for_timeout(300)
    flush(pg); c = counts(pg)
    ck('Read your sky is counted', c.get('sky') == 1, c)
    ck('Read your sky has its time of day', c.get('sky_' + bucket) == 1, c)
    ck("a friend's sky is counted apart", c.get('skyf') == 1, c)
    # a reload or a quick switch is not a new open; five minutes away is. (A real reload is acted out in the page,
    # because Chromium sometimes drops localStorage across a file:// reload, which a phone does not.)
    pg.evaluate("ui.sky=null;location.hash='#today'"); pg.wait_for_timeout(250); flush(pg)
    t0 = counts(pg).get('tab_today')
    pg.evaluate("U.routed=false;U.opened=false;usageOpen();ui.route='today';route();"); flush(pg)
    ck('a reload within 5 minutes is not a new open', counts(pg).get('open') == 1, counts(pg))
    ck('a reload does not count its first screen as a tab open', counts(pg).get('tab_today') == t0, (t0, counts(pg)))
    pg.evaluate("localStorage.setItem('h3-u-seen',String(Date.now()-6*60000));usageOpen();"); flush(pg)
    ck('coming back after 5 minutes is a new open', counts(pg).get('open') == 2, counts(pg))
    pg.evaluate("usageOpen();"); flush(pg)
    ck('coming straight back is not', counts(pg).get('open') == 2)
    # push taps: the service worker message, cleaned kinds
    pg.evaluate("usagePush('vibe');usagePush('Brew<b>');usagePush('')"); flush(pg); c = counts(pg)
    ck('a push tap is counted with its kind', c.get('push') == 3 and c.get('p_vibe') == 1 and c.get('p_brewb') == 1 and c.get('p_other') == 1, c)
    # refused saves and app errors
    pg.evaluate("window.__REFUSE=true"); pg.click('[data-act=tog][data-id=a]'); pg.wait_for_timeout(500); pg.evaluate("window.__REFUSE=false")
    flush(pg); c = counts(pg)
    ck('a save the database refused is counted', (c.get('fail') or 0) >= 1, c)
    pg.evaluate("window.dispatchEvent(new ErrorEvent('error',{message:'secret words here'}))"); flush(pg); c = counts(pg)
    ck('an app error is counted', c.get('err') == 1, c)
    tree = pg.evaluate("JSON.stringify(window.__T.usage||{})")
    ck('never anything typed: no error text anywhere in the counts', 'secret' not in tree)
    allc = pg.evaluate("(window.__T.usage||{}).uNina||{}")
    rx = re.compile(re.search(r"const USAGE_RE=/(.*?)/;", open(APP).read()).group(1))
    ck('every count is a number under a known name', all(rx.match(k) and isinstance(v, (int, float)) for d in allc.values() for k, v in d.items()), allc)
    ck('counts go only under your own account', list(pg.evaluate("Object.keys(window.__T.usage||{})")) == ['uNina'])
    # the 180 day clean-up, once a day
    ws = [k for w in pg.evaluate('window.__W') if w['op'] == 'update' for k, v in w['value'].items() if k.startswith('usage/') and v is None]
    today = pg.evaluate('todayK()')
    old = pg.evaluate("[addDays(todayK(),-181),addDays(todayK(),-210),addDays(todayK(),-180)]")
    ck('the clean-up clears days 181 to 210 back', 'usage/uNina/' + old[0] in ws and 'usage/uNina/' + old[1] in ws and 'usage/uNina/' + old[2] not in ws, ws[:3])
    ck('the clean-up runs once a day', len(ws) == 30, len(ws))
    ck('the counter adds no errors', not errs, errs)
    allw = pg.evaluate('window.__W'); seed_tree = seed()
    b.close()

    # a push tap that opens the app carries its kind in the link, which is then removed
    b, ctx, pg, errs = open_app(pw, '?data=new&pt=brew', '#today')
    wait_js(pg, 'DATA_NEW===true', timeout=5000); flush(pg); c = counts(pg)
    ck('a push that opened the app is counted with its kind', c.get('push') == 1 and c.get('p_brew') == 1 and c.get('open') == 1, c)
    ck('the kind is taken out of the address', 'pt=' not in pg.evaluate('location.href') and 'data=new' in pg.evaluate('location.href'), pg.evaluate('location.href'))
    ck('no errors', not errs, errs)
    b.close()
    b, ctx, pg, errs = open_app(pw, '?data=new&push=tea&post=vb%3AKellye%3A1&pt=vibe', '#coven/tea')
    wait_js(pg, 'DATA_NEW===true', timeout=5000); pg.wait_for_timeout(600); flush(pg); c = counts(pg)
    ck('a Tea push tap is counted and still opens The Tea', c.get('p_vibe') == 1 and pg.evaluate('ui.route') == 'coven', (c, pg.evaluate('ui.route')))
    ck('no errors on a Tea push tap', not errs, errs)
    b.close()

    # the old mode counts nothing
    b, ctx, pg, errs = open_app(pw, '?data=old')
    pg.wait_for_timeout(600); pg.evaluate("location.hash='#coven'"); pg.wait_for_timeout(300); flush(pg)
    ck('old mode: nothing is counted', pg.evaluate("window.__T.usage===undefined") and not [w for w in pg.evaluate('window.__W') if 'usage' in J(w)])
    ck('old mode: no errors', not errs, errs)
    b.close()

    # every counter write passes the real rules, as Nina (increments replayed as the number they add up to)
    uw = [w for w in allw if w['op'] == 'update' and any(k.startswith('usage/') for k in w['value'])]
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': seed_tree, 'writes': uw}, f); fn = f.name
    js = r"""
const path=require('path');const t=require(path.join(process.argv[1],'node_modules','targaryen'));
const rules=require(path.join(process.argv[2],'firebase-rules.json'));const {seed,writes}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let data=seed,bad=[],n=0;
const at=(d,p)=>p.split('/').reduce((o,k)=>o&&o[k],d);
for(const w of writes){const db=t.database(rules,data).as({uid:'uNina'});const ups={};
  for(const k in w.value){if(!k.startsWith('usage/'))continue;const v=w.value[k];ups['/'+k]=v&&typeof v==='object'&&'.inc' in v?(+at(data,k)||0)+v['.inc']:v;}
  const r=db.update('/',ups);n++;if(!r.allowed)bad.push(Object.keys(ups).join(','));else data=r.newDatabase.snapshot('/').val();}
console.log(JSON.stringify({bad,n}));
"""
    r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), fn], capture_output=True, text=True)
    try: out = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: out = {'bad': ['no result'], 'n': 0}
    ck('every counter write passes firebase-rules.json', r.returncode == 0 and not out['bad'] and out['n'] >= 5, (out, r.stderr[-300:]))

print(f'{checks - fails}/{checks} passed')
sys.exit(1 if fails else 0)
