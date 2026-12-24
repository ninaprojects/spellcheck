"""Groups and invites (two groups, step 7, Release A, Dec 2026; copy approved by Nina Dec 15, copy library Sign-in tab,
"Invites and friends (Dec 2026)"). The row of faces opens Your people; Start a group (3 per person); the invite sheet on
each group; Leave (friendships stay); the public invite page (#join/<CODE>/<seat>) signed out, its full and broken states;
Claim my spot for someone already on Spell Check and for someone new; You're in with the Home Screen steps; the Tea line
when someone takes their seat; the invite record kept in step. Runs on a fake Firebase and a fake sign-in inside the page,
and the fake database survives a reload (sessionStorage), because joining and leaving reopen the app. Never touches the
real database."""
import os, sys, json, datetime, time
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
NOWMS = int(time.time() * 1000)
PROF = {'setup': True, 'big3': {'sun': 'Aquarius', 'moon': '', 'rising': ''}}
IMG = 'data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAoHBwgHBgoICAgLCgoLDhgQDg0NDh0VFhEYIx8lJCIfIiEmKzcvJik0KSEiMEExNDk7Pj4+JS5ESUM8SDc9Pjv/2wBDAQoLCw4NDhwQEBw7KCIoOzs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozv/wAARCABgAGADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDoqKKK8s9IKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigD/2Q=='
def hab(i, n): return {'id': i, 'name': n, 'type': 'yesno', 'days': [1]*7, 'shared': True, 'created': 1, 'createdDay': '2026-11-01'}
def person(name, hid, hname, groups, key='person'):
    return {key: name, 'at': 1, 'groups': groups,
            'shared': {'name': name, 'habits': J({hid: hab(hid, hname)}), 'log': J({TODAY: {hid: 1}}), 'prof': J({'setup': True})}}

def seed(made=1, friends_out=False, erin_at=None):
    g = {'coven': {'info': {'name': 'the coven', 'by': 'uNina', 'at': 1},
                   'members': {'uNina': {'seat': '1', 'code': 'COVENABC', 'at': 1}, 'uLauren': {'seat': '3', 'code': 'COVENABC', 'at': 2}},
                   'seats': {'1': 'uNina', '3': 'uLauren'}},
         'sage': {'info': {'name': 'sagechicks', 'by': 'uNina', 'at': 2},
                  'members': {'uNina': {'seat': '1', 'code': 'SAGEABCD', 'at': 2}, 'uErin': {'seat': '2', 'code': 'SAGEABCD', 'at': erin_at or NOWMS}},
                  'seats': {'1': 'uNina', '2': 'uErin'}}}
    users = {'uNina': {'person': 'Nina', 'at': 1, 'groups': {'coven': 1, 'sage': 2}, 'shared': {'name': 'Nina', 'habits': J({'a': hab('a', 'Move')}), 'prof': J(PROF)}},
             'uLauren': person('Lauren', 'l1', 'Swim', {'coven': 2}),
             'uErin': person('Erin', 'e1', 'Run', {'sage': 3}, key='name')}
    t = {'claims': {'Nina': 'uNina', 'Lauren': 'uLauren'}, 'groups': g, 'users': users, 'recalData': {}, 'config': {'dataMode': 'new'},
         'codes': {'COVENABC': {'g': 'coven', 'n': 'the coven'}, 'SAGEABCD': {'g': 'sage', 'n': 'sagechicks'}},
         'made': {'uNina': {str(i + 1): 'x%d' % i for i in range(made)}},
         'invites': {'SAGEABCD': {'n': 'sagechicks', 's': {'1': {'f': 'Nina', 'at': 1}, '2': {'f': 'Erin', 'at': 1, 'p': IMG}}}},
         'friends': {'uNina': {'uLauren': {'via': 'coven', 'at': 1}, 'uErin': {'via': 'sage', 'at': 1}}}}
    if friends_out:
        t['friends']['uNina']['uOlivia'] = {'via': 'old', 'at': 1}
        users['uOlivia'] = {'name': 'Olivia', 'at': 1, 'shared': {'name': 'Olivia'}}
    return t

STUB = r"""
(function(){
  let saved = null; try { saved = sessionStorage.getItem('__T'); } catch (e) {}
  const T = window.__T = JSON.parse(saved || window.__SEED);
  let W = []; try { W = JSON.parse(sessionStorage.getItem('__W') || '[]'); } catch (e) {}
  window.__W = W;
  const keep = () => { try { sessionStorage.setItem('__T', JSON.stringify(T)); sessionStorage.setItem('__W', JSON.stringify(W)); } catch (e) {} };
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
    set(v) { W.push({ op: 'set', path: parts(p).join('/'), value: v }); put(p, v); keep(); fire(p); return Promise.resolve(); },
    update(o) { const base = parts(p).join('/'); const ups = {}; for (const k in o) ups[(base ? base + '/' : '') + parts(k).join('/')] = o[k];
      W.push({ op: 'update', path: base, value: ups }); for (const k in ups) put(k, ups[k]); keep(); for (const k in ups) fire(k); return Promise.resolve(); },
    transaction(fn) { const v = fn(get(p)); if (v === undefined) return Promise.resolve({ committed: false }); W.push({ op: 'set', path: parts(p).join('/'), value: v }); put(p, v); keep(); fire(p); return Promise.resolve({ committed: true }); },
    remove() { W.push({ op: 'remove', path: parts(p).join('/') }); put(p, null); keep(); fire(p); return Promise.resolve(); }
  });
  const user = window.__USER ? { uid: window.__USER, providerData: [{ providerId: 'google.com' }] } : null;
  const auth = { currentUser: user, onAuthStateChanged(cb) { setTimeout(() => cb(user), 0); return () => {}; }, signOut() { return Promise.resolve(); } };
  window.firebase = { initializeApp() {}, database() { return { ref }; }, auth() { return auth; }, messaging() { return { getToken() { return Promise.resolve(null); }, onMessage() {} }; } };
  firebase.auth.GoogleAuthProvider = function () {};
  firebase.database.ServerValue = { TIMESTAMP: 1 };
})();
"""

def open_app(pw, tree, user='uNina', who='Nina', hash='#today', query='', ua=None, flag=True, width=390, invites=True, height=844, hour=None):
    b = pw.chromium.launch()
    ctx = b.new_context(viewport={'width': width, 'height': height}, device_scale_factor=2 if SHOTS else 1, **({'user_agent': ua} if ua else {}))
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
    init = ("localStorage.setItem('h3-invites-test','1');" if invites else '') + "window.__SEED=%s;window.__USER=%s;window.__SHARED=[];navigator.share=(o)=>{window.__SHARED.push(o);return Promise.resolve();};" % (J(J(tree)), J(user))
    if flag: init += "localStorage.setItem('h3-data-flag','new');"
    if hour is not None: init += 'Date.prototype.getHours=()=>%d;' % hour
    if who: init += "localStorage.setItem('h3-whoami',%s);localStorage.setItem('h3-claimed:'+%s,'1');localStorage.setItem('h3c-prof-'+%s,%s);" % (J(who), J(who), J(who), J(J(PROF)))
    pg.add_init_script(init)
    pg.goto('file://' + APP + query + hash); pg.wait_for_timeout(1300)
    return b, pg, errs

def go(pg, h, wait=500):
    pg.evaluate(f"location.hash='{h}'"); pg.wait_for_timeout(wait)
def shot(pg, name):
    if SHOTS:
        pg.add_style_tag(content='*{animation:none!important;transition:none!important}')
        pg.screenshot(path=os.path.join(SHOTS, name + '.png'))
def body(pg): return pg.evaluate("document.getElementById('app').innerText")
def writes(pg): return pg.evaluate('window.__W')
def ups(pg):
    out = {}
    for w in writes(pg):
        if w['op'] == 'update': out.update(w['value'])
        elif w['op'] == 'set': out[w['path']] = w['value']
    return out
def tree(pg, p):
    return pg.evaluate("(p=>{let n=window.__T;for(const k of p.split('/').filter(Boolean)){if(n==null)return null;n=n[k];}return n===undefined?null:n;})(%s)" % J(p))

import subprocess, tempfile
REPLAY = r"""
const path=require('path');const t=require(path.join(process.argv[1],'node_modules','targaryen'));
const rules=require(path.join(process.argv[2],'firebase-rules.json'));const {seed,writes,uid}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let data=seed,bad=[],n=0;
for(const w of writes){const db=t.database(rules,data).as({uid});let r;
  if(w.op==='update'){const ups={};for(const k in w.value){if(!k.startsWith('recalData/'))ups['/'+k]=w.value[k];}if(!Object.keys(ups).length)continue;r=db.update('/',ups);}
  else{if(w.path.startsWith('recalData/'))continue;r=w.op==='remove'?db.write(w.path,null):db.write(w.path,w.value);}
  n++;if(!r.allowed)bad.push(w.op+' '+(w.path||Object.keys(w.value).join(','))+' '+String(r.info).slice(-300));else data=r.newDatabase.snapshot('/').val();}
console.log(JSON.stringify({bad,n}));
"""
def rules_ok(name, seed_tree, pg, uid, least=1):
    w = writes(pg)
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': seed_tree, 'writes': w, 'uid': uid}, f); fn = f.name
    r = subprocess.run(['node', '-e', REPLAY, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), fn], capture_output=True, text=True)
    try: out = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: out = {'bad': ['no result ' + r.stderr[-300:]], 'n': 0}
    ck(name + ': every write passes firebase-rules.json', not out['bad'] and out['n'] >= least, out)

with sync_playwright() as pw:
    # ---------- the door, the tip, Your people ----------
    b, pg, errs = open_app(pw, seed(friends_out=True))
    ck('new mode is running', pg.evaluate('DATA_NEW') is True)
    door = pg.locator('.top a.strip.door')
    ck('the row of faces is one link to Your people', door.count() == 1 and door.get_attribute('href') == '#people')
    ck('no single face is its own link any more', pg.locator('.top .strip a.av').count() == 0)
    box = door.bounding_box()
    ck('the door is at least 44 points tall', box and box['height'] >= 44, box)
    t = body(pg)
    ck('first open: the approved tip about the faces', "Those faces up top? Your people. Tap them, they won't mind." in t, t[:300])
    shot(pg, 'inv-today-tip')
    pg.click('[data-act=ppltip]'); pg.wait_for_timeout(300)
    ck('Got it retires the tip', "Your people. Tap them" not in body(pg) and pg.evaluate("localStorage.getItem('h3-tip-people')") == '1')
    door.click(); pg.wait_for_timeout(600)
    ck('tapping the faces opens Your people', pg.evaluate('location.hash') == '#people')
    t = body(pg)
    ck('Your people: title and the approved line', 'Your people' in t and 'Everyone you share with, in one place.' in t, t[:200])
    ck('Your people: Groups and Friends sections', 'Groups' in t and 'Friends' in t)
    ck('Your people: one card per group', pg.locator('a.gcard.go').count() == 2)
    ck('Your people: the count of groups started', "You've started 1 of 3 groups." in t, t)
    ck('Your people: Start a group link', pg.locator('a[href="#newgroup"]').count() == 1)
    ck('Your people: a friend from outside your groups is listed, group people are not', 'Olivia' in pg.inner_text('.frlist') and 'Erin' not in pg.inner_text('.frlist'))
    ck('Your people: Back goes where you came from', pg.locator('.top a.link').get_attribute('href') == '#today')
    ck('Your people: the Me tab stays lit', 'ME' in pg.inner_text('nav .on').upper())
    shot(pg, 'inv-people')
    go(pg, '#me/settings')
    ck('Settings: the Groups row now opens Your people', pg.locator('a.mrow[href="#people"]').count() == 1)
    go(pg, '#groups')
    ck('the old #groups address opens Your people', 'Everyone you share with, in one place.' in body(pg))
    ck('door and Your people: no errors', not errs, errs)
    b.close()

    b, pg, errs = open_app(pw, seed(), hash='#people')
    ck('no friends outside groups: the approved empty line', 'Just you and your groups so far. Go recruit.' in body(pg), body(pg))
    b.close()

    # ---------- a group: the invite sheet and leaving ----------
    b, pg, errs = open_app(pw, seed(), hash='#group/sage')
    t = body(pg)
    ck('group page: the group name is the title', 'sagechicks' in pg.inner_text('.h1'))
    ck('group page: a face per member and a dashed circle per empty seat', pg.locator('.ginv .gfaces .av:not(.open)').count() == 2 and pg.locator('.ginv .gfaces .av.open').count() == 6)
    ck('group page: the approved seats line', 'Room for 6 more. Fill them with people you actually like.' in t, t)
    ck('group page: Send the invite is the one pill', pg.locator('.body .pill').count() == 1 and 'SEND THE INVITE' in pg.inner_text('.body .pill').upper())
    shot(pg, 'inv-group')
    pg.click('[data-act=ginvite]'); pg.wait_for_timeout(300)
    sh = pg.evaluate('window.__SHARED')
    ck('Send the invite opens the share sheet with your link and the approved title', len(sh) == 1 and sh[0]['url'].endswith('#join/SAGEABCD/1') and sh[0]['title'] == 'Join sagechicks on Spell Check', sh)
    ck('inviteSync: your invite face and the group name are kept in step', (tree(pg, 'invites/COVENABC/s/1') or {}).get('f') == 'Nina' and tree(pg, 'invites/COVENABC/n') == 'the coven', tree(pg, 'invites/COVENABC'))
    pg.click('[data-act=askleave]'); pg.wait_for_timeout(300)
    t = body(pg)
    ck('Leave asks first, with the approved line', 'Leave sagechicks?' in t and "Your history stays yours, and you'll stay friends with everyone in it." in t, t)
    shot(pg, 'inv-leave')
    pg.click('[data-act=stay]'); pg.wait_for_timeout(200)
    ck('Stay keeps you in', 'Leave sagechicks?' not in body(pg))
    pg.click('[data-act=askleave]'); pg.wait_for_timeout(200)
    pg.click('[data-act=leave]'); pg.wait_for_timeout(1800)
    u = ups(pg)
    ck('Leave: one write removes your member entry, seat, the group on your account and your invite face',
       all(k in u and u[k] is None for k in ['groups/sage/members/uNina', 'groups/sage/seats/1', 'users/uNina/groups/sage', 'invites/SAGEABCD/s/1']), u)
    ck('Leave: friendships stay', tree(pg, 'friends/uNina/uErin') is not None)
    ck('Leave: the app reopens on Your people with one group', pg.evaluate('location.hash') == '#people' and pg.locator('a.gcard.go').count() == 1, body(pg)[:200])
    go(pg, '#group/coven')
    ck('your only group has no Leave', pg.locator('[data-act=askleave]').count() == 0)
    rules_ok('Leave and invite sync', seed(), pg, 'uNina', 2)
    ck('group page: no errors', not errs, errs)
    b.close()

    # ---------- start a group ----------
    b, pg, errs = open_app(pw, seed(), hash='#newgroup')
    t = body(pg)
    ck('Start a group: the approved label and placeholder', 'Name your group' in t and pg.get_attribute('#ng-name', 'placeholder') == 'the coven, book club, 6am run club')
    ck('Start a group: the pill waits for a name', pg.is_disabled('[data-act=ngstart]'))
    pg.fill('#ng-name', 'Run club'); pg.wait_for_timeout(100)
    ck('Start a group: a name turns the pill on', not pg.is_disabled('[data-act=ngstart]'))
    ck('Start a group: the box is 16px or larger', pg.evaluate("parseFloat(getComputedStyle(document.getElementById('ng-name')).fontSize)") >= 16)
    shot(pg, 'inv-newgroup')
    pg.click('[data-act=ngstart]'); pg.wait_for_timeout(1800)
    u = ups(pg)
    gid = next((k.split('/')[1] for k in u if k.startswith('groups/g-') and k.endswith('/info')), None)
    code = next((k.split('/')[1] for k in u if k.startswith('codes/')), None)
    ck('one write makes the group in your next free slot', gid and u.get('made/uNina/2') == gid and u['groups/%s/info' % gid]['name'] == 'Run club' and u['groups/%s/info' % gid]['by'] == 'uNina', u)
    ck('the code is 8 letters and numbers with nothing ambiguous', code and len(code) == 8 and all(c in 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789' for c in code), code)
    ck('you take seat 1, and the group goes on your account', gid and u.get('groups/%s/seats/1' % gid) == 'uNina' and u['groups/%s/members/uNina' % gid]['code'] == code and ('users/uNina/groups/' + gid) in u)
    ck('the invite record starts with the name and your face', code and u.get('invites/%s/n' % code) == 'Run club' and u['invites/%s/s/1' % code]['f'] == 'Nina')
    ck('the app reopens on the new group', gid and pg.evaluate('location.hash') == '#group/' + gid and 'Run club' in pg.inner_text('.h1'), pg.evaluate('location.hash'))
    ck('the new group has 7 empty seats', pg.locator('.ginv .gfaces .av.open').count() == 7)
    rules_ok('Start a group', seed(), pg, 'uNina', 1)
    ck('start a group: no errors', not errs, errs)
    b.close()

    b, pg, errs = open_app(pw, seed(made=3), hash='#people')
    ck('at 3 groups: the approved limit line on Your people', "Three groups? Ambitious. That's the max for now." in body(pg) and pg.locator('a[href="#newgroup"]').count() == 0)
    go(pg, '#newgroup')
    ck('at 3 groups: Start a group says so too, no box', "Three groups? Ambitious." in body(pg) and pg.locator('#ng-name').count() == 0)
    b.close()

    # ---------- the invite page, signed out ----------
    b, pg, errs = open_app(pw, seed(), user=None, who=None, hash='#join/SAGEABCD/1')
    t = body(pg)
    ck('invite page: the approved headline', 'Nina saved you a spot in sagechicks.' in t, t)
    ck('invite page: the label and the seats line went with the new look', "YOU'RE INVITED" not in t.upper() and 'seats taken' not in t, t)
    ck('invite page: the approved what-it-is and privacy lines', 'Habits, gossip and your birth chart, all in one place. Very healthy. Very nosy.' in t and 'Private by default. You choose what they see, one habit at a time.' in t)
    ck('invite page: faces from the invite record, a photo where there is one, and your gold ring', pg.locator('.jface .av').count() == 2 and pg.locator('.jface .av img').count() == 1 and pg.inner_text('.jring').strip() == 'You')
    ck('invite page: the real Moon is drawn', pg.evaluate("(()=>{const i=document.querySelector('.jbg img');return i.complete&&i.naturalWidth>300&&i.src.startsWith('data:image/png')})()"))
    ck('invite page: Claim my spot and Already on Spell Check? Open it', 'CLAIM MY SPOT' in pg.inner_text('.pill').upper() and 'ALREADY ON SPELL CHECK? OPEN IT' in t.upper())
    ck('invite page: no tabs, no name picker', pg.locator('nav').count() == 0 and 'Which witch' not in t)
    shot(pg, 'inv-join')
    go(pg, '#join/SAGEABCD')
    ck('a code with no sender shows the group name only', 'saved you a spot' not in body(pg) and 'sagechicks' in pg.inner_text('.h1'))
    go(pg, '#join/ZZZZ2345/1', 800)
    ck('a code that leads nowhere: the approved broken line', "This link has lost its magic." in body(pg) and "Ask for a new one and we'll save you a spot." in body(pg), body(pg))
    shot(pg, 'inv-broken')
    ck('invite page signed out: no errors', not errs, errs)
    b.close()

    full = seed()
    full['invites']['SAGEABCD']['s'] = {str(i): {'f': 'P%d' % i, 'at': 1} for i in range(1, 9)}
    full['invites']['SAGEABCD']['s']['1'] = {'f': 'Nina', 'at': 1}
    b, pg, errs = open_app(pw, full, user=None, who=None, hash='#join/SAGEABCD/1')
    t = body(pg)
    ck('a full group: the approved line', 'sagechicks filled up while you were deciding.' in t and 'Ask Nina to start another, we love a sequel.' in t and pg.locator('[data-act=claimspot]').count() == 0, t)
    shot(pg, 'inv-full')
    b.close()

    # ---------- the switch is on and nobody is on this phone: sign in, never the name picker ----------
    b, pg, errs = open_app(pw, seed(), user=None, who=None)
    t = body(pg)
    ck('a fresh phone with the switch on opens sign-in, not Which witch', 'Come on in.' in t and 'Which witch' not in t, t[:200])
    b.close()

    # ---------- Claim my spot, already on Spell Check (Lauren, in the coven) ----------
    b, pg, errs = open_app(pw, seed(), user='uLauren', who=None, hash='#join/SAGEABCD/1')
    pg.click('[data-act=claimspot]'); pg.wait_for_timeout(1200)
    u = ups(pg)
    ck('Lauren takes the first free seat in one write', u.get('groups/sage/seats/3') == 'uLauren' and u.get('groups/sage/members/uLauren', {}).get('code') == 'SAGEABCD' and 'users/uLauren/groups/sage' in u, u)
    ck('and becomes friends both ways with everyone seated', all(k in u for k in ['friends/uLauren/uNina', 'friends/uNina/uLauren', 'friends/uLauren/uErin', 'friends/uErin/uLauren']))
    ck('and adds her invite face', u.get('invites/SAGEABCD/s/3', {}).get('f') == 'Lauren')
    ck('the invite is spent on this phone', pg.evaluate("localStorage.getItem('h3-join')") is None)
    t = body(pg)
    ck("You're in: the approved headline and line", pg.evaluate('location.hash') == '#joined' and "You're in, Lauren." in t and 'One more step and we live on your Home Screen, right next to the group chat.' in t, t)
    ck("You're in: the four iOS 26 steps", all(x in t for x in ['Tap the three dots next to the address bar', 'Already see the Share button? Skip to step 2.', 'Tap Share, then Add to Home Screen', 'Leave Open as Web App on, then tap Add', 'Open Spell Check from your Home Screen and sign in the same way', 'Your seat will be waiting.']), t)
    ck("You're in: why it matters and the pointer", 'This is how the pushes reach you. iPhone only sends them to apps on your Home Screen.' in t and 'The three dots are down here' in t)
    rules_ok('Lauren joining', seed(), pg, 'uLauren', 1)
    shot(pg, 'inv-joined')
    ck('Lauren joining: no errors', not errs, errs)
    b.close()

    # ---------- Claim my spot, brand new (Olivia: signed in, no record yet) ----------
    b, pg, errs = open_app(pw, seed(), user='uOlivia', who=None, hash='#join/SAGEABCD/2')
    ck('the sender comes from the seat in the link', 'Erin saved you a spot in sagechicks.' in body(pg), body(pg))
    pg.click('[data-act=claimspot]'); pg.wait_for_timeout(800)
    ck('someone new goes to sign-in and is asked their name, not shown the coven names', pg.evaluate('location.hash') == '#signin' and pg.locator('#si-name').count() == 1 and 'Which witch' not in body(pg), body(pg)[:300])
    pg.fill('#si-name', 'Olivia'); pg.click('[data-si=newsave]'); pg.wait_for_timeout(1500)
    u = ups(pg)
    ck('her name is saved, then the seat taken', u.get('users/uOlivia', {}).get('name') == 'Olivia' or tree(pg, 'users/uOlivia/name') == 'Olivia')
    ck('Olivia takes seat 3 and is friends with Nina and Erin', u.get('groups/sage/seats/3') == 'uOlivia' and 'friends/uOlivia/uNina' in u and 'friends/uErin/uOlivia' in u, u)
    ck("Olivia lands on You're in", pg.evaluate('location.hash') == '#joined' and "You're in, Olivia." in body(pg), body(pg)[:200])
    rules_ok('Olivia joining', seed(), pg, 'uOlivia', 2)
    ck('Olivia joining: no errors', not errs, errs)
    b.close()

    # ---------- Claim my spot inside another app, and on Android ----------
    b, pg, errs = open_app(pw, seed(), user='uLauren', who=None, hash='#join/SAGEABCD/1', ua='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 300.0')
    pg.click('[data-act=claimspot]'); pg.wait_for_timeout(1200)
    t = body(pg)
    ck('inside Instagram: open in Safari, and Copy the link', 'Open this page in Safari to put us on your Home Screen.' in t and 'COPY THE LINK' in pg.inner_text('.pill').upper() and 'three dots' not in t, t)
    b.close()
    b, pg, errs = open_app(pw, seed(), user='uLauren', who=None, hash='#join/SAGEABCD/1', ua='Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
    pg.click('[data-act=claimspot]'); pg.wait_for_timeout(1200)
    ck('on Android: the approved menu line', 'Tap the menu, then Add to Home screen or Install app.' in body(pg))
    b.close()

    # ---------- The Tea: someone took their seat ----------
    DEC16 = 1797379200000 + 18 * 3600000  # 2026-12-16 18:00 UTC (10am Pacific)
    b, pg, errs = open_app(pw, seed(erin_at=DEC16), hash='#coven')
    pg.evaluate("NOW=()=>new Date(2026,11,17,12,0,0);render()"); pg.wait_for_timeout(300)
    l = pg.inner_text('.lately')
    ck('The Tea: the approved line when someone takes their seat', 'sagechicks just got one better. Say hi to Erin.' in l, l[:400])
    ck('The Tea: no line for the founder or for joins before the release', 'the coven just got one better' not in l and 'Say hi to Nina' not in l)
    ck('The Tea: the line takes reactions', pg.locator('.feed[data-key="gj:sage:uErin"] [data-act=rx]').count() == 3)
    pg.click('.seg.grow button:has-text("the coven")'); pg.wait_for_timeout(300)
    ck('The Tea, filtered to another group: the join line goes', 'just got one better' not in pg.inner_text('.lately'))
    b.close()
    b, pg, errs = open_app(pw, seed(erin_at=DEC16 - 2 * 86400000), hash='#coven')
    pg.evaluate("NOW=()=>new Date(2026,11,17,12,0,0);render()"); pg.wait_for_timeout(300)
    ck('The Tea: a join from before the release is left out', 'just got one better' not in pg.inner_text('.lately'))
    b.close()

    # ---------- narrow and wide phones: nothing scrolls sideways ----------
    for w in (360, 430):
        b, pg, errs = open_app(pw, seed(), width=w)
        for h in ['#today', '#people', '#group/sage', '#newgroup']:
            go(pg, h)
            ck(f'{w}px {h}: no sideways scroll', pg.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        b.close()
        b, pg, errs = open_app(pw, seed(), user='uLauren', who=None, hash='#join/SAGEABCD/1', width=w)
        ck(f'{w}px invite page: no sideways scroll', pg.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        pg.click('[data-act=claimspot]'); pg.wait_for_timeout(1200)
        ck(f"{w}px You're in: no sideways scroll", pg.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        b.close()

    # ---------- the invite page's sky follows the phone's hour, and every word on it can be read ----------
    def lum(p):
        f = lambda v: v / 3294.6 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4
        return .2126 * f(p[0]) + .7152 * f(p[1]) + .0722 * f(p[2])
    from PIL import Image
    import io, re
    for w, h in ((320, 568), (390, 745), (430, 850), (1280, 800)):
        for hour, sky in ((9, 'morning'), (14, 'afternoon'), (18, 'evening'), (23, 'late')):
            b, pg, errs = open_app(pw, seed(), user=None, who=None, hash='#join/SAGEABCD/1', width=w, invites=False, height=h, hour=hour)
            ck(f'{w}px at {hour}: the {sky} sky', pg.get_attribute('.jsky', 'data-sky') == sky)
            ck(f'{w}px at {hour}: no sideways scroll', pg.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            ck(f'{w}px {sky}: the page is as tall as the screen with the bars showing, so it cannot slide under the clock', pg.evaluate("(()=>{const o=[...document.styleSheets].filter(s=>!s.href).flatMap(s=>[...s.cssRules]).filter(r=>r.selectorText==='.si.jsky');return o.length===1&&o[0].style.minHeight==='100svh'&&document.documentElement.scrollHeight<=Math.max(innerHeight,document.querySelector('.jsky').offsetHeight)})()"))
            ck(f'{w}px {sky}: nothing fades over the wordmark until the page is scrolled', pg.evaluate("scrollY===0&&getComputedStyle(document.querySelector('.jhead'),'::after').opacity==='0'"))
            ck(f'{w}px {sky}: the ring around the Moon clears the bar at the top', pg.evaluate("document.querySelector('.orb').getBoundingClientRect().top>=12"))
            ck(f'{w}px {sky}: Safari gets the sky\'s first colour for the status bar and its last for the space behind its own bar', pg.evaluate("(()=>{const h=document.querySelector('.jhead'),r=h.getBoundingClientRect(),c=e=>getComputedStyle(e).backgroundColor,g=getComputedStyle(document.querySelector('.jbg')).backgroundImage.match(/rgb\\([^)]*\\)/g);return r.top===0&&r.height===12&&r.width===innerWidth&&c(h)===g[0]&&c(document.body)===g[g.length-1]&&c(document.documentElement)===g[g.length-1]})()"))
            if SHOTS: pg.screenshot(path=os.path.join(SHOTS, f'sky-{sky}-{w}.png'))
            box = pg.evaluate('''[...document.querySelectorAll('.jsky .brand,.jsky .ftitle,.jsky .sec,.jsky .small,.jsky .jring>span')].map(e=>{const g=document.createRange();g.selectNodeContents(e);return [e.className||'you',getComputedStyle(e).color,[...g.getClientRects()].map(r=>[r.left,r.top+scrollY,r.right,r.bottom+scrollY])]})''')
            pg.add_style_tag(content='.jsky .top,.jsky .center,.jsky .si-bot{opacity:0!important}.jbg .st{display:none}')
            im = Image.open(io.BytesIO(pg.screenshot(full_page=True))).convert('RGB'); k = im.width / w
            for name, col, rects in box:
                c = lum([int(x) for x in re.findall(r'\d+', col)[:3]]); low = 99
                for x0, y0, x1, y1 in rects:
                    for y in range(int(y0 + 4), int(y1 - 3), 5):
                        for x in range(int(x0), int(x1), 10):
                            q = lum(im.getpixel((min(im.width - 1, int(x * k)), min(im.height - 1, int(y * k))))); low = min(low, (max(q, c) + .05) / (min(q, c) + .05))
                need = 3 if ('ftitle' in name or name in ('you', 'brand')) else 4.5
                ck(f'{w}px {sky}: {name} reads against the sky', low >= need, round(low, 2))
            ck(f'{w}px {sky}: no errors', not errs, errs)
            b.close()

    # ---------- the invite opens at its top, and stays where someone puts it ----------
    b, pg, errs = open_app(pw, seed(), user=None, who=None, hash='#join/SAGEABCD/1', invites=False, width=375, height=540, hour=14)
    ck('a small phone: the page is taller than the screen', pg.evaluate("document.documentElement.scrollHeight>innerHeight+20"))
    ck('an old scroll position goes back to the top', pg.evaluate("(()=>{_jtop=0;_jhand=false;scrollTo(0,60);const was=scrollY;joinSky();return was===60&&scrollY===0&&history.scrollRestoration==='manual'})()"))
    pg.mouse.move(180, 300); pg.mouse.wheel(0, 60); pg.wait_for_timeout(300)
    ck('someone who scrolled is left alone', pg.evaluate("(()=>{const was=scrollY;joinSky();return was>20&&scrollY===was})()"))
    b.close()

    # ---------- What's new (approved Dec 15): only on phones in the new mode ----------
    wn = seed(); wn['users']['uNina']['shared']['log'] = J({'2026-12-10': {'a': 1}})
    b, pg, errs = open_app(pw, wn, hash='#today')
    pg.evaluate("localStorage.setItem('h3-news-test','1');localStorage.setItem('h3-news:Nina',JSON.stringify(['2026-12-15-pour','2026-12-15-charms']));NOW=()=>new Date(2026,11,17,12,0,0);render()"); pg.wait_for_timeout(600)
    t = pg.inner_text('.wn') if pg.locator('.wn').count() else ''
    ck("What's new: the approved headline and both lines", 'Velvet rope? Lifted. Bring your people.' in t and "Those faces up top open now. Go be nosy, it's encouraged." in t and 'Book club, run club, the group chat that never sleeps. Name it, send the link, fill the seats.' in t, t)
    shot(pg, 'inv-whatsnew')
    b.close()
    b, pg, errs = open_app(pw, wn, flag=False, query='?data=old')
    pg.evaluate("localStorage.setItem('h3-news-test','1');localStorage.setItem('h3-news:Nina',JSON.stringify(['2026-12-15-pour','2026-12-15-charms']));NOW=()=>new Date(2026,11,17,12,0,0);render()"); pg.wait_for_timeout(600)
    ck("What's new: nothing on the old mode, and nothing marked seen there", pg.locator('.wn').count() == 0 and '2026-12-16-groups' not in (pg.evaluate("localStorage.getItem('h3-news:Nina')") or ''))
    go(pg, '#news')
    ck("What's new page on the old mode leaves it out", 'Velvet rope' not in body(pg))
    b.close()

    # ---------- the old mode: nothing changes ----------
    b, pg, errs = open_app(pw, seed(), flag=False, query='?data=old')
    ck('old mode: the faces are still single links', pg.locator('.top a.strip.door').count() == 0 and pg.locator('.top .strip a.av').count() >= 1)
    ck('old mode: no tip', 'Your people. Tap them' not in body(pg))
    go(pg, '#people')
    ck('old mode: #people falls back to Settings', 'Your people' not in body(pg))
    ck('old mode: no errors', not errs, errs)
    b.close()

    # ---------- THE INVITES HOLD (Nina, Dec 18, 2026): with the hold on, the new mode shows none of Release A ----------
    ck('the hold is on in the shipped file', 'const INVITES_ON=false||' in open(APP, encoding='utf-8').read())
    b, pg, errs = open_app(pw, seed(friends_out=True), invites=False)
    ck('hold: the new mode is running', pg.evaluate('DATA_NEW') is True and pg.evaluate('INVITES_ON') is False)
    ck('hold: the faces are not a door', pg.locator('.top a.strip.door').count() == 0)
    ck('hold: each face opens that person again', pg.locator('.top .strip a.av').count() >= 2 and pg.locator('.top .strip a.av[href="#person/Lauren"]').count() == 1)
    ck('hold: no tip about the faces', 'Your people' not in body(pg), body(pg)[:200])
    pg.wait_for_timeout(600)
    ck('hold: no invite face or group name is saved', not any(k.startswith('invites/') for k in ups(pg)), [k for k in ups(pg) if k.startswith('invites/')])
    go(pg, '#me/settings')
    ck('hold: no Groups row in Settings', pg.locator('a.mrow[href="#people"]').count() == 0)
    for h in ['#people', '#groups', '#group/coven', '#newgroup']:
        go(pg, h)
        t = body(pg)
        ck('hold: %s shows Me, not Your people' % h, 'Start a group' not in t and 'Send the invite' not in t and 'Your people' not in t and pg.locator('.gcard').count() == 0, t[:200])
    go(pg, '#news')
    ck("hold: the What's new page leaves the invites entry out", 'Velvet rope' not in body(pg) and 'Water you waiting for' in body(pg), body(pg)[:300])
    ck('hold: the invites entry is not waiting to pop up', pg.evaluate("newsUnseen().every(e=>!e.nm)"))
    ck('hold: no page errors', not errs, errs)
    b.close()
    # an admin can start a group and send invites while everybody else still can't; the rest of Release A stays hidden
    t = seed(); t['admins'] = {'uNina': True}
    b, pg, errs = open_app(pw, t, invites=False)
    ck('hold, admin: the faces are still not a door, and no tip', pg.locator('.top a.strip.door').count() == 0 and 'Tap them' not in body(pg))
    ck('hold, admin: the invites entry is not waiting to pop up', pg.evaluate("newsUnseen().every(e=>!e.nm)"))
    pg.wait_for_timeout(600)
    ck('hold, admin: the invite carries the group name and your face', any(k.startswith('invites/COVENABC/') for k in ups(pg)), [k for k in ups(pg) if k.startswith('invites/')])
    go(pg, '#me/settings')
    ck('hold, admin: Settings has the Groups row', pg.locator('a.mrow[href="#people"]').count() == 1)
    go(pg, '#people')
    ck('hold, admin: Your people opens, with Start a group', pg.locator('.gcard').count() == 2 and pg.locator('a[href="#newgroup"]').count() == 1, body(pg)[:300])
    go(pg, '#group/sage')
    ck('hold, admin: the group has Send the invite', pg.locator('[data-act=ginvite]').count() == 1)
    go(pg, '#newgroup')
    ck('hold, admin: Start a group opens', pg.locator('#ng-name').count() == 1)
    ck('hold, admin: no page errors', not errs, errs)
    b.close()
    # an invite link shows the real invite, and its button opens the iPhone app: nobody joins from the browser
    b, pg, errs = open_app(pw, seed(), user=None, who=None, hash='#join/SAGEABCD/2', invites=False)
    t = body(pg)
    ck('hold: an invite link shows who saved the spot', 'Erin saved you a spot in sagechicks.' in t and 'lost its magic' not in t, t[:300])
    ck('hold: Claim my spot opens the iPhone app on the same invite', pg.locator('.si-bot a.pill').get_attribute('href') == 'com.ninaprojects.spellcheck://join/SAGEABCD/2')
    ck('hold: it says to install the app first', 'Install Spell Check from TestFlight' in t, t[:600])
    ck('hold: nothing on the page joins in the browser', pg.locator('[data-act=claimspot]').count() == 0 and pg.locator('[data-act=openit]').count() == 0)
    pg.evaluate("location.hash='#join/SAGEABCD/2';claimSpot()")
    ck('hold: a claim in the browser does nothing', pg.evaluate("localStorage.getItem('h3-join')") is None and '#join/' in pg.url)
    pg.evaluate("localStorage.setItem('h3-join',JSON.stringify({code:'SAGEABCD',seat:'2',at:Date.now()}))")
    ck('hold: an invite kept on the phone is ignored', pg.evaluate('pendingJoin()') is None)
    ck('hold: nothing was saved', not ups(pg), list(ups(pg))[:5])
    if SHOTS: pg.screenshot(path=os.path.join(SHOTS, 'join-in-app.png'))
    go(pg, '#join/ZZZZZZZZ/1')
    ck('hold: a link that is no good still says so', 'This link has lost its magic.' in body(pg), body(pg)[:300])
    ck('hold: no page errors on the invite page', not errs, errs)
    b.close()

print('t_invites.py: %d checks, %d failed' % (checks, fails))
sys.exit(1 if fails else 0)
