"""Two groups, step 4 part one (Dec 2026): where the app saves and reads.
Old mode (everyone today) still saves only to recalData. The new mode (?data=new, signed in, in a group) reads from the
signed-in paths, splits private habits, their check-ins and photos into the owner-only part, keeps the vote per group,
and still writes recalData until the coven moves over. Every write the new mode makes is replayed against the real
firebase-rules.json (targaryen, tests/rules) as the signed-in person, and must be allowed.
Runs on a fake Firebase and a fake sign-in inside the page. Never touches the real database."""
import os, sys, json, subprocess, tempfile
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
HAB_B = {'id': 'b', 'name': 'Read', 'type': 'yesno', 'days': [1]*7, 'shared': False, 'created': 1, 'createdDay': '2026-11-01', 'preset': 'read'}
HAB_K = {'id': 'k1', 'name': 'Water', 'type': 'yesno', 'days': [1]*7, 'shared': True, 'created': 1, 'createdDay': '2026-11-01'}
PROF = {'setup': True, 'big3': {'sun': 'Aquarius', 'moon': '', 'rising': ''}}

def seed(groups=True, nina_rec=True):
    tree = {
        'claims': {'Nina': 'uNina', 'Kellye': 'uKellye'},
        'codes': {'COVENABC': {'g': 'coven', 'n': 'The coven'}},
        'groups': {'coven': {
            'info': {'name': 'The coven', 'by': 'uNina', 'at': 1},
            'members': {'uNina': {'seat': '1', 'code': 'COVENABC', 'at': 1}, 'uKellye': {'seat': '2', 'code': 'COVENABC', 'at': 2}},
            'seats': {'1': 'uNina', '2': 'uKellye'}}},
        'friends': {'uNina': {'uKellye': {'via': 'coven', 'at': 1}}, 'uKellye': {'uNina': {'via': 'coven', 'at': 1}}},
        'users': {
            'uKellye': {'person': 'Kellye', 'at': 1, 'groups': {'coven': 2},
                        'shared': {'name': 'Kellye', 'habits': J({'k1': HAB_K}), 'prof': J({'setup': True})}},
        },
        'recalData': {},
    }
    if nina_rec:
        tree['users']['uNina'] = {'person': 'Nina', 'at': 1, 'how': 'google',
                                  'shared': {'habits': J({'a': HAB_A}), 'prof': J(PROF)},
                                  'priv': {'habits': J({'b': HAB_B})}}
        if groups: tree['users']['uNina']['groups'] = {'coven': 1}
    return tree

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

def open_app(pw, query='', user='uNina', tree=None, hash='#today'):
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
    pg.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    pg.add_init_script("window.__SEED=%s;window.__USER=%s;localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',%s);localStorage.setItem('h3c-habits-Nina',%s);"
                       % (J(J(tree or seed())), J(user), J(J(PROF)), J(J({'a': HAB_A, 'b': HAB_B}))))
    pg.goto('file://' + APP + query + hash); pg.wait_for_timeout(900)
    return b, pg, errs

def paths(pg):
    out = []
    for w in pg.evaluate('window.__W'):
        if w['op'] == 'update': out += list(w['value'].keys())
        else: out.append(w['path'])
    return out
def val(pg, path):
    v = pg.evaluate(f"(()=>{{let n=window.__T;for(const k of '{path}'.split('/')){{if(!n)return null;n=n[k];}}return n===undefined?null:n;}})()")
    return json.loads(v) if isinstance(v, str) and v[:1] in '{[' else v

today = None
with sync_playwright() as pw:
    # ---------- old mode: nothing changes ----------
    b, pg, errs = open_app(pw)
    ck('old mode: the new mode is off without ?data=new', pg.evaluate('DATA_NEW') is False)
    pg.click('[data-act=tog][data-id=a]'); pg.wait_for_timeout(300)
    ps = paths(pg)
    ck('old mode: saves go only to recalData', ps and all(p.startswith('recalData/') for p in ps), ps)
    ck('old mode: the check-in lands in h3-log-Nina', 'recalData/h3-log-Nina' in ps, ps)
    ck('old mode: no errors', not errs, errs)
    b.close()

    # ---------- new mode ----------
    b, pg, errs = open_app(pw, '?data=new')
    wait_js(pg, 'DATA_NEW===true', timeout=5000)
    today = pg.evaluate('todayK()')
    ck('new mode: starts when signed in and in a group', pg.evaluate('DATA_NEW') is True)
    ck('new mode: the switch is remembered on this phone', pg.evaluate("localStorage.getItem('h3-data')") == 'new')
    ck('new mode: you are the name on your account', pg.evaluate('me') == 'Nina')
    ck('new mode: the people come from your groups', pg.evaluate('PEOPLE') == ['Nina', 'Kellye'], pg.evaluate('PEOPLE'))
    ck('new mode: the vote lives in your first group', pg.evaluate('NX.home') == 'coven')
    ck('new mode: your name is written where friends can read it', val(pg, 'users/uNina/shared/name') == 'Nina')
    ck('new mode: your shared and private habits are merged for you', sorted(pg.evaluate('Object.keys(D.habits.Nina)')) == ['a', 'b'])
    ck("new mode: Kellye's shared habit arrives", 'k1' in pg.evaluate('Object.keys(D.habits.Kellye||{})'))
    ck('new mode: both your habits show on Today', pg.locator('[data-act=tog][data-id=a]').count() == 1 and pg.locator('[data-act=tog][data-id=b]').count() == 1)
    pg.evaluate('window.__W.length=0')
    pg.click('[data-act=tog][data-id=a]'); pg.wait_for_timeout(250)
    pg.click('[data-act=tog][data-id=b]'); pg.wait_for_timeout(400)
    sl, pl, old = val(pg, 'users/uNina/shared/log') or {}, val(pg, 'users/uNina/priv/log') or {}, val(pg, 'recalData/h3-log-Nina') or {}
    ck('new mode: a shared habit check-in goes to the shared part', (sl.get(today) or {}).get('a') == 1, sl)
    ck('new mode: a private habit check-in stays out of the shared part', 'b' not in (sl.get(today) or {}), sl)
    ck('new mode: a private habit check-in goes to the private part', (pl.get(today) or {}).get('b') == 1, pl)
    ck('new mode: it still writes the old place too (until step 6)', (old.get(today) or {}).get('a') == 1 and (old.get(today) or {}).get('b') == 1, old)
    st, pt = val(pg, 'users/uNina/shared/ts') or {}, val(pg, 'users/uNina/priv/ts') or {}
    ck('new mode: done times split the same way', 'a' in (st.get(today) or {}) and 'b' not in (st.get(today) or {}) and 'b' in (pt.get(today) or {}), (st, pt))
    # make the private habit shared: its history moves to the shared part
    pg.evaluate("location.hash='#habit/b'"); pg.wait_for_timeout(400)
    btn = pg.locator('[data-act=hshare][data-v="1"]')
    ck('the habit page has the sharing switch', btn.count() >= 1)
    if btn.count(): btn.first.click(); pg.wait_for_timeout(400)
    sh, ph = val(pg, 'users/uNina/shared/habits') or {}, val(pg, 'users/uNina/priv/habits') or {}
    sl, pl = val(pg, 'users/uNina/shared/log') or {}, val(pg, 'users/uNina/priv/log') or {}
    ck('switching to shared moves the habit', 'b' in sh and 'b' not in ph, (list(sh), list(ph)))
    ck('switching to shared moves its check-ins with it', (sl.get(today) or {}).get('b') == 1 and 'b' not in (pl.get(today) or {}), (sl, pl))
    # vote, photos, the Worker's schedule
    pg.evaluate("(()=>{(D.vote.Nina||(D.vote.Nina={}))['2026-12-14']='walk';save('vote');})()"); pg.wait_for_timeout(200)
    ck('the vote is saved in the group', (val(pg, 'groups/coven/data/uNina/vote') or {}).get('2026-12-14') == 'walk')
    pg.evaluate("Promise.all([picSet('p1','data:image/jpeg;base64,AAAA',false),picSet('p1-t','data:image/jpeg;base64,AA',false),picSet('p2','data:image/jpeg;base64,BBBB',true)])"); pg.wait_for_timeout(200)
    ck('a private photo file goes to the private place', val(pg, 'pics/uNina/priv/p1') == 'data:image/jpeg;base64,AAAA' and val(pg, 'pics/uNina/shared/p1') is None)
    ck('a shared photo file goes to the shared place', val(pg, 'pics/uNina/shared/p2') == 'data:image/jpeg;base64,BBBB')
    ck('photo files still go to the old place too', val(pg, 'recalData/h3-pic-Nina-p1') == 'data:image/jpeg;base64,AAAA')
    pg.evaluate("(()=>{D.pic.Nina=Object.assign(D.pic.Nina||{},{p1:{day:todayK(),hid:'',cap:'',at:1,sh:false}});save('pic');})()"); pg.wait_for_timeout(200)
    ck('a private photo entry stays out of the shared index', 'p1' not in (val(pg, 'users/uNina/shared/pic') or {}) and 'p1' in (val(pg, 'users/uNina/priv/pic') or {}))
    pg.evaluate("PD.clear()")
    ck('your private photo reads back from the private place', pg.evaluate("picGet('Nina','p1')") == 'data:image/jpeg;base64,AAAA')
    pg.evaluate("picDel('p1')"); pg.wait_for_timeout(200)
    ck('deleting a photo removes the new files and the old ones', val(pg, 'pics/uNina/priv/p1') is None and val(pg, 'pics/uNina/priv/p1-t') is None and val(pg, 'recalData/h3-pic-Nina-p1') is None)
    pg.evaluate("_schedAt=0;_schedLast='';writeSched()"); pg.wait_for_timeout(300)
    ck("the Worker's schedule goes to the private part", isinstance(pg.evaluate("window.__T.users.uNina.priv&&window.__T.users.uNina.priv.sched"), str))
    # @mentions follow the people from the groups
    ck('@mentions know the group members', pg.evaluate("mentionsIn('hi @kellye')") == ['Kellye'])
    ck('new mode: no errors', not errs, errs)
    allw = pg.evaluate('window.__W'); seed_tree = seed()
    ps = paths(pg)
    bad = [p for p in ps if not (p.startswith('recalData/') or p.startswith('users/uNina/') or p.startswith('pics/uNina/') or p.startswith('groups/coven/data/uNina/'))]
    ck('new mode writes only your own places', not bad, bad)
    b.close()

    # every new-mode write must pass the real rules, as Nina
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': seed_tree, 'writes': allw}, f); fn = f.name
    js = r"""
const path=require('path');const t=require(path.join(process.argv[1],'node_modules','targaryen'));
const rules=require(path.join(process.argv[2],'firebase-rules.json'));const {seed,writes}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let data=seed,bad=[],n=0;
for(const w of writes){const db=t.database(rules,data).as({uid:'uNina'});let r;
  if(w.op==='update'){const ups={};for(const k in w.value){if(!k.startsWith('recalData/'))ups['/'+k]=w.value[k];}if(!Object.keys(ups).length)continue;r=db.update('/',ups);}
  else{if(w.path.startsWith('recalData/'))continue;r=w.op==='remove'?db.write(w.path,null):db.write(w.path,w.value);}
  n++;if(!r.allowed)bad.push(w.op+' '+(w.path||Object.keys(w.value).join(',')));else data=r.newDatabase.snapshot('/').val();}
console.log(JSON.stringify({bad,n}));
"""
    r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), fn], capture_output=True, text=True)
    try: out = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: out = {'bad': ['no result'], 'n': 0}
    ck('every new-mode write passes firebase-rules.json', r.returncode == 0 and not out['bad'] and out['n'] >= 10, (out, r.stderr[-300:]))

    # ---------- the new mode falls back to the old one when it can't start ----------
    for label, user, tree in [('not signed in', None, None), ('no group yet', 'uNina', seed(groups=False)), ('no account record', 'uNina', seed(nina_rec=False))]:
        b, pg, errs = open_app(pw, '?data=new', user=user, tree=tree)
        pg.wait_for_timeout(600)
        pg.click('[data-act=tog][data-id=a]'); pg.wait_for_timeout(300)
        ps = paths(pg)
        ck(f'{label}: stays on the old mode', pg.evaluate('DATA_NEW') is False and pg.evaluate('PEOPLE') == ['Nina', 'Kellye', 'Lauren', 'Carolina'])
        ck(f'{label}: saves still work, in the old place only', ps and all(p.startswith('recalData/') for p in ps), ps)
        ck(f'{label}: no errors', not errs, errs)
        b.close()

    # ?data=old turns it off again
    b, pg, errs = open_app(pw, '?data=new'); wait_js(pg, 'DATA_NEW===true', timeout=5000); b.close()
    b, pg, errs = open_app(pw, '?data=old')
    ck('?data=old turns the new mode off (and pins this phone to the old mode, t_dataswitch.py)', pg.evaluate('DATA_NEW') is False and pg.evaluate("localStorage.getItem('h3-data')") == 'old')
    b.close()

print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
