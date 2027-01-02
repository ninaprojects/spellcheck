"""A photo goes private with its habit, and comes back with it (Nina, Jan 1, 2027: "Yes, hide them too"). Friends stop seeing it at once, and
its files move to the private place in the same write as its entry. A photo added while the habit was private never turns shared.
The fake database is the one from t_onetick.py. Never touches the real database."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, 't_onetick.py'), encoding='utf-8').read().split('\nwith sync_playwright()')[0].split('"""', 2)[2])  # its fake database and helpers
IMG = lambda c: 'data:image/jpeg;base64,' + c * 4
def pic(hid, sh, **k): return dict({'day': '2026-12-20', 'hid': hid, 'cap': 'hi', 'at': 1, 'sh': sh}, **k)
def tree(mine_shared=True, **entry):
    t = seed(); u = t['users']['uNina']
    u['shared']['habits'] = J({'a': hab('a', 'Move', True), 'z': hab('z', 'Zzz', mine_shared)} if mine_shared else {'a': hab('a', 'Move', True)})
    u['priv']['habits'] = J({'b': hab('b', 'Secret thing', False)} if mine_shared else {'b': hab('b', 'Secret thing', False), 'z': hab('z', 'Zzz', False)})
    u['shared']['pic'] = J({'p1': pic('z', True, tg=['Kellye']), 'p2': pic('z', True), 'pa': pic('a', True), 'pn': pic('', True)}); u['priv']['pic'] = J({'p3': pic('z', False), 'pb': pic('b', False)})
    t['pics'] = {'uNina': {'shared': {x + e: IMG(x[1].upper()) for x in ('p1', 'p2', 'pa', 'pn') for e in ('', '-t')}, 'priv': {x + e: IMG('Q') for x in ('p3', 'pb') for e in ('', '-t')}}}
    # Kellye: one photo from a shared habit, one from a habit this phone cannot see any more, one from no habit
    t['groups']['coven']['members']['uKellye'] = {'seat': '2', 'code': 'COVENABC', 'at': 2}; t['groups']['coven']['seats']['2'] = 'uKellye'; t['claims']['Kellye'] = 'uKellye'
    now = {'day': DAY, 'at': 5}
    t['users']['uKellye'] = {'person': 'Kellye', 'at': 1, 'groups': {'coven': 1}, 'shared': {'name': 'Kellye', 'prof': PROF, 'habits': J({'k': hab('k', 'Walk', True)}),
        'pic': J({'k1': pic('k', True, **now), 'k2': pic('hidden', True, tg=['Nina'], **now), 'k3': pic('', True, **now)})}}
    return t
import datetime
DAY = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=20)).strftime('%Y-%m-%d')
T = lambda pg, p: pg.evaluate("p=>p.split('/').reduce((n,k)=>n&&n[k],window.__T)||null", p)
def state(pg, i): return ('shared' if i in rec(pg, S + 'pic') else '') + ('priv' if i in rec(pg, P + 'pic') else ''), ''.join(sorted(k for k in ('shared', 'priv') if T(pg, f'pics/uNina/{k}/{i}'))), ''.join(sorted(k for k in ('shared', 'priv') if T(pg, f'pics/uNina/{k}/{i}-t')))
PRIV, OPEN = ('priv',) * 3, ('shared',) * 3
def switch(pg, hid, on):
    pg.evaluate(f"location.hash='#habit/{hid}'"); pg.wait_for_timeout(300); pg.locator(f'[data-act=hshare][data-v="{int(on)}"]').first.click(); pg.wait_for_timeout(900)

with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = open_app(br, tree())
    ck('nothing moves when nothing changed', [state(pg, i) for i in ('p1', 'p2', 'p3', 'pa', 'pn', 'pb')] == [OPEN, OPEN, PRIV, OPEN, OPEN, PRIV] and not [w for w in pg.evaluate('__W') if 'pics/' in J(w)])
    before = {i: T(pg, 'pics/uNina/shared/' + i) for i in ('p1', 'p2', 'p1-t')}
    switch(pg, 'z', False)
    ck('a habit goes private and its photos go with it', state(pg, 'p1') == PRIV and state(pg, 'p2') == PRIV, (state(pg, 'p1'), state(pg, 'p2')))
    ck('the files are the same ones', {i: T(pg, 'pics/uNina/priv/' + i) for i in before} == before)
    ck('caption, tags and day stay', rec(pg, P + 'pic').get('p1') == pic('z', False, tg=['Kellye'], hp=1), rec(pg, P + 'pic').get('p1'))
    ck('photos from other habits, or from none, stay shared', state(pg, 'pa') == OPEN and state(pg, 'pn') == OPEN)
    ck('the old copy knows too', rec(pg, O + 'pic-Nina').get('p1', {}).get('sh') is False)
    ups = [w['value'] for w in pg.evaluate('__W') if w['op'] == 'update' and 'pics/uNina/priv/p1' in w['value']]
    ck('the files and the entry change in one write', len(ups) == 1 and {S + 'pic', P + 'pic', 'pics/uNina/shared/p1'} <= set(ups[0]), ups and list(ups[0]))
    ck('it still shows for you, from the private place', pg.evaluate("(PD.clear(),picGet('Nina','p1'))") == before['p1'] and pg.evaluate("picList('mine').some(x=>x.id==='p1')"))
    switch(pg, 'z', True)
    ck('shared again, they come back', state(pg, 'p1') == OPEN and state(pg, 'p2') == OPEN and {i: T(pg, 'pics/uNina/shared/' + i) for i in before} == before, (state(pg, 'p1'), state(pg, 'p2')))
    ck('exactly as they were', rec(pg, S + 'pic').get('p1') == pic('z', True, tg=['Kellye']), rec(pg, S + 'pic').get('p1'))
    ck('one added while it was private stays yours', state(pg, 'p3') == PRIV)
    close('switching', pg)

    pg = open_app(br, tree(False)); pg.wait_for_timeout(700)
    ck('photos from a habit that is already private go private on the next open', state(pg, 'p1') == PRIV and state(pg, 'p2') == PRIV, (state(pg, 'p1'), state(pg, 'p2')))
    ids = lambda js: pg.evaluate(js)
    ck("a friend's photo from a habit you cannot see is hidden", sorted(ids("picList().filter(x=>x.p==='Kellye').map(x=>x.id)")) == ['k1', 'k3'], ids("picList().map(x=>x.p+x.id)"))
    tea = ids("buildFeed().map(x=>x.id).filter(x=>x.startsWith('pic:Kellye'))")
    ck('also in The Tea', sorted(tea) == ['pic:Kellye:k1', 'pic:Kellye:k3'], tea)
    ck('also where you were tagged', ids("taggedPics('Nina').map(x=>x.id)") == [])
    pg.evaluate("location.hash='#photo/Kellye.k2'"); pg.wait_for_timeout(300)
    ck('and by its own link', 'not here anymore' in pg.inner_text('.body'))
    close('already private', pg)

    pg = open_app(br, tree(False), init="window.__REFUSE='pics/';"); pg.wait_for_timeout(700)
    ck('a refused move changes nothing and does not loop', state(pg, 'p1') == OPEN and pg.evaluate("D.pic.Nina.p1.sh") is True and not [w for w in pg.evaluate('__W') if 'pics/' in J(w)])
    ck('and a friend would still not see it', pg.evaluate("picOpen('Kellye',{sh:true,hid:'z'})") is False)
    close('refused', pg)
    br.close()

with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': tree(), 'runs': WR}, f)
js = r"""
const path=require('path'),t=require(path.join(process.argv[1],'node_modules','targaryen')),rules=require(path.join(process.argv[2],'firebase-rules.json')),{seed,runs}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let bad=[],n=0;for(const ws of runs)for(const w of ws){const d=t.database(rules,seed).as({uid:'uNina'}),o=w.op==='update'?w.value:{[w.path]:w.value},u={};for(const k in o)if(!k.startsWith('recalData/'))u['/'+k]=o[k];
if(!Object.keys(u).some(k=>k.startsWith('/pics')))continue;n++;if(!d.update('/',u).allowed)bad.push(Object.keys(u).join());}console.log(JSON.stringify({bad,n}));"""
r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), f.name], capture_output=True, text=True)
try: out = json.loads(r.stdout.strip().splitlines()[-1])
except Exception: out = {}
ck('firebase-rules.json allows every move', out.get('bad') == [] and out.get('n') == 6, (out, r.stderr[-200:]))
print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
