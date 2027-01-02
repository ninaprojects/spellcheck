"""The week's coven habit is for the coven (Dec 21, 2026): its tick must land in the part friends can read, and a friend's
Today must show it. Until then it was saved as private, so after the move everyone saw only herself as done.
Two phones share one fake database: Nina ticks on hers, then Kellye opens hers. Kellye's reads follow firebase-rules.json.
Runs on a fake Firebase and a fake sign-in inside the page. Never touches the real database."""
import os, re, sys, json, subprocess, tempfile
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
def hab(i, name, shared): return {'id': i, 'name': name, 'type': 'yesno', 'days': [1]*7, 'shared': shared, 'created': 1, 'createdDay': '2026-11-05'}
PROF = J({'setup': True, 'big3': {'sun': 'Aquarius', 'moon': '', 'rising': ''}})
# What the coven's records look like after move night: older coven ticks sit in the private part, beside a private habit.
OLD = {'2026-11-10': {'_coven_2026-11-09': 1, 'b': 1}, '2026-12-19': {'_coven_2026-12-14': 1}}

def seed():
    mem = lambda s: {'seat': s, 'code': 'COVENABC', 'at': 1}
    return {
        'claims': {'Nina': 'uNina', 'Kellye': 'uKellye'}, 'codes': {'COVENABC': {'g': 'coven', 'n': 'The coven'}},
        'groups': {'coven': {'info': {'name': 'The coven', 'by': 'uNina', 'at': 1}, 'members': {'uNina': mem('1'), 'uKellye': mem('2')},
                             'seats': {'1': 'uNina', '2': 'uKellye'}}},
        'friends': {'uNina': {'uKellye': {'via': 'coven', 'at': 1}}, 'uKellye': {'uNina': {'via': 'coven', 'at': 1}}},
        'users': {
            'uNina': {'person': 'Nina', 'at': 1, 'groups': {'coven': 1},
                      'shared': {'name': 'Nina', 'habits': J({'a': hab('a', 'Move', True)}), 'prof': PROF},
                      'priv': {'habits': J({'b': hab('b', 'Secret thing', False)}), 'log': J(OLD)}},
            'uKellye': {'person': 'Kellye', 'at': 1, 'groups': {'coven': 2},
                        'shared': {'name': 'Kellye', 'habits': J({'k1': hab('k1', 'Water', True)}), 'prof': PROF}}},
        'recalData': {}}

STUB = r"""
(function(){
  const T = window.__T = JSON.parse(window.__SEED);
  const W = window.__W = [];
  const parts = p => String(p || '').split('/').filter(Boolean);
  const get = p => { let n = T; for (const k of parts(p)) { if (n == null || typeof n !== 'object') return null; n = n[k]; } return n === undefined ? null : JSON.parse(JSON.stringify(n)); };
  const put = (p, v) => { const ks = parts(p); let n = T; for (let i = 0; i < ks.length - 1; i++) { if (typeof n[ks[i]] !== 'object' || n[ks[i]] === null) n[ks[i]] = {}; n = n[ks[i]]; } if (v === null || v === undefined) delete n[ks[ks.length - 1]]; else n[ks[ks.length - 1]] = JSON.parse(JSON.stringify(v)); };
  const L = [];
  const fire = changed => L.forEach(l => { const a = parts(l.p).join('/'), b = parts(changed).join('/'); if (a === b || a.startsWith(b + '/') || b.startsWith(a + '/') || !b) setTimeout(() => l.cb(snap(get(l.p))), 0); });
  const snap = v => ({ val: () => v, exists: () => v !== null });
  const ref = (p) => ({
    once() { return Promise.resolve(snap(get(p))); },
    on(ev, cb) { L.push({ p, cb }); setTimeout(() => cb(snap(get(p))), 0); },
    off() {},
    set(v) { W.push({ op: 'set', path: parts(p).join('/'), value: v }); put(p, v); fire(p); return Promise.resolve(); },
    update(o) { const base = parts(p).join('/'); const ups = {}; for (const k in o) ups[(base ? base + '/' : '') + parts(k).join('/')] = o[k];
      W.push({ op: 'update', path: base, value: ups }); for (const k in ups) put(k, ups[k]); for (const k in ups) fire(k); return Promise.resolve(); },
    transaction(fn) { const v = fn(get(p)); if (v === undefined) return Promise.resolve({ committed: false }); W.push({ op: 'set', path: parts(p).join('/'), value: v }); put(p, v); fire(p); return Promise.resolve({ committed: true }); },
    remove() { W.push({ op: 'remove', path: parts(p).join('/') }); put(p, null); fire(p); return Promise.resolve(); }
  });
  const user = window.__USER ? { uid: window.__USER, providerData: [{ providerId: 'google.com' }] } : null;
  const auth = { currentUser: user, onAuthStateChanged(cb) { setTimeout(() => cb(user), 0); return () => {}; }, signOut() { return Promise.resolve(); } };
  window.firebase = { initializeApp() {}, database() { return { ref }; }, auth() { return auth; }, messaging() { return { getToken() { return Promise.resolve(null); }, onMessage() {} }; } };
  firebase.auth.GoogleAuthProvider = function () {};
  firebase.database.ServerValue = { TIMESTAMP: 1 };
})();
"""


def open_app(pw, person, tree, hash='#today'):
    b = pw.chromium.launch(); pg = b.new_context(viewport={'width': 390, 'height': 844}).new_page()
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
    pg.add_init_script("window.__SEED=%s;window.__USER=%s;localStorage.setItem('h3-whoami',%s);" % (J(J(tree)), J('u' + person), J(person)))
    pg.goto('file://' + APP + '?data=new' + hash)
    wait_js(pg, 'DATA_NEW===true&&loaded', timeout=8000); pg.wait_for_timeout(500)
    return b, pg, errs

def rec(tree, uid, part, kind='log'):
    v = ((tree['users'].get(uid) or {}).get(part) or {}).get(kind)
    return json.loads(v) if v else {}
def as_friend(tree, uid):
    """What uid may read: her own record whole, everyone else's shared part only."""
    t = json.loads(J(tree)); t['recalData'] = {}
    for u in t['users']:
        if u != uid: t['users'][u].pop('priv', None)
    return t
COV = '.covdeck [data-act=cov][data-id^=_coven_]'

with sync_playwright() as pw:
    # ---------- Nina's phone: tick the coven habit from the card ----------
    b, pg, errs = open_app(pw, 'Nina', seed())
    today, wk = pg.evaluate('todayK()'), pg.evaluate('weekStart(todayK())')
    cid = '_coven_' + wk
    before = pg.evaluate("pointsFor('Nina','2026-11-05',todayK()).pts")
    pg.locator(COV).first.click(); pg.wait_for_timeout(500)
    tree = pg.evaluate('window.__T')
    sl, pl = rec(tree, 'uNina', 'shared'), rec(tree, 'uNina', 'priv')
    ck('the coven tick lands in the shared part', (sl.get(today) or {}).get(cid) == 1, sl)
    ck('and not in the private part', cid not in (pl.get(today) or {}), pl)
    ck('the old place still gets it (the push Worker reads it)', (json.loads(tree['recalData']['h3-log-Nina']).get(today) or {}).get(cid) == 1)
    ck('older coven ticks move to the shared part with it', (sl.get('2026-11-10') or {}).get('_coven_2026-11-09') == 1 and (sl.get('2026-12-19') or {}).get('_coven_2026-12-14') == 1, sl)
    ck('the private habit beside them stays private', (pl.get('2026-11-10') or {}).get('b') == 1 and 'b' not in (sl.get('2026-11-10') or {}), (sl, pl))
    merged = {d: {**(sl.get(d) or {}), **(pl.get(d) or {})} for d in set(sl) | set(pl)}
    ck('no tick is lost or changed', all(merged.get(d, {}).get(i) == v for d in OLD for i, v in OLD[d].items()), merged)
    mine = pg.evaluate("pointsFor('Nina','2026-11-05',todayK()).pts")
    writes = pg.evaluate('window.__W')
    ck("Nina's phone: no errors", not errs, errs)
    b.close()

    # ---------- Kellye's phone, reading only what the rules let her read ----------
    b, pg, errs = open_app(pw, 'Kellye', as_friend(tree, 'uKellye'))
    card = pg.locator('.covdeck').inner_text()
    ck("a friend's Today says Nina is done", 'Nina is done' in card and 'Waiting on Kellye' in card, card)
    ck("a friend's Today puts the check on Nina's face", pg.locator('.strip .av[href="#person/Nina"] .cbd').count() == 1)
    ck("a friend's Today gives Nina the gold ring", pg.locator('.strip .av.on[href="#person/Nina"]').count() == 1)
    ck("a friend never sees the private habit", 'Secret thing' not in pg.content() and pg.evaluate("JSON.stringify([D.habits.Nina,D.log.Nina])").find('"b"') < 0)
    ck('Standings: Nina has the same score on both phones', pg.evaluate("pointsFor('Nina','2026-11-05',todayK()).pts") == mine and mine > before, (before, mine))
    ck('The Tea does not post coven ticks (Nina, Dec 21, 2026)', not any('_coven_' in i for i in pg.evaluate('buildFeed().map(x=>String(x.id))')) and pg.evaluate("buildFeed().filter(x=>x.who==='Nina'&&!x.id.startsWith('win:')).length") == 0) # a won week is a post of its own
    # Kellye ticks too: everyone is done
    pg.locator(COV).first.click(); pg.wait_for_timeout(500)
    ck('when everyone ticks, the waiting line clears', 'Both are done today.' in pg.locator('.covdeck').inner_text(), pg.locator('.covdeck').inner_text())
    ck("Kellye's phone: no errors", not errs, errs)
    b.close()

    # ---------- Nina unticks ----------
    b, pg, errs = open_app(pw, 'Nina', tree)
    pg.locator(COV).first.click(); pg.wait_for_timeout(500)
    t2 = pg.evaluate('window.__T'); b.close()
    ck('unticking removes it everywhere', all(cid not in (rec(t2, 'uNina', p).get(today) or {}) for p in ('shared', 'priv')))
    ck('unticking keeps the older ticks', (rec(t2, 'uNina', 'shared').get('2026-11-10') or {}).get('_coven_2026-11-09') == 1)

# ---------- the real rules: Nina may write this, Kellye may read the shared part and not the private one ----------
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': seed(), 'writes': writes}, f); fn = f.name
js = r"""
const path=require('path');const t=require(path.join(process.argv[1],'node_modules','targaryen'));
const rules=require(path.join(process.argv[2],'firebase-rules.json'));const {seed,writes}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let bad=[],n=0,data=seed;
for(const w of writes){if(w.op!=='update')continue;const ups={};for(const k in w.value)if(k.startsWith('users/uNina/'))ups['/'+k]=w.value[k];if(!Object.keys(ups).length)continue;
  const r=t.database(rules,data).as({uid:'uNina'}).update('/',ups);n++;if(!r.allowed)bad.push(Object.keys(ups).join());else data=r.newDatabase.snapshot('/').val();}
const k=t.database(rules,data).as({uid:'uKellye'});
console.log(JSON.stringify({bad,n,shared:k.read('users/uNina/shared/log').allowed,priv:k.read('users/uNina/priv/log').allowed}));
"""
r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), fn], capture_output=True, text=True)
try: out = json.loads(r.stdout.strip().splitlines()[-1])
except Exception: out = {}
ck('the rules allow the save', out.get('bad') == [] and out.get('n', 0) >= 1, (out, r.stderr[-300:]))
ck('the rules let a friend read the shared part and refuse the private one', out.get('shared') is True and out.get('priv') is False, out)

# ---------- the guard: any kind of tick the app knows that is not a habit must be shared, in the app and in the move tool ----------
src = open(APP, encoding='utf-8').read(); tool = open(os.path.join(HERE, '..', 'tools', 'move-plan.mjs'), encoding='utf-8').read()
kinds = set(re.findall(r"'(_[a-z]+_)'", src))
fn_app = src[src.index('function sharedHid('):].split('\n')[0]; fn_tool = tool[tool.index('function sharedHidOf('):].split('\n')[0]
ck('the app knows at least the spell, solstice and coven ticks', {'_spell_', '_sol_', '_coven_'} <= kinds, kinds)
ck('every kind of tick is shared in the app', all(k in fn_app for k in kinds), kinds)
ck('and in the move tool', all(k in fn_tool for k in kinds), kinds)

print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
