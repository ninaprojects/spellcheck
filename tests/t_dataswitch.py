"""The console switch (two groups step 6, Dec 2026): config/dataMode, set by hand in the Firebase console, decides the
data mode for every phone. 'new' moves a phone that is signed in and in a group to the new mode, reopening it once;
anything else (or nothing) leaves it on the old mode. ?data=new and ?data=old pin one phone, ?data=auto unpins it.
A coven phone left on the old mode while the switch is on shows the claim card again.
Runs on a fake Firebase and a fake sign-in inside the page. Never touches the real database."""
import os, json
from playwright.sync_api import sync_playwright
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

def seed(flag):
    tree = {
        'claims': {'Nina': 'uNina', 'Kellye': 'uKellye'},
        'groups': {'coven': {
            'info': {'name': 'The coven', 'by': 'uNina', 'at': 1},
            'members': {'uNina': {'seat': '1', 'code': 'COVENABC', 'at': 1}, 'uKellye': {'seat': '2', 'code': 'COVENABC', 'at': 2}},
            'seats': {'1': 'uNina', '2': 'uKellye'}}},
        'users': {
            'uNina': {'person': 'Nina', 'at': 1, 'groups': {'coven': 1}, 'shared': {'name': 'Nina', 'habits': J({'a': HAB_A}), 'prof': J(PROF)}},
            'uKellye': {'person': 'Kellye', 'at': 1, 'groups': {'coven': 2}, 'shared': {'name': 'Kellye', 'prof': J({'setup': True})}},
        },
        'recalData': {},
    }
    if flag is not None: tree['config'] = {'dataMode': flag}
    return tree

STUB = r"""
(function(){
  const T = window.__T = JSON.parse(window.__SEED);
  const W = window.__W = [];
  const parts = p => String(p || '').split('/').filter(Boolean);
  const get = p => { let n = T; for (const k of parts(p)) { if (n == null || typeof n !== 'object') return null; n = n[k]; } return n === undefined ? null : JSON.parse(JSON.stringify(n)); };
  const put = (p, v) => { const ks = parts(p); let n = T; for (let i = 0; i < ks.length - 1; i++) { if (typeof n[ks[i]] !== 'object' || n[ks[i]] === null) n[ks[i]] = {}; n = n[ks[i]]; } if (v === null || v === undefined) delete n[ks[ks.length - 1]]; else n[ks[ks.length - 1]] = JSON.parse(JSON.stringify(v)); };
  const snap = v => ({ val: () => v, exists: () => v !== null });
  const ref = (p) => ({
    once() { if (window.__DENY && parts(p)[0] === 'config') return Promise.reject(new Error('permission_denied')); return Promise.resolve(snap(get(p))); },
    on(ev, cb) { setTimeout(() => cb(snap(get(p))), 0); },
    off() {},
    set(v) { W.push(parts(p).join('/')); put(p, v); return Promise.resolve(); },
    update(o) { const base = parts(p).join('/'); for (const k in o) { const kk = (base ? base + '/' : '') + parts(k).join('/'); W.push(kk); put(kk, o[k]); } return Promise.resolve(); },
    transaction(fn) { const v = fn(get(p)); if (v === undefined) return Promise.resolve({ committed: false }); W.push(parts(p).join('/')); put(p, v); return Promise.resolve({ committed: true }); },
    remove() { put(p, null); return Promise.resolve(); }
  });
  const user = window.__USER ? { uid: window.__USER, providerData: [{ providerId: 'google.com' }] } : null;
  const auth = { currentUser: user, onAuthStateChanged(cb) { setTimeout(() => cb(user), 0); return () => {}; }, signOut() { return Promise.resolve(); } };
  window.firebase = { initializeApp() {}, database() { return { ref }; }, auth() { return auth; }, messaging() { return { getToken() { return Promise.resolve(null); }, onMessage() {} }; } };
  firebase.auth.GoogleAuthProvider = function () {};
  firebase.database.ServerValue = { TIMESTAMP: 1 };
})();
"""

def open_app(pw, flag, query='', user='uNina', cache=None, pinned=None, claimed=True, deny=False, wait=1500):
    b = pw.chromium.launch(); ctx = b.new_context(viewport={'width': 390, 'height': 844}); pg = ctx.new_page()
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    def handler(route):
        u = route.request.url
        if 'firebase-app-compat' in u: route.fulfill(status=200, content_type='application/javascript', body=STUB)
        elif u.startswith('http'):
            if 'firebasejs' in u: route.fulfill(status=200, content_type='application/javascript', body='')
            else: route.abort()
        else: route.continue_()
    pg.route('**/*', handler)
    first = []
    if cache: first.append("localStorage.setItem('h3-data-flag',%s);" % J(cache))
    if pinned: first.append("localStorage.setItem('h3-data',%s);" % J(pinned))
    if claimed: first.append("localStorage.setItem('h3-claimed:Nina','1');")
    # Runs on every load: counts the loads, and seeds the phone only on the very first one.
    pg.add_init_script("window.__SEED=%s;window.__USER=%s;window.__DENY=%s;"
                       "sessionStorage.setItem('loads',String(+(sessionStorage.getItem('loads')||0)+1));"
                       "if(sessionStorage.getItem('loads')==='1'){localStorage.clear();localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',%s);localStorage.setItem('h3c-habits-Nina',%s);%s}"
                       % (J(J(seed(flag))), J(user), J(deny), J(J(PROF)), J(J({'a': HAB_A})), ''.join(first)))
    pg.goto('file://' + APP + query + '#today'); pg.wait_for_timeout(wait)
    return b, pg, errs

def settle(pg, loads, ms=8000):
    try: wait_js(pg, f"+sessionStorage.getItem('loads')>={loads}&&document.readyState==='complete'", timeout=ms)
    except Exception: pass
    pg.wait_for_timeout(900)

def st(pg):
    return pg.evaluate("({n:DATA_NEW,flag:DATA_FLAG,saved:localStorage.getItem('h3-data-flag'),pin:localStorage.getItem('h3-data'),"
                       "loads:+sessionStorage.getItem('loads'),card:!!document.querySelector('.claimcard'),me})")

with sync_playwright() as pw:
    # ---------- no switch in the database: nothing changes for anyone ----------
    b, pg, errs = open_app(pw, None)
    s = st(pg)
    ck('no switch: the phone stays on the old mode', s['n'] is False, s)
    ck('no switch: it opens once, no reload', s['loads'] == 1, s)
    ck('no switch: the phone remembers old', s['saved'] == 'old', s)
    ck('no switch: no claim card for a phone that already claimed', not s['card'], s)
    ck('no switch: no errors', not errs, errs)
    b.close()

    # ---------- the switch is unreadable (rules not published yet, or offline): nothing changes ----------
    b, pg, errs = open_app(pw, 'new', deny=True)
    s = st(pg)
    ck('unreadable switch: old mode, no reload, nothing remembered', s['n'] is False and s['loads'] == 1 and s['saved'] is None, s)
    ck('unreadable switch: no errors', not errs, errs)
    b.close()

    # ---------- switch flipped to new: a phone that has not seen it yet reopens once in the new mode ----------
    b, pg, errs = open_app(pw, 'new', wait=2500)
    settle(pg, 2)
    s = st(pg)
    ck('switch on: the phone reopened exactly once', s['loads'] == 2, s)
    ck('switch on: it is now on the new mode', s['n'] is True, s)
    ck('switch on: the phone remembers new', s['saved'] == 'new' and s['flag'] == 'new', s)
    ck('switch on: no claim card once signed in and in the new mode', not s['card'], s)
    pg.click('[data-act=tog][data-id=a]'); pg.wait_for_timeout(400)
    w = pg.evaluate('window.__W')
    ck('switch on: a check-in saves to the new paths', any(p.startswith('users/uNina/shared/log') for p in w), w)
    ck('switch on: and still keeps the old copy', 'recalData/h3-log-Nina' in w, w)
    ck('switch on: no errors', not errs, errs)
    b.close()

    # ---------- already remembered new: straight into the new mode, no reload ----------
    b, pg, errs = open_app(pw, 'new', cache='new')
    s = st(pg)
    ck('remembered new: starts in the new mode without reopening', s['n'] is True and s['loads'] == 1, s)
    ck('remembered new: no claim card, even while starting', not s['card'], s)
    ck('remembered new: no errors', not errs, errs)
    b.close()

    # ---------- flipped back to old: a phone on the new mode reopens once on the old mode ----------
    b, pg, errs = open_app(pw, 'old', cache='new', wait=2500)
    settle(pg, 2)
    s = st(pg)
    ck('switch back: reopened once on the old mode', s['loads'] == 2 and s['n'] is False and s['saved'] == 'old', s)
    pg.click('[data-act=tog][data-id=a]'); pg.wait_for_timeout(400)
    w = pg.evaluate('window.__W')
    ck('switch back: saves go only to recalData again', w and all(p.startswith('recalData/') for p in w), w)
    ck('switch back: no claim card', not s['card'], s)
    ck('switch back: no errors', not errs, errs)
    b.close()

    # ---------- a pinned phone ignores the switch ----------
    b, pg, errs = open_app(pw, 'new', query='?data=old')
    s = st(pg)
    ck('?data=old pins the phone: old mode, no reload', s['n'] is False and s['loads'] == 1 and s['pin'] == 'old', s)
    ck('pinned old: still learns the switch for later', s['saved'] == 'new', s)
    ck('pinned old: no claim card on a pinned phone', not s['card'], s)
    b.close()
    b, pg, errs = open_app(pw, 'old', query='?data=new')
    s = st(pg)
    ck('?data=new pins the phone: new mode with the switch off, no reload', s['n'] is True and s['loads'] == 1 and s['pin'] == 'new', s)
    b.close()
    b, pg, errs = open_app(pw, 'new', query='?data=auto', pinned='old', wait=2500)
    settle(pg, 2)
    s = st(pg)
    ck('?data=auto unpins the phone and the switch takes over', s['pin'] is None and s['n'] is True, s)
    b.close()

    # ---------- switch on, but this phone is signed out: old mode, and the claim card is back ----------
    b, pg, errs = open_app(pw, 'new', user=None, wait=2500)
    settle(pg, 2)
    s = st(pg)
    ck('signed out: stays on the old mode after its one reopen', s['n'] is False and s['loads'] == 2, s)
    ck('signed out: the claim card shows again, even though this phone claimed before', s['card'], s)
    ck('signed out: the Me tab has the pink dot', pg.locator('nav .pdot').count() >= 1)
    ck('signed out: no errors', not errs, errs)
    # Signing in from the card, then Back to Spell Check, reopens the app in the new mode
    pg.evaluate("SI.reopen=true;location.hash='#signin'"); pg.wait_for_timeout(500)
    if pg.locator('#siback').count():
        pg.click('#siback'); settle(pg, 3)
        ck('Back to Spell Check after signing in reopens the app', st(pg)['loads'] == 3 and pg.evaluate('location.hash') == '#today')
    else:
        ck('Back to Spell Check after signing in reopens the app', False, 'no #siback on the sign-in page')
    b.close()

    # ---------- no reopen while she is typing ----------
    b, pg, errs = open_app(pw, 'new', wait=300)
    ok = pg.evaluate("(()=>{const i=document.createElement('input');document.body.appendChild(i);i.focus();const r=dataFlagReloadOk();i.remove();return r;})()")
    ck('no reopen while a text box has focus', ok is False)
    ck('no reopen after the first 15 seconds', pg.evaluate("(()=>{const r=Date.now;Date.now=()=>r()+16000;const o=dataFlagReloadOk();Date.now=r;return o;})()") is False)
    b.close()

print('t_dataswitch.py: %d checks, %d failed' % (checks, fails))
raise SystemExit(1 if fails else 0)
