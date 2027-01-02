"""A vote for each group (Jan 2027): one tap counts in every group you are in, each group counts only its own people, and the coven's votes and
check-offs stay exactly as they were. Nina and Lauren are in the coven and in sagechicks. Every write is replayed against firebase-rules.json.
Runs on a fake Firebase and a fake sign-in inside the page. Never touches the real database."""
import os, sys, json, subprocess, tempfile, datetime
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
PROF = J({'setup': True, 'big3': {'sun': 'Aquarius', 'moon': '', 'rising': ''}})
HAB = J({'a': {'id': 'a', 'name': 'Move', 'type': 'yesno', 'days': [1]*7, 'shared': True, 'created': 1, 'createdDay': '2026-11-05'}})
COVEN, SAGE = ['Nina', 'Kellye', 'Lauren', 'Carolina'], ['Nina', 'Lauren', 'Erin', 'Olivia']
WK, NEXT, LAST = '2027-01-11', '2027-01-18', '2027-01-04'   # the clock is on Wednesday, January 13
OLD = {'2026-11-10': {'_coven_2026-11-09': 1, 'a': 1}, '2027-01-05': {'_coven_2027-01-04': 1}}
def seed(coven=None, sage=None, late=()):
    """coven and sage: {person: {week: pick}}. late: people who joined the coven after sagechicks."""
    G = {}
    for g, who, votes in (('coven', COVEN, coven), ('sage22', SAGE, sage)):
        G[g] = {'info': {'name': 'The coven' if g == 'coven' else 'sagechicks', 'by': 'uNina', 'at': 1},
                'members': {'u' + p: {'seat': str(i + 1), 'code': g.upper()[:3] + 'ABCDE', 'at': 1} for i, p in enumerate(who)},
                'seats': {str(i + 1): 'u' + p for i, p in enumerate(who)},
                'data': {'u' + p: {'vote': J(v)} for p, v in (votes or {}).items()}}
    every = list(dict.fromkeys(COVEN + SAGE))
    return {'claims': {p: 'u' + p for p in COVEN}, 'codes': {'COVABCDE': {'g': 'coven', 'n': 'x'}, 'SAGABCDE': {'g': 'sage22', 'n': 'x'}}, 'groups': G, 'recalData': {},
            'friends': {'u' + p: {'u' + q: {'via': 'coven', 'at': 1} for q in every if q != p and any(p in g and q in g for g in (COVEN, SAGE))} for p in every},
            'users': {'u' + p: {'name': p, 'at': 1, 'groups': {g: (3 if g == 'coven' and p in late else 2 if g == 'sage22' else 1) for g, who in (('coven', COVEN), ('sage22', SAGE)) if p in who},
                                'shared': {'name': p, 'habits': HAB, 'prof': PROF, **({'log': J(OLD)} if p == 'Nina' else {})}} for p in every}}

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
    pg.add_init_script(BREW_SEED); pg.clock.install(time=datetime.datetime(2027, 1, 13, 15, 0))
    pg.add_init_script("window.__SEED=%s;window.__USER=%s;localStorage.setItem('h3-whoami',%s);" % (J(J(tree)), J('u' + person), J(person if person in COVEN else 'u' + person)))
    pg.goto('file://' + APP + '?data=new' + hash)
    wait_js(pg, 'DATA_NEW===true&&loaded', timeout=8000); pg.wait_for_timeout(500)
    return b, pg, errs


def vote(t, g, p): return json.loads((((t['groups'][g].get('data') or {}).get('u' + p) or {}).get('vote')) or '{}')
WRITES = []
def done(b, pg, errs, name):
    ck(name + ': no errors', not errs, errs); t = pg.evaluate('window.__T'); WRITES.append(pg.evaluate('window.__W')); b.close(); return t
tiles = "[...document.querySelectorAll('.covdeck [data-act=cov]')].map(e=>[e.dataset.id,e.closest('.htile').querySelector('.name2').textContent,e.closest('.htile').querySelector('.small').textContent]).filter(x=>x[0].startsWith('_coven_'))"
faces = "Object.fromEntries([...document.querySelectorAll('.wkpick')].map(e=>[e.dataset.id,[...e.querySelectorAll('.av')].map(x=>x.textContent).join('')]))"
CID, SID = '_coven_' + WK, '_coven_' + WK + ':sage22'

with sync_playwright() as pw:
    hist = {'2026-11-16': 'tidy', LAST: 'phone'}
    # ---------- one tap, both groups ----------
    b, pg, errs = open_app(pw, 'Nina', seed({'Nina': hist, 'Kellye': {NEXT: 'water'}, 'Lauren': {NEXT: 'walk'}}, {'Erin': {NEXT: 'walk'}, 'Olivia': {NEXT: 'tidy'}}), '#coven')
    ck("everyone you know is on the picks, once", pg.evaluate(faces) == {'phone': '', 'walk': 'LE', 'tidy': 'O', 'water': 'K'}, pg.evaluate(faces))
    pg.locator('.wkpick[data-id=walk]').click(); pg.wait_for_timeout(700)
    if os.environ.get('SHOTS'): pg.screenshot(path='/tmp/gv_coven.png')
    ck('the vote closes to one line', pg.locator('.wkline').count() == 1); pg.locator('.wkline').click(); pg.wait_for_timeout(200)
    ck('your face lands on it', pg.evaluate(faces)['walk'] == 'LEN', pg.evaluate(faces))
    t = pg.evaluate('window.__T')
    ck("the coven has the vote, and the older ones are untouched", vote(t, 'coven', 'Nina') == {**hist, NEXT: 'walk'}, vote(t, 'coven', 'Nina'))
    ck("sagechicks has only this vote, none of the coven's older ones", vote(t, 'sage22', 'Nina') == {NEXT: 'walk'}, vote(t, 'sage22', 'Nina'))
    ck('the old copy follows the coven', json.loads(t['recalData']['h3-vote-Nina']) == {**hist, NEXT: 'walk'})
    pg.locator('.wkpick[data-id=water]').click(); pg.wait_for_timeout(700)
    t = done(b, pg, errs, 'voting')
    ck('changing your mind changes both', vote(t, 'coven', 'Nina')[NEXT] == vote(t, 'sage22', 'Nina')[NEXT] == 'water')
    ck("nobody else's vote is touched", vote(t, 'coven', 'Kellye') == {NEXT: 'water'} and vote(t, 'sage22', 'Erin') == {NEXT: 'walk'})

    # ---------- a vote from an app that only knew the coven ----------
    b, pg, errs = open_app(pw, 'Nina', seed({'Nina': {**hist, NEXT: 'tidy'}}, {}))
    pg.wait_for_timeout(600); t = done(b, pg, errs, 'evening out')
    ck('an open vote is carried to the other group, and only that one', vote(t, 'sage22', 'Nina') == {NEXT: 'tidy'} and vote(t, 'coven', 'Nina') == {**hist, NEXT: 'tidy'}, vote(t, 'sage22', 'Nina'))

    # ---------- the groups agree: one card ----------
    agree = seed({'Nina': {WK: 'walk'}, 'Lauren': {WK: 'walk'}, 'Kellye': {WK: 'water'}}, {'Nina': {WK: 'walk'}, 'Lauren': {WK: 'walk'}, 'Olivia': {WK: 'tidy'}})
    b, pg, errs = open_app(pw, 'Nina', agree)
    x = pg.evaluate(tiles)
    ck('one card for both', len(x) == 1 and x[0][:2] == [CID + ' ' + SID, '10 minute walk outside'], x)
    pg.locator('.covdeck [data-act=cov]').first.click(); pg.wait_for_timeout(500)
    x = pg.evaluate(tiles)
    ck('it waits on everyone in both', x[0][2] == 'Nina is done. Waiting on Kellye, Lauren, Carolina, Erin and Olivia.', x)
    log = json.loads(pg.evaluate('window.__T')['users']['uNina']['shared']['log'])
    ck('one tap checks off both, where friends can read it', log['2027-01-13'] == {CID: 1, SID: 1}, log)
    ck('older coven check-offs are exactly as they were', all(log.get(d) == r for d, r in OLD.items()), log)
    ids = pg.evaluate("buildFeed().map(x=>x.id).filter(x=>/vote/.test(x))")
    ck('The Tea says it once', ids == ['vote:' + WK], ids)
    if os.environ.get('SHOTS'): pg.evaluate("document.querySelector('.covsec').scrollIntoView({block:'center'})"); pg.screenshot(path='/tmp/gv_agree.png')
    pts = pg.evaluate("myGroups().map(g=>[g.id,pointsFor(me,'2027-01-13','2027-01-13',g).pts,pointsFor(me,'2026-11-10','2026-11-10',g).pts])")
    ck('in each standings it scores once, and older coven days score as before', pts == [['coven', 10, 20], ['sage22', 10, 10]], pts)
    pg.evaluate("location.hash='#standings'"); pg.wait_for_timeout(300)
    ck('the standings open on the coven, and its points are not doubled', pg.evaluate("document.querySelector('.rank').textContent").count('10') == 1, pg.evaluate("document.querySelector('.rank').textContent"))
    pg.evaluate("location.hash='#today'"); pg.wait_for_timeout(300)
    t = pg.evaluate('window.__T')
    pg.locator('.covdeck [data-act=cov]').first.click(); pg.wait_for_timeout(500)
    ck('tapping again takes both back', '2027-01-13' not in json.loads(pg.evaluate('window.__T')['users']['uNina']['shared']['log']))
    done(b, pg, errs, 'agree')
    for who, sees in (('Kellye', 'Nina is done. Waiting on Kellye, Lauren and Carolina.'), ('Erin', 'Nina is done. Waiting on Erin, Lauren and Olivia.')):
        b, pg, errs = open_app(pw, who, t)
        x = pg.evaluate(tiles)
        ck(f'{who} sees only their own group on it', len(x) == 1 and sorted(x[0][2].replace('.', '').replace(',', '').split()) == sorted(sees.replace('.', '').replace(',', '').split()), x)
        done(b, pg, errs, who)

    # ---------- the groups split: two cards ----------
    b, pg, errs = open_app(pw, 'Nina', seed({'Kellye': {WK: 'water'}}, {'Erin': {WK: 'walk'}}))
    x = pg.evaluate(tiles)
    ck('two cards, each with its own people', [y[:2] for y in x] == [[CID, 'Drink a full glass first thing'], [SID, '10 minute walk outside']], x)
    pg.locator('.covdeck [data-act=cov]').nth(1).click(); pg.wait_for_timeout(500)
    x = pg.evaluate(tiles)
    ck('a tap checks off only that one', x[0][2].startswith('Nobody') and x[1][2] == 'Nina is done. Waiting on Lauren, Erin and Olivia.', x)
    ck('the ring counts both', pg.locator('.covsec .cring').text_content().strip() == '1/3')
    f = pg.evaluate("buildFeed().filter(x=>/vote/.test(x.id)).map(x=>[x.id,x.who,x.text])")
    ck('The Tea has both results', sorted(f) == sorted([['vote:' + WK, 'The coven', ' has spoken. This week is Drink a full glass first thing.'], ['vote:' + WK + ':sage22', 'Sagechicks', ' has spoken. This week is 10 minute walk outside.']]), f)
    if os.environ.get('SHOTS'): pg.evaluate("document.querySelector('.covsec').scrollIntoView({block:'center'})"); pg.screenshot(path='/tmp/gv_split.png')
    done(b, pg, errs, 'split')

    # ---------- a new group, before its first vote ----------
    new = seed({'Nina': {LAST: 'tidy'}}, {})
    b, pg, errs = open_app(pw, 'Nina', new)
    x = pg.evaluate(tiles)
    ck("only the coven's habit, and it waits on the coven alone", len(x) == 1 and x[0][:2] == [CID, 'Tidy 10 minutes'] and pg.evaluate("weekHabits(weekStart(todayK()))[0].people.length") == 4, x)
    done(b, pg, errs, 'new group')
    b, pg, errs = open_app(pw, 'Erin', new)
    ck('someone in the new group sees no shared habit yet, and nothing about the coven', pg.evaluate(tiles) == [] and pg.evaluate("buildFeed().filter(x=>/vote/.test(x.id)).length") == 0, pg.evaluate(tiles))
    pg.evaluate("location.hash='#coven'"); pg.wait_for_timeout(300)
    pg.locator('.wkpick[data-id=tidy]').click(); pg.wait_for_timeout(500)
    t = done(b, pg, errs, 'Erin')
    ck("Erin's vote goes to sagechicks and nowhere else", vote(t, 'sage22', 'Erin') == {NEXT: 'tidy'} and vote(t, 'coven', 'Erin') == {} and not any('vote' in k for k in t['recalData']), t['recalData'].keys())

    # ---------- someone who joined sagechicks before the coven ----------
    b, pg, errs = open_app(pw, 'Lauren', seed({}, {}, late=['Lauren']), '#coven')
    ck('the coven is still the home of the vote', pg.evaluate('NX.home') == 'coven')
    pg.locator('.wkpick[data-id=phone]').click(); pg.wait_for_timeout(500)
    t = done(b, pg, errs, 'Lauren'); ck('and both groups get it', vote(t, 'coven', 'Lauren') == vote(t, 'sage22', 'Lauren') == {NEXT: 'phone'})

# ---------- the published rules allow every one of these saves ----------
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': seed(), 'writes': WRITES}, f); fn = f.name
js = r"""
const path=require('path');const t=require(path.join(process.argv[1],'node_modules','targaryen'));
const rules=require(path.join(process.argv[2],'firebase-rules.json'));const {seed,writes}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let bad=[],n=0;for(const ws of writes)for(const w of ws){const m=/^groups\/[^/]+\/data\/([^/]+)\/vote$/.exec(w.path||'');if(!m)continue;n++;if(!t.database(rules,seed).as({uid:m[1]}).write('/'+w.path,w.value).allowed)bad.push(w.path);}
const k=t.database(rules,seed);
console.log(JSON.stringify({bad,n,kellye:k.as({uid:'uKellye'}).read('groups/sage22/data/uErin/vote').allowed,forge:k.as({uid:'uErin'}).write('/groups/coven/data/uErin/vote','{}').allowed}));
"""
r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), fn], capture_output=True, text=True)
try: out = json.loads(r.stdout.strip().splitlines()[-1])
except Exception: out = {}
ck('the rules allow every vote, with no change', out.get('bad') == [] and out.get('n', 0) >= 8, (out, r.stderr[-300:]))
ck("the rules keep each group's votes to its own people", out.get('kellye') is False and out.get('forge') is False, out)
print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
