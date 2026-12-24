"""One post at a time (Dec 24, 2026): reactions, comments, vibes, brew answers, votes and what you are into are saved entry by entry, so a screen that has
not caught up cannot erase what the iPhone app saved. Same fake database as t_onetick.py: its line can drop, and a transaction starts
from what the page last heard. Never touches the real database."""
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

V = 'groups/coven/data/uNina/vote'
SEED = {'shared': {'rx': J({'f:x': {'heart': True}, 'f:y': {'r': ['dead']}}), 'cmt': J({'f:x': [{'id': 'c1', 't': 'one', 'at': 1}]}), 'qa': J({'2026-12-01': {'t': 'old', 'at': 1}}),
                   'vibe': J({'l': [{'id': 'v1', 't': 'first', 'n': 1, 'at': 1}]})}}
def tree(): t = seed(**SEED); t['groups']['coven']['data'] = {'uNina': {'vote': J({'2026-11-09': 'tidy'})}}; return t

with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = open_app(br, tree()); pg.evaluate('__line(false)')
    def far(path, js): # what the iPhone app saves while this screen has not caught up
        cur = rec(pg, path); js(cur); pg.evaluate("([p,v])=>{const ks=p.split('/'),l=ks.pop();ks.reduce((a,b)=>a[b],window.__T)[l]=v;}", [path, J(cur)])
    far(S+'rx', lambda r: (r.update({'f:z': {'r': ['proud']}}), r['f:x'].update({'r': ['hype']})))
    far(S+'cmt', lambda r: r['f:x'].append({'id': 'p1', 't': 'from the iPhone', 'at': 5}))
    far(S+'qa', lambda r: r.update({'2026-12-02': {'t': 'phone', 'at': 2}}))
    far(S+'vibe', lambda r: r['l'].append({'id': 'vp', 't': 'phone vibe', 'n': 2, 'at': 2}))
    far(V, lambda r: r.update({'2026-11-16': 'walk'}))
    pg.evaluate("""()=>{D.rx.Nina['f:x'].spell=true;save('rx');D.rx.Nina['f:w']={heart:true};save('rx');
      D.cmt.Nina['f:x'].push({id:'c2',t:'two',at:9});save('cmt');D.qa.Nina['2026-12-03']={t:'web',at:3};save('qa');
      vibePut('web vibe','');D.vote.Nina['2026-11-23']='water';save('vote');}""")
    ck('it shows straight away, even with no line', pg.evaluate("D.cmt.Nina['f:x'].length") == 2)
    pg.evaluate('__line(true)'); pg.wait_for_timeout(700)
    ck('reactions: both devices, field by field', rec(pg, S+'rx') == {'f:x': {'heart': True, 'spell': True, 'r': ['hype']}, 'f:y': {'r': ['dead']}, 'f:z': {'r': ['proud']}, 'f:w': {'heart': True}}, rec(pg, S+'rx'))
    ck('comments: all three, in order', [c['id'] for c in rec(pg, S+'cmt')['f:x']] == ['c1', 'p1', 'c2'], rec(pg, S+'cmt'))
    ck('brew answers: all three days', sorted(rec(pg, S+'qa')) == ['2026-12-01', '2026-12-02', '2026-12-03'], rec(pg, S+'qa'))
    ck('vibes: the newest is last', [v['t'] for v in rec(pg, S+'vibe')['l']] == ['first', 'phone vibe', 'web vibe'], rec(pg, S+'vibe'))
    ck('votes: all three weeks', rec(pg, V) == {'2026-11-09': 'tidy', '2026-11-16': 'walk', '2026-11-23': 'water'}, rec(pg, V))
    ck("the other device's part shows on screen too", pg.evaluate("[D.cmt.Nina['f:x'].length,Object.keys(D.rx.Nina).length,Object.keys(D.qa.Nina).length,D.vibe.Nina.l.length,Object.keys(D.vote.Nina).length]") == [3, 4, 3, 3, 3])
    ck('the old copy follows', sorted(rec(pg, O+'rx-Nina')) == ['f:w', 'f:x', 'f:y', 'f:z'], rec(pg, O+'rx-Nina'))
    close('asleep', pg)

    # taking things back
    pg = open_app(br, tree()); pg.evaluate('__line(false)'); far(S+'cmt', lambda r: r['f:x'].append({'id': 'p1', 't': 'p', 'at': 5}))
    pg.evaluate("D.cmt.Nina['f:x']=[];delete D.cmt.Nina['f:x'];save('cmt');D.rx.Nina['f:x'].heart=false;save('rx')"); pg.evaluate('__line(true)'); pg.wait_for_timeout(500)
    ck("deleting a comment takes out only that one", [c['id'] for c in rec(pg, S+'cmt')['f:x']] == ['p1'], rec(pg, S+'cmt'))
    ck('a reaction can be taken back', rec(pg, S+'rx')['f:x'] == {'heart': False} and rec(pg, S+'rx')['f:y'] == {'r': ['dead']}, rec(pg, S+'rx'))
    close('taking back', pg)

    # the line drops mid save, and a save that is refused
    for landed in (0, 1):
        pg = open_app(br, tree()); pg.evaluate('l=>{window.__DROP=1;window.__LANDED=l;}', landed)
        pg.evaluate("D.cmt.Nina['f:x'].push({id:'c2',t:'two',at:9});save('cmt')"); pg.wait_for_timeout(500)
        ck(f'line dropped mid save ({landed}): the comment is there once', [c['id'] for c in rec(pg, S+'cmt')['f:x']] == ['c1', 'c2'], rec(pg, S+'cmt')); close('dropped line', pg)
    pg = open_app(br, tree()); pg.evaluate("window.__REFUSE='shared/qa'"); pg.evaluate("D.qa.Nina['2026-12-03']={t:'web',at:3};save('qa')"); pg.wait_for_timeout(500)
    ck('a refused answer comes off the screen, and nothing else does', pg.evaluate("Object.keys(D.qa.Nina)") == ['2026-12-01'], pg.evaluate("D.qa.Nina")); close('refused', pg)
    pg = open_app(br, dict(tree(), users={**tree()['users'], 'uNina': {**tree()['users']['uNina'], 'shared': {**tree()['users']['uNina']['shared'], 'cmt': '{broken'}}}))
    pg.evaluate("(D.cmt.Nina||(D.cmt.Nina={}))['f:q']=[{id:'c9',t:'x',at:9}];save('cmt')"); pg.wait_for_timeout(500)
    ck('a record that cannot be read is never written over', pg.evaluate("window.__T.users.uNina.shared.cmt") == '{broken'); close('unreadable', pg)
    pg = open_app(br, tree()); pg.evaluate("for(let i=0;i<25;i++){D.vibe.Nina.l.push({id:'n'+i,t:'t'+i,n:i+10,at:i+10});}vibeSetList(vibeList('Nina'))"); pg.wait_for_timeout(400)
    ck('twenty vibes are kept, the newest', [v['id'] for v in rec(pg, S+'vibe')['l']] == ['n%d' % i for i in range(5, 25)]); close('twenty', pg)

    # the four new reactions show here with a count, beside the three this app gives
    pg = open_app(br, tree()); f = pg.evaluate("(()=>{const d=document.createElement('div');d.innerHTML=rxHtml('f:y');document.querySelector('#app').prepend(d);const n=d.querySelectorAll('.rxn');return [n.length,n[0]&&n[0].getAttribute('aria-label'),n[0]&&n[0].textContent.trim(),d.querySelectorAll('button').length];})()")
    ck("the iPhone's reaction shows with its name and count", f == [1, 'Deceased: Nina', '1', 3], f)
    if os.environ.get('SHOT'): pg.evaluate("D.rx.Nina['f:y']={heart:true,r:['dead','hype','same','proud']};document.querySelector('.rxn').closest('div').outerHTML=rxHtml('f:y')"); pg.screenshot(path=os.environ['SHOT'])
    close('new reactions', pg)

    # what you are into: the iPhone app swaps the book while this screen, which has not caught up, swaps the show
    def into(f, t, n): return {'f': f, 't': t, 'u': '', 'i': '', 's': '', 'at': '2026-12-%02dT18:00:00.000Z' % n}
    def cur(): t = tree(); t['users']['uNina']['shared']['cur'] = J({'reading': {'t': 'Old book'}, 'listening': {'t': 'Old song'}, 'hist': [into('listening', 'Old song', 2), into('reading', 'Old book', 1)]}); return t
    pg = open_app(br, cur()); pg.evaluate('__line(false)')
    far(S+'cur', lambda r: (r.update({'reading': {'t': 'Phone book'}, 'later': 'kept'}), r['hist'].insert(0, into('reading', 'Phone book', 3))))
    pg.evaluate("curSet('watching',{t:'Web show'})"); pg.evaluate("delete D.cur.Nina.listening;save('cur')")
    pg.evaluate('__line(true)'); pg.wait_for_timeout(500); r = rec(pg, S+'cur')
    ck("into: the iPhone's book, this screen's show, and the song cleared", (r['reading']['t'], r['watching']['t'], 'listening' in r, r['later']) == ('Phone book', 'Web show', False, 'kept'), r)
    ck('into: every past update is there, newest first', [h['t'] for h in r['hist']] == ['Web show', 'Phone book', 'Old song', 'Old book'], r['hist'])
    ck('into: the screen shows both too', pg.evaluate("[D.cur.Nina.reading.t,D.cur.Nina.hist.length]") == ['Phone book', 4])
    ck('into: the old copy follows', rec(pg, O+'cur-Nina') == r, rec(pg, O+'cur-Nina')); close('into', pg)
    for landed in (0, 1):
        pg = open_app(br, cur()); pg.evaluate('l=>{window.__DROP=1;window.__LANDED=l;}', landed); pg.evaluate("curSet('reading',{t:'New book'})"); pg.wait_for_timeout(500)
        ck(f'into, line dropped mid save ({landed}): the past update is there once', [h['t'] for h in rec(pg, S+'cur')['hist']] == ['New book', 'Old song', 'Old book'], rec(pg, S+'cur')); close('into dropped', pg)
    pg = open_app(br, cur()); pg.evaluate("for(let i=0;i<70;i++)D.cur.Nina.hist.unshift({f:'reading',t:'b'+i,at:new Date(Date.UTC(2026,11,5,0,i)).toISOString()});save('cur')"); pg.wait_for_timeout(400); h = rec(pg, S+'cur')['hist']
    ck('into: sixty past updates are kept, the newest', (len(h), h[0]['t'], h[-1]['t']) == (60, 'b69', 'b10'), (len(h), h[0], h[-1])); close('into sixty', pg)

    whole = [w for ws in WR for w in ws if w['op'] == 'update' and any(k.split('/')[-1] in ('rx', 'cmt', 'vibe', 'qa', 'vote', 'cur') for k in w['value'])]
    ck('none of the six is ever written whole with update', not whole, whole[:2])
    br.close()
print(f'{checks-fails} of {checks} passed'); sys.exit(1 if fails else 0)
