"""One photo at a time (Jan 1, 2027): adding, editing and deleting a photo changes only that photo in the saved list, so a screen that has not
caught up cannot drop one added on the iPhone. The fake database is the one from t_onetick.py. Never touches the real database."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, 't_privphotos.py'), encoding='utf-8').read().split('\nwith sync_playwright()')[0].split('"""', 2)[2])  # its seed and helpers
def far(pg, path, js): # what the iPhone app saves while this screen has not caught up
    cur = rec(pg, path); js(cur); pg.evaluate("([p,v])=>{const ks=p.split('/'),l=ks.pop();ks.reduce((a,b)=>a[b],window.__T)[l]=v;}", [path, J(cur)])
def add(pg, i, m): pg.evaluate("([i,m])=>{D.pic.Nina[i]=m;save('pic');}", [i, m])
mine = lambda pg: sorted(pg.evaluate("Object.keys(D.pic.Nina)"))
ALL = ['p1', 'p2', 'p3', 'pa', 'pb', 'pn']

with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = open_app(br, tree()); pg.evaluate('__line(false)')
    far(pg, S + 'pic', lambda r: (r.update({'i1': pic('', True, later='kept')}), r['p2'].update({'loc': 'Silver Lake'}), r.pop('pn')))
    far(pg, P + 'pic', lambda r: r.update({'i2': pic('b', False)}))
    add(pg, 'w1', pic('a', True, loc='Echo Park')); add(pg, 'w2', pic('b', False))
    pg.evaluate("()=>{D.pic.Nina.p2.tg=['Kellye'];D.pic.Nina.p2.ta=9;save('pic');delete D.pic.Nina.pa;save('pic');D.pic.Nina.pn.loc='Too late';save('pic');}")
    ck('it shows straight away, even with no line', mine(pg) == ['p1', 'p2', 'p3', 'pb', 'pn', 'w1', 'w2'], mine(pg))
    pg.evaluate('__line(true)'); pg.wait_for_timeout(800); s, p = rec(pg, S + 'pic'), rec(pg, P + 'pic')
    ck("both devices' photos are there", sorted(s) == ['i1', 'p1', 'p2', 'w1'] and sorted(p) == ['i2', 'p3', 'pb', 'w2'], (sorted(s), sorted(p)))
    ck("the iPhone's place and this screen's tags, on the same photo", s['p2'] == pic('z', True, loc='Silver Lake', tg=['Kellye'], ta=9), s['p2'])
    ck('a field this app does not know stays', s['i1'].get('later') == 'kept')
    ck('a photo deleted on the iPhone does not come back from an edit here', 'pn' not in s and 'pn' not in p and 'pn' not in mine(pg))
    ck('the screen shows all of it', mine(pg) == ['i1', 'i2', 'p1', 'p2', 'p3', 'pb', 'w1', 'w2'], mine(pg))
    ck('the old copy follows', sorted(rec(pg, O + 'pic-Nina')) == mine(pg), sorted(rec(pg, O + 'pic-Nina')))
    close('asleep', pg)

    # an iPhone photo arrives while this screen moves photos with their habit
    pg = open_app(br, tree()); pg.evaluate("()=>{const o=changePart;let once=0;window.__mid=()=>{};changePart=(k,part,f)=>{if(k==='pic'&&!once){once=1;window.__mid();}return o(k,part,f);}}")
    pg.evaluate("(x)=>{window.__mid=()=>{for(const k of ['shared','priv']){const u=window.__T.users.uNina[k],r=JSON.parse(u.pic);r['i'+k]=Object.assign({},x,{sh:k==='shared'});u.pic=JSON.stringify(r);}}}", pic('', True))
    switch(pg, 'z', False); s, p = rec(pg, S + 'pic'), rec(pg, P + 'pic')
    ck('a habit goes private while the iPhone adds: nothing is dropped', sorted(s) == ['ishared', 'pa', 'pn'] and sorted(p) == ['ipriv', 'p1', 'p2', 'p3', 'pb'], (sorted(s), sorted(p)))
    close('move while adding', pg)
    pg = open_app(br, tree(False))
    # moved to the private part on the other device while this screen still has it as shared
    pg.evaluate('__line(false)'); far(pg, S + 'pic', lambda r: r.pop('pa')); far(pg, P + 'pic', lambda r: r.update({'pa': pic('a', False, hp=1)}))
    pg.evaluate("D.pic.Nina.pa.loc='Echo Park';save('pic')"); pg.evaluate('__line(true)'); pg.wait_for_timeout(900)
    q = rec(pg, S + 'pic').get('pa') or rec(pg, P + 'pic').get('pa') or {}
    ck('an edit follows a photo that moved on the other device', q.get('loc') == 'Echo Park' and not ('pa' in rec(pg, S + 'pic') and 'pa' in rec(pg, P + 'pic')), q); close('moved meanwhile', pg)
    pg = open_app(br, tree()); pg.evaluate('__line(false)'); far(pg, S + 'pic', lambda r: r.pop('pn')); far(pg, P + 'pic', lambda r: r.update({'pn': pic('', False)}))
    pg.evaluate("delete D.pic.Nina.pn;save('pic')"); pg.evaluate('__line(true)'); pg.wait_for_timeout(600)
    ck('so does a delete', 'pn' not in rec(pg, S + 'pic') and 'pn' not in rec(pg, P + 'pic') and 'pn' not in mine(pg)); close('deleted meanwhile', pg)

    # the line drops mid save, a refused save, and a list that cannot be read
    for landed in (0, 1):
        pg = open_app(br, tree()); pg.evaluate('l=>{window.__DROP=1;window.__LANDED=l;}', landed); add(pg, 'w1', pic('', True)); pg.wait_for_timeout(500)
        ck(f'line dropped mid save ({landed}): the photo is there', sorted(rec(pg, S + 'pic')) == ['p1', 'p2', 'pa', 'pn', 'w1'], sorted(rec(pg, S + 'pic'))); close('dropped line', pg)
        pg = open_app(br, tree()); pg.evaluate('l=>{window.__DROP=1;window.__LANDED=l;}', landed); pg.evaluate("delete D.pic.Nina.pn;save('pic')"); pg.wait_for_timeout(500)
        ck(f'line dropped mid delete ({landed}): only that one is gone', sorted(rec(pg, S + 'pic')) == ['p1', 'p2', 'pa'] and len(rec(pg, P + 'pic')) == 2); close('dropped delete', pg)
    pg = open_app(br, tree()); pg.evaluate("window.__REFUSE='shared/pic'"); add(pg, 'w1', pic('', True)); pg.wait_for_timeout(500)
    ck('a refused photo comes off the screen, and nothing else does', mine(pg) == ALL, mine(pg)); close('refused', pg)
    t0 = tree(); t0['users']['uNina']['shared']['pic'] = '{broken'; pg = open_app(br, t0); add(pg, 'w1', pic('', True)); pg.wait_for_timeout(500)
    ck('a list that cannot be read is never written over', pg.evaluate("window.__T.users.uNina.shared.pic") == '{broken'); close('unreadable', pg)

    # with real taps: the place, a tag, and delete
    pg = open_app(br, tree()); pg.evaluate("location.hash='#photo/Nina.pn'"); pg.wait_for_timeout(300)
    for _ in range(2): pg.locator('[data-act=picdel]').click(); pg.wait_for_timeout(200)
    pg.wait_for_timeout(500)
    ck('Delete takes out that photo and its files', state(pg, 'pn') == ('', '', '') and sorted(rec(pg, S + 'pic')) == ['p1', 'p2', 'pa'], state(pg, 'pn')); close('taps', pg)

    whole = [w for ws in WR for w in ws if w['op'] == 'update' and any(k.endswith('/shared/pic') or k.endswith('/priv/pic') for k in w['value'])]
    ck('the photo list is never written whole', not whole, whole[:2])
    br.close()

with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': tree(), 'runs': WR}, f)
js = r"""
const path=require('path'),t=require(path.join(process.argv[1],'node_modules','targaryen')),rules=require(path.join(process.argv[2],'firebase-rules.json')),{seed,runs}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let bad=[],n=0;for(const ws of runs)for(const w of ws){const d=t.database(rules,seed).as({uid:'uNina'}),o=w.op==='update'?w.value:{[w.path]:w.value},u={};for(const k in o)if(!k.startsWith('recalData/'))u['/'+k]=o[k];
if(!Object.keys(u).some(k=>/^\/pics|\/pic$/.test(k)))continue;n++;if(!d.update('/',u).allowed)bad.push(Object.keys(u).join());}console.log(JSON.stringify({bad,n}));"""
r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), f.name], capture_output=True, text=True)
try: out = json.loads(r.stdout.strip().splitlines()[-1])
except Exception: out = {}
ck('firebase-rules.json allows every photo save', out.get('bad') == [] and out.get('n', 0) >= 10, (out, r.stderr[-200:]))
print(f'{checks-fails} of {checks} passed'); sys.exit(1 if fails else 0)
