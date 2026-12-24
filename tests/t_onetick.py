"""One tick at a time (Dec 21, 2026): a check-in changes one entry in the latest saved record, never the whole log, so a screen that
has not caught up cannot erase a tick made on another device (the iPhone app). The fake database here has a line that can drop:
while it is down the page hears nothing and its saves wait, and a transaction starts from what the page last heard, as Firebase's does.
Never touches the real database."""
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
def hab(i, name, shared, **k): return dict({'id': i, 'name': name, 'type': 'yesno', 'target': 1, 'step': 1, 'unit': '', 'days': [1]*7, 'shared': shared, 'created': 1, 'createdDay': '2026-11-05'}, **k)
PROF = J({'setup': True, 'big3': {'sun': 'Aquarius', 'moon': '', 'rising': ''}})
def seed(**over):
    sh = {'name': 'Nina', 'prof': PROF, 'habits': J({'a': hab('a', 'Move', True), 'w': hab('w', 'Water', True, type='number', target=48, step=8, unit='oz')}), 'log': J({'2026-12-01': {'a': 1, 'gone': 1}})}
    pr = {'habits': J({'b': hab('b', 'Secret thing', False)}), 'log': J({'2026-12-01': {'b': 1}})}
    sh.update(over.get('shared', {})); pr.update(over.get('priv', {}))
    return {'groups': {'coven': {'info': {'name': 'The coven', 'by': 'uNina', 'at': 1}, 'members': {'uNina': {'seat': '1', 'code': 'COVENABC', 'at': 1}}, 'seats': {'1': 'uNina'}}},
            'codes': {'COVENABC': {'g': 'coven', 'n': 'The coven'}}, 'claims': {'Nina': 'uNina'},
            'users': {'uNina': {'person': 'Nina', 'at': 1, 'groups': {'coven': 1}, 'shared': sh, 'priv': pr}}, 'recalData': {}}
STUB = r"""
(function(){
  const T = window.__T = JSON.parse(window.__SEED), W = window.__W = [], L = [], Q = [], heard = {}; let up = true;
  const parts = p => String(p || '').split('/').filter(Boolean), cl = v => v === undefined || v === null ? null : JSON.parse(JSON.stringify(v));
  const get = p => { let n = T; for (const k of parts(p)) { if (n == null || typeof n !== 'object') return null; n = n[k]; } return cl(n); };
  const put = (p, v) => { const ks = parts(p); let n = T; for (let i = 0; i < ks.length - 1; i++) { if (typeof n[ks[i]] !== 'object' || n[ks[i]] === null) n[ks[i]] = {}; n = n[ks[i]]; } if (v === null) delete n[ks[ks.length - 1]]; else n[ks[ks.length - 1]] = cl(v); };
  const snap = v => ({ val: () => v, exists: () => v !== null });
  const tell = l => { const v = get(l.p); if (J(v) === J(heard[l.p])) return; heard[l.p] = v; l.cb(snap(v)); };
  const J = JSON.stringify, fire = () => setTimeout(() => { if (up) L.forEach(tell); }, 0);
  const send = (job, at) => new Promise((res, rej) => { const go = () => setTimeout(() => { let r, bad; try { r = job(); } catch (e) { bad = e; } if (up) L.filter(l => l.p === at).forEach(tell); fire(); bad ? rej(bad) : res(r); }, 5); if (up) go(); else Q.push(go); });
  const no = p => { if (window.__REFUSE && p.includes(window.__REFUSE)) throw new Error('PERMISSION_DENIED'); };
  window.__line = on => { up = on; if (on) { Q.splice(0).forEach(f => f()); setTimeout(fire, 20); } };
  window.__phone = (p, day, hid, v) => { const r = JSON.parse(get(p) || '{}'); (r[day] || (r[day] = {}))[hid] = v; if (v === null) delete r[day][hid]; put(p, J(r)); fire(); };
  const ref = p => ({
    once() { return Promise.resolve(snap(get(p))); }, off() {},
    on(ev, cb) { const l = { p, cb }; L.push(l); setTimeout(() => { heard[p] = get(p); cb(snap(heard[p])); }, 0); },
    set(v) { return send(() => { no(p); W.push({ op: 'set', path: p, value: v }); put(p, v); }); },
    remove() { return send(() => { W.push({ op: 'set', path: p, value: null }); put(p, null); }); },
    update(o) { return send(() => { for (const k in o) no(k); W.push({ op: 'update', value: o }); for (const k in o) put(k, o[k]); }); },
    transaction(fn, done, local) { // starts from what this page last heard; a newer saved value makes it run again
      if (local !== false) throw new Error('a tick must not show a half-made record');
      return send(() => { no(p); if (window.__DROP) { window.__DROP--; if (window.__LANDED) put(p, fn(get(p))); throw new Error('disconnect'); }
        let cur = heard[p] === undefined ? null : heard[p], out = fn(cl(cur));
        if (out !== undefined && J(cur) !== J(get(p))) { window.__AGAIN = (window.__AGAIN || 0) + 1; out = fn(get(p)); }
        if (out === undefined) return { committed: false };
        W.push({ op: 'set', path: p, value: out }); put(p, out); return { committed: true }; }, p); }
  });
  const user = { uid: 'uNina', providerData: [{ providerId: 'google.com' }] };
  const auth = { currentUser: user, onAuthStateChanged(cb) { setTimeout(() => cb(user), 0); return () => {}; }, signOut() { return Promise.resolve(); } };
  window.firebase = { initializeApp() {}, database() { return { ref }; }, auth() { return auth; }, messaging() { return { getToken() { return Promise.resolve(null); }, onMessage() {} }; } };
  firebase.auth.GoogleAuthProvider = function () {}; firebase.database.ServerValue = { TIMESTAMP: 1 };
})();
"""
WR = []
def open_app(br, tree=None, init=''):
    pg = br.new_context(viewport={'width': 390, 'height': 844}).new_page(); pg.errs = []
    pg.on('pageerror', lambda e: pg.errs.append(str(e)))
    def handler(route):
        u = route.request.url
        if 'firebase-app-compat' in u: route.fulfill(status=200, content_type='application/javascript', body=STUB)
        elif 'firebasejs' in u: route.fulfill(status=200, content_type='application/javascript', body='')
        elif u.startswith('http'): route.abort()
        else: route.continue_()
    pg.route('**/*', handler); pg.add_init_script(BREW_SEED)
    pg.add_init_script("window.__SEED=%s;localStorage.setItem('h3-whoami','Nina');%s" % (J(J(tree or seed())), init))
    pg.goto('file://' + APP + '?data=new#today'); wait_js(pg, 'DATA_NEW===true&&loaded', timeout=8000); pg.wait_for_timeout(500)
    return pg
def rec(pg, path):
    v = pg.evaluate("p=>p.split('/').reduce((n,k)=>n&&n[k],window.__T)||null", path)
    return json.loads(v) if v else {}
S, P, O = 'users/uNina/shared/', 'users/uNina/priv/', 'recalData/h3-'
def close(name, pg, idle=True):
    ck(name + ': no errors, nothing left saving', not pg.errs and (not idle or pg.evaluate('pending') == 0), (pg.errs, pg.evaluate('pending')))
    WR.append(pg.evaluate('window.__W')); pg.context.close()
def tap(pg, act, hid): pg.locator(f'[data-act={act}][data-id={hid}]').first.click()

with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = open_app(br); t = pg.evaluate('todayK()')
    pg.evaluate('__line(false)'); pg.evaluate("([p,d])=>__phone(p,d,'a',1)", [S+'log', t])
    tap(pg, 'tog', 'b'); pg.wait_for_timeout(150)
    ck('a tap shows straight away, even with no line', pg.evaluate("val('Nina','b',todayK())") == 1)
    pg.evaluate('__line(true)'); pg.wait_for_timeout(500)
    ck("a screen that was asleep keeps the other device's tick", rec(pg, S+'log').get(t, {}).get('a') == 1, rec(pg, S+'log'))
    ck('and saves its own', rec(pg, P+'log').get(t, {}).get('b') == 1, rec(pg, P+'log'))
    ck('both show on screen', pg.evaluate("val('Nina','a',todayK())+val('Nina','b',todayK())") == 2)
    ck('the old copy ends up with both (the push Worker reads it)', rec(pg, O+'log-Nina').get(t) == {'a': 1, 'b': 1}, rec(pg, O+'log-Nina').get(t))
    ck('an entry for a habit it does not know is left alone', rec(pg, S+'log')['2026-12-01'] == {'a': 1, 'gone': 1})
    ck('the private tick never reaches the shared part', 'b' not in J(rec(pg, S+'log')) and 'b' not in rec(pg, S+'ts').get(t, {}))
    close('asleep', pg)

    # water: both devices count
    pg = open_app(br); pg.evaluate('__line(false)'); pg.evaluate("([p,d])=>__phone(p,d,'w',24)", [S+'log', t])
    tap(pg, 'pour', 'w'); pg.wait_for_timeout(100); pg.evaluate('__line(true)'); pg.wait_for_timeout(500)
    ck('24 oz on one device and a pour on the other is 32', rec(pg, S+'log')[t]['w'] == 32, rec(pg, S+'log'))
    ck('the change ran again on the newer record', (pg.evaluate('window.__AGAIN') or 0) >= 1)
    ck('no done time before the goal', 'w' not in rec(pg, S+'ts').get(t, {}))
    pg.evaluate('__line(false)'); pg.evaluate("([p,d])=>__phone(p,d,'w',40)", [S+'log', t]); tap(pg, 'pour', 'w'); pg.wait_for_timeout(100); pg.evaluate('__line(true)'); pg.wait_for_timeout(600)
    ck('it stops at the goal', rec(pg, S+'log')[t]['w'] == 48, rec(pg, S+'log'))
    ck('reaching the goal with the other device still saves a done time', rec(pg, S+'ts').get(t, {}).get('w', 0) > 1e12, rec(pg, S+'ts'))
    tap(pg, 'unpour', 'w'); pg.wait_for_timeout(400)
    ck('Oops, undo takes one step off and clears the done time', rec(pg, S+'log')[t]['w'] == 40 and 'w' not in rec(pg, S+'ts').get(t, {}), (rec(pg, S+'log'), rec(pg, S+'ts')))
    close('water', pg)

    # quick taps
    pg = open_app(br); pg.evaluate("for(let i=0;i<4;i++)document.querySelector('[data-act=pour][data-id=w]').click();document.querySelector('[data-act=tog][data-id=a]').click()"); pg.wait_for_timeout(500)
    ck('quick taps all count', rec(pg, S+'log')[t] == {'w': 32, 'a': 1}, rec(pg, S+'log')); tap(pg, 'tog', 'a'); pg.wait_for_timeout(300)
    ck('unticking removes the entry and its done time', 'a' not in rec(pg, S+'log')[t] and 'a' not in rec(pg, S+'ts').get(t, {}))
    close('quick taps', pg)

    # the line drops while saving
    for landed in (0, 1):
        pg = open_app(br); pg.evaluate('l=>{window.__DROP=1;window.__LANDED=l;}', landed); tap(pg, 'pour', 'w'); pg.wait_for_timeout(500)
        ck(f'line dropped mid save ({"it had landed" if landed else "it had not landed"}): the pour counts once', rec(pg, S+'log')[t]['w'] == 8, rec(pg, S+'log')); close('dropped line', pg)

    # editing and sharing
    pg = open_app(br); pg.evaluate('__line(false)'); pg.evaluate("([p,d])=>__phone(p,d,'a',1)", [S+'log', t])
    pg.evaluate("D.habits.Nina.a.name='Move more';save('habits')"); pg.evaluate('__line(true)'); pg.wait_for_timeout(500)
    ck("editing a habit keeps the other device's tick", rec(pg, S+'log')[t].get('a') == 1 and rec(pg, S+'habits')['a']['name'] == 'Move more')
    tap(pg, 'tog', 'b'); pg.wait_for_timeout(300)
    pg.evaluate("D.habits.Nina.b.shared=true;save('habits')"); pg.wait_for_timeout(600)
    ck('sharing a habit moves all its history and done times', rec(pg, S+'log')['2026-12-01'].get('b') == 1 and rec(pg, S+'log')[t].get('b') == 1 and 'b' in rec(pg, S+'ts')[t] and '"b"' not in J([rec(pg, P+'log'), rec(pg, P+'ts')]), (rec(pg, S+'log'), rec(pg, P+'log')))
    pg.evaluate("D.habits.Nina.b.shared=false;save('habits')"); pg.wait_for_timeout(600)
    ck('making it private again takes all of it back', '"b"' not in J([rec(pg, S+'log'), rec(pg, S+'ts')]) and rec(pg, P+'log')['2026-12-01'].get('b') == 1 and rec(pg, P+'log')[t].get('b') == 1, (rec(pg, S+'log'), rec(pg, P+'log')))
    ck('nothing else moved', rec(pg, S+'log')['2026-12-01'] == {'a': 1, 'gone': 1})
    close('sharing', pg)

    # one habit at a time: the iPhone app adds and edits habits too
    def other(pg, part, hid, **k): # what the iPhone app saves while this screen has not caught up
        pg.evaluate("([p,id,h])=>{const T=window.__T,ks=p.split('/'),l=ks.pop(),n=ks.reduce((a,b)=>a[b],T),r=JSON.parse(n[l]||'{}');r[id]=Object.assign(r[id]||{},h);n[l]=JSON.stringify(r);}", [part+'habits', hid, k])
    pg = open_app(br); pg.evaluate('__line(false)'); other(pg, P, 'n', **hab('n', 'From the iPhone', False)); other(pg, S, 'w', target=64)
    pg.evaluate("D.habits.Nina.a.name='Move more';save('habits');D.habits.Nina.w.step=4;save('habits');newHabit({name:'From the web',shared:false})")
    pg.evaluate('__line(true)'); pg.wait_for_timeout(700)
    sh, pr = rec(pg, S+'habits'), rec(pg, P+'habits')
    ck('a habit added on the iPhone survives edits here', pr.get('n', {}).get('name') == 'From the iPhone' and len(pr) == 3, pr)
    ck('two edits to one habit both stay', sh['w']['target'] == 64 and sh['w']['step'] == 4 and sh['a']['name'] == 'Move more', sh)
    ck('and the screen shows all of it', pg.evaluate("Object.values(D.habits.Nina).map(h=>h.name).sort().join()") == 'From the iPhone,From the web,Move more,Secret thing,Water' and pg.evaluate('D.habits.Nina.w.target') == 64)
    ck('the old copy for the push Worker follows', sorted(rec(pg, O+'habits-Nina')) == sorted(list(sh) + list(pr)), rec(pg, O+'habits-Nina'))
    pg.evaluate("D.habits.Nina.b.shared=true;save('habits')"); pg.wait_for_timeout(600)
    ck('sharing moves the habit, whole, and leaves no copy', rec(pg, S+'habits')['b'] == hab('b', 'Secret thing', True) and 'b' not in rec(pg, P+'habits'), rec(pg, S+'habits'))
    n = pg.evaluate("__W.filter(w=>/users.*habits/.test(w.path||Object.keys(w.value).join())).length"); pg.evaluate("save('habits')"); pg.wait_for_timeout(300)
    ck('saving with nothing changed writes nothing new', pg.evaluate("__W.filter(w=>/users.*habits/.test(w.path||Object.keys(w.value).join())).length") == n)
    ck('habits are never saved whole', pg.evaluate("__W.filter(w=>w.op==='update'&&Object.keys(w.value).some(k=>/users.*habits/.test(k))).length") == 0)
    close('one habit', pg)
    pg = open_app(br); pg.evaluate('__line(false)'); other(pg, S, 'b', **hab('b', 'Secret thing', True)); pg.evaluate("h=>{window.__T.users.uNina.priv.habits=JSON.stringify({z:h});}", hab('z', 'Z', False))
    pg.evaluate("D.habits.Nina.b.name='Old name';save('habits')"); pg.evaluate('__line(true)'); pg.wait_for_timeout(600)
    ck('an edit to a habit the iPhone just shared never leaves a second copy', 'b' not in rec(pg, P+'habits') and rec(pg, S+'habits')['b']['shared'] is True and pg.evaluate('D.habits.Nina.b.shared') is True, rec(pg, P+'habits')); close('moved meanwhile', pg)
    pg = open_app(br, init="window.__REFUSE='/habits';"); pg.evaluate("D.habits.Nina.a.name='Nope';save('habits')"); pg.wait_for_timeout(400)
    ck('a refused edit comes off the screen', pg.evaluate('D.habits.Nina.a.name') == 'Move', pg.evaluate('[D.habits.Nina.a.name,pending,NX.parts.habits,window.__W.map(w=>w.path)]')); close('refused habit', pg)

    # coven ticks from before the Dec 21 fix, for someone who has not ticked since
    old = {'2026-11-10': {'_coven_2026-11-09': 1, 'b': 1}, '2026-12-15': {'_coven_2026-12-14': 1}}
    pg = open_app(br, seed(priv={'log': J(old)})); pg.wait_for_timeout(400)
    sl, pl = rec(pg, S+'log'), rec(pg, P+'log')
    ck('older coven ticks move on open, without a tick', sl.get('2026-11-10') == {'_coven_2026-11-09': 1} and sl.get('2026-12-15') == {'_coven_2026-12-14': 1}, sl)
    ck('the private habit beside them stays', pl == {'2026-11-10': {'b': 1}}, pl); ck('and the screen lost nothing', pg.evaluate("Object.keys(D.log.Nina).sort().join()") == '2026-11-10,2026-12-01,2026-12-15')
    n = pg.evaluate('__W.length'); pg.wait_for_timeout(500); ck('it does not keep writing', pg.evaluate("__W.filter(w=>/log|ts/.test(w.path||'')).length") <= 3 and pg.evaluate('__W.length') == n, (n, pg.evaluate('__W.map(w=>w.path||Object.keys(w.value))')))
    close('older coven ticks', pg)

    # refused, and a record that cannot be read
    pg = open_app(br, init="window.__REFUSE='/log';"); tap(pg, 'tog', 'a'); pg.wait_for_timeout(400)
    ck('a refused tick comes off the screen and says so', pg.evaluate("val('Nina','a',todayK())") == 0 and 'Not saved' in pg.locator('#sync').inner_text(), pg.locator('#sync').inner_text())
    ck('and leaves no done time', 'a' not in rec(pg, S+'ts').get(t, {}), rec(pg, S+'ts')); close('refused', pg)
    pg = open_app(br, seed(shared={'log': '{"2026-12-01":{"a":1'})); tap(pg, 'tog', 'a'); pg.wait_for_timeout(400)
    ck('a record it cannot read is never written over', pg.evaluate('window.__T.users.uNina.shared.log') == '{"2026-12-01":{"a":1'); close('unreadable', pg)
    br.close()

with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': seed(), 'runs': WR}, f)
js = r"""
const path=require('path'),t=require(path.join(process.argv[1],'node_modules','targaryen')),rules=require(path.join(process.argv[2],'firebase-rules.json')),{seed,runs}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let bad=[],n=0;for(const ws of runs)for(const w of ws){const d=t.database(rules,seed).as({uid:'uNina'}),o=w.op==='update'?w.value:{[w.path]:w.value},u={};for(const k in o)if(!k.startsWith('recalData/'))u['/'+k]=o[k];
if(!Object.keys(u).length)continue;n++;if(!d.update('/',u).allowed)bad.push(Object.keys(u).join());}console.log(JSON.stringify({bad,n}));"""
r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), f.name], capture_output=True, text=True)
try: out = json.loads(r.stdout.strip().splitlines()[-1])
except Exception: out = {}
ck('firebase-rules.json allows every write', out.get('bad') == [] and out.get('n', 0) > 20, (out, r.stderr[-200:]))
src = open(APP, encoding='utf-8').read()
ck("no other code saves check-ins or done times", src.count("save('log')") == 1 and src.count("save('ts')") == 1)
print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
