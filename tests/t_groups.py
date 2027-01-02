"""Group pages (two groups, step 4 part two, Dec 2026; approved as drawn by Nina Dec 15). Only the new data mode knows
groups. One group: a Groups row in Settings and the Groups page, nothing else changes. Two groups and up: a group row on
The Tea (All plus each group, narrowing the feed to that group's people) and on Standings (one group at a time, no All).
The old mode shows none of it. Runs on a fake Firebase and a fake sign-in inside the page. Never touches the real database."""
import os, sys, json, datetime
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.abspath(os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html')))
SHOTS = os.environ.get('SHOTS')
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if ok: print('PASS', name)
    else: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:400])

J = json.dumps
TODAY = datetime.date.today().isoformat()
PROF = {'setup': True, 'big3': {'sun': 'Aquarius', 'moon': '', 'rising': ''}}
def hab(i, n): return {'id': i, 'name': n, 'type': 'yesno', 'days': [1]*7, 'shared': True, 'created': 1, 'createdDay': '2026-11-01'}
def person(name, hid, hname, groups):
    return {'person': name, 'at': 1, 'groups': groups,
            'shared': {'name': name, 'habits': J({hid: hab(hid, hname)}), 'log': J({TODAY: {hid: 1}}), 'prof': J({'setup': True})}}

def seed(two=True):
    g = {'coven': {'info': {'name': 'the coven', 'by': 'uNina', 'at': 1},
                   'members': {'uNina': {'seat': '1', 'code': 'COVENABC', 'at': 1}, 'uKellye': {'seat': '2', 'code': 'COVENABC', 'at': 2}},
                   'seats': {'1': 'uNina', '2': 'uKellye'}}}
    users = {'uNina': {'person': 'Nina', 'at': 1, 'groups': {'coven': 1}, 'shared': {'name': 'Nina', 'habits': J({'a': hab('a', 'Move')}), 'prof': J(PROF)}},
             'uKellye': person('Kellye', 'k1', 'Swim', {'coven': 2})}
    if two:
        g['sage'] = {'info': {'name': 'sagechicks', 'by': 'uNina', 'at': 2},
                     'members': {'uErin': {'seat': '2', 'code': 'SAGEABCD', 'at': 3}, 'uNina': {'seat': '1', 'code': 'SAGEABCD', 'at': 2}},
                     'seats': {'1': 'uNina', '2': 'uErin'}}
        users['uNina']['groups']['sage'] = 2
        users['uErin'] = person('Erin', 'e1', 'Run', {'sage': 3})
    return {'claims': {'Nina': 'uNina', 'Kellye': 'uKellye'}, 'groups': g, 'users': users, 'recalData': {}}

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


def open_app(pw, tree, query='?data=new', width=390, hash='#today'):
    b = pw.chromium.launch(); ctx = b.new_context(viewport={'width': width, 'height': 844}, device_scale_factor=2 if SHOTS else 1); pg = ctx.new_page()
    errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    def handler(route):
        u = route.request.url
        if 'firebase-app-compat' in u: route.fulfill(status=200, content_type='application/javascript', body=STUB)
        elif u.startswith('http'):
            if 'firebasejs' in u: route.fulfill(status=200, content_type='application/javascript', body='')
            else: route.abort()
        else: route.continue_()
    pg.route('**/*', handler)
    pg.add_init_script("localStorage.setItem('h3-invites-test','1');window.__SEED=%s;window.__USER='uNina';localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3-claimed:Nina','1');localStorage.setItem('h3c-prof-Nina',%s);"
                       % (J(J(tree)), J(J(PROF))))
    pg.goto('file://' + APP + query + hash); pg.wait_for_timeout(1200)
    return b, pg, errs

def go(pg, h):
    pg.evaluate(f"location.hash='{h}'"); pg.wait_for_timeout(400)
def shot(pg, name):
    if SHOTS:
        pg.add_style_tag(content='*{animation:none!important;transition:none!important}')
        pg.screenshot(path=os.path.join(SHOTS, name + '.png'))
def lately(pg): return pg.evaluate("(document.querySelector('.lately')||{}).innerText||''")
def rows(pg): return pg.evaluate("[...document.querySelectorAll('#race .nm u')].map(a=>a.textContent)")
def grow(pg): return pg.evaluate("[...document.querySelectorAll('.seg.grow button')].map(b=>b.textContent+(b.classList.contains('on')?'*':''))")

with sync_playwright() as pw:
    # ---------- the old mode: no groups anywhere ----------
    b, pg, errs = open_app(pw, seed(), query='?data=old')
    go(pg, '#me/settings')
    ck('old mode: no Groups row in Settings', 'Manage' not in pg.inner_text('.body'))
    go(pg, '#groups')
    ck('old mode: #groups falls back to Settings', pg.locator('.gcard').count() == 0 and 'Birth chart' in pg.inner_text('.body'))
    go(pg, '#coven')
    ck('old mode: no group row on The Tea', pg.locator('.seg.grow').count() == 0)
    ck('old mode: no errors', not errs, errs)
    b.close()

    # ---------- one group: Settings row and the Groups page only ----------
    b, pg, errs = open_app(pw, seed(two=False))
    ck('one group: the new mode is running', pg.evaluate('DATA_NEW') is True)
    go(pg, '#coven')
    ck('one group: no group row on The Tea', pg.locator('.seg.grow').count() == 0)
    go(pg, '#standings')
    ck('one group: no group row on Standings', pg.locator('.seg.grow').count() == 0)
    go(pg, '#me/settings')
    row = pg.locator('a.mrow[href="#people"]')
    ck('one group: Settings has a Groups row', row.count() == 1)
    ck('one group: the row names the group and says Manage', row.count() == 1 and 'the coven' in row.inner_text() and 'MANAGE' in row.inner_text().upper())
    t = pg.inner_text('.body')
    ck('one group: Groups sits after Notifications and before Vibe checks', t.find('Notifications') < t.find('Groups') < t.find('Vibe checks'), t[:300])
    row.click(); pg.wait_for_timeout(400)
    ck('one group: Manage opens Your people (Release A, Dec 2026)', pg.evaluate('location.hash') == '#people' and pg.locator('.gcard').count() == 1)
    t = pg.inner_text('.body')
    ck('Your people: the card has the group name, the count and the names in seat order', 'the coven' in t and '2 people' in t and 'Nina, Kellye' in t, t)
    ck('Your people: overlapped faces, one per person', pg.locator('.gcard .gfaces .av').count() == 2)
    ck('Your people: a face with no photo is the italic serif monogram', pg.evaluate("(()=>{const c=getComputedStyle(document.querySelector('.gfaces .av'));return c.fontStyle==='italic'&&/Instrument Serif/.test(c.fontFamily);})()"))
    ck('Your people: the Me tab stays lit', pg.locator('nav a.on, nav .on').count() >= 1 and 'ME' in pg.inner_text('nav .on').upper())
    ck('Your people: Back goes to Settings', pg.locator('.top a.link').get_attribute('href') == '#me/settings')
    shot(pg, 'groups-one')
    ck('one group: no errors', not errs, errs)
    b.close()

    # ---------- two groups ----------
    b, pg, errs = open_app(pw, seed())
    ck('two groups: everyone from both groups is in PEOPLE, by permanent key', sorted(pg.evaluate('PEOPLE')) == ['Kellye', 'Nina', 'uErin'] and pg.evaluate("named('uErin')") == 'Erin', pg.evaluate('PEOPLE'))
    go(pg, '#coven')
    ck('The Tea: the group row reads All, then each group', grow(pg) == ['All*', 'the coven', 'sagechicks'], grow(pg))
    ck('The Tea: the group row sits right under The Tea, Standings, Photos', pg.evaluate("document.querySelector('.seg.grow').previousElementSibling.textContent.includes('Standings')"))
    l = lately(pg)
    ck('The Tea, All: Kellye and Erin both show', 'Kellye' in l and 'Erin' in l, l[:300])
    shot(pg, 'tea-all')
    pg.click('.seg.grow button:has-text("sagechicks")'); pg.wait_for_timeout(300)
    l = lately(pg)
    ck('The Tea, sagechicks: only that group\'s people', 'Erin' in l and 'Kellye' not in l, l[:300])
    ck('The Tea, sagechicks: the chip is on', grow(pg) == ['All', 'the coven', 'sagechicks*'], grow(pg))
    shot(pg, 'tea-sage')
    pg.click('.seg.grow button:has-text("the coven")'); pg.wait_for_timeout(300)
    l = lately(pg)
    ck('The Tea, the coven: Kellye, not Erin', 'Kellye' in l and 'Erin' not in l, l[:300])
    pg.click('.seg.grow button:has-text("All")'); pg.wait_for_timeout(300)
    ck('The Tea: All brings everyone back', 'Kellye' in lately(pg) and 'Erin' in lately(pg))
    go(pg, '#standings')
    ck('Standings: one group at a time, no All, the first group on', grow(pg) == ['the coven*', 'sagechicks'], grow(pg))
    ck('Standings, the coven: Nina and Kellye only', sorted(rows(pg)) == ['Kellye', 'Nina'], rows(pg))
    pg.click('.seg.grow button:has-text("sagechicks")'); pg.wait_for_timeout(300)
    ck('Standings, sagechicks: Nina and Erin only', sorted(rows(pg)) == ['Erin', 'Nina'], rows(pg))
    shot(pg, 'standings-sage')
    go(pg, '#me/settings')
    ck('Settings: the row lists both groups', 'the coven, sagechicks' in pg.inner_text('a.mrow[href="#people"]'))
    shot(pg, 'settings')
    go(pg, '#groups')
    t = pg.inner_text('.body')
    ck('Groups page: one card per group', pg.locator('.gcard').count() == 2 and 'Nina, Erin' in t and 'Nina, Kellye' in t, t)
    shot(pg, 'groups-two')
    ck('two groups: no errors', not errs, errs)
    b.close()

    # ---------- narrow phone: the group row and the page fit ----------
    b, pg, errs = open_app(pw, seed(), width=360)
    for h in ['#coven', '#standings', '#groups', '#me/settings']:
        go(pg, h)
        ck(f'360px {h}: no sideways scroll', pg.evaluate('document.documentElement.scrollWidth<=innerWidth'))
    b.close()

print('t_groups.py: %d checks, %d failed' % (checks, fails))
raise SystemExit(1 if fails else 0)
