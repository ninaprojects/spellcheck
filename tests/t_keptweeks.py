"""A finished week keeps its points (Nina, Jan 1, 2027: "Keep the points"). Sharing a habit, making one private or changing a goal never changes a
week that is over, and each person's own app saves only numbers, once. The fake database is the one from t_onetick.py. Never touches the real one."""
import os, re, sys, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, 't_onetick.py'), encoding='utf-8').read().split('\nwith sync_playwright()')[0].split('"""', 2)[2])  # its fake database and helpers
W0 = datetime.date.fromisoformat(re.search(r"const RACE_START='([\d-]+)'", open(APP, encoding='utf-8').read()).group(1))
d = lambda n: (W0 + datetime.timedelta(days=n)).isoformat()
WK, NOW = S + 'weeks', datetime.datetime.combine(W0 + datetime.timedelta(days=9), datetime.time(9, 30))        # the Wednesday after the first week
def tree(**kept):
    t = seed(); u = t['users']['uNina']
    u['shared']['habits'] = J({'a': hab('a', 'Move', True), 'w': hab('w', 'Water', True, type='number', target=4)})
    u['priv']['habits'] = J({'b': hab('b', 'Secret thing', False)})
    u['shared']['log'] = J({d(0): {'a': 1}, d(1): {'a': 1, 'w': 4, '_spell_x': 1}, d(8): {'a': 1}}); u['priv']['log'] = J({d(i): {'b': 1} for i in (0, 3, 4, 8)})
    t['groups']['coven']['members']['uKellye'] = {'seat': '2', 'code': 'COVENABC', 'at': 2}; t['groups']['coven']['seats']['2'] = 'uKellye'; t['claims']['Kellye'] = 'uKellye'
    # Kellye made their only habit private: their week is a saved one
    t['users']['uKellye'] = {'person': 'Kellye', 'at': 1, 'groups': {'coven': 1}, 'shared': {'name': 'Kellye', 'prof': PROF, 'weeks': J({d(0): [1, 1, 1, 0, 0, 0, 1]})}}
    u['shared'].update(kept); return t
def app(br, t, **k):
    pg = None; real = br.new_context
    def ctx(**a): c = real(**a); c.clock.install(time=NOW); return c
    br.new_context = ctx
    try: pg = open_app(br, t, **k)
    finally: br.new_context = real
    pg.wait_for_timeout(600); return pg
week = lambda pg: pg.evaluate("w=>raceRows(null,w,addDays(w,6)).filter(x=>x.pts).map(x=>[x.p,x.pts,x.checks])", d(0))
won = lambda pg: pg.evaluate("w=>weekCover(null,w).won", d(0))
live = lambda pg: pg.evaluate("w=>pointsFor('Nina',addDays(w,7),addDays(w,13)).checks", d(0))
def switch(pg, hid, on):
    pg.evaluate(f"location.hash='#habit/{hid}'"); pg.wait_for_timeout(300); pg.locator(f'[data-act=hshare][data-v="{int(on)}"]').first.click(); pg.wait_for_timeout(900)

with sync_playwright() as pw:
    br = pw.chromium.launch()
    pg = app(br, tree())
    ck('the finished week is saved, seven numbers and nothing else', rec(pg, WK) == {d(0): [1, 2, 0, 0, 0, 0, 0]}, rec(pg, WK))
    first = week(pg)
    ck("a friend's saved week counts, with no habit in sight", first == [['Kellye', 80, 4], ['Nina', 50, 4]], first)
    ck('the week you are in is counted live', live(pg) == 1)
    switch(pg, 'b', True)
    ck('sharing a habit: the old week stands', week(pg) == first and won(pg) == ['Kellye'], week(pg))
    ck('and this week counts it from Monday', live(pg) == 2)
    switch(pg, 'a', False)
    ck('making one private: the old week stands', week(pg) == first, week(pg))
    ck('and this week loses it', live(pg) == 1)
    pg.evaluate("(()=>{D.habits.Nina.w.target=9;save('habits');})()"); pg.wait_for_timeout(600)
    ck('a higher goal: the old week stands', week(pg) == first, week(pg))
    ck('it was saved once', len([w for w in pg.evaluate('__W') if w.get('path') == WK]) == 1)
    ck('nothing of it goes to the old data', not [p for p in pg.evaluate('Object.keys(__T.recalData)') if 'weeks' in p])
    close('changes', pg)

    pg = app(br, tree(weeks=J({d(0): [3, 3, 3, 3, 3, 3, 3]})))
    ck('a saved week is never written again', rec(pg, WK) == {d(0): [3] * 7} and not [w for w in pg.evaluate('__W') if w.get('path') == WK])
    ck('and it counts', week(pg)[0] == ['Nina', 210, 22], week(pg))
    close('saved before', pg)

    pg = app(br, tree(weeks='{broken'))
    ck('one that cannot be read is left alone', pg.evaluate("__T.users.uNina.shared.weeks") == '{broken')
    WR.append(pg.evaluate('__W')); pg.context.close()
    br.close()

with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f: json.dump({'seed': tree(), 'runs': WR}, f)
js = r"""
const path=require('path'),t=require(path.join(process.argv[1],'node_modules','targaryen')),rules=require(path.join(process.argv[2],'firebase-rules.json')),{seed,runs}=JSON.parse(require('fs').readFileSync(process.argv[3],'utf8'));
let ok=0,bad=0,seen=0;for(const ws of runs)for(const w of ws){if(!String(w.path).endsWith('/shared/weeks'))continue;t.database(rules,seed).as({uid:'uNina'}).write('/'+w.path,w.value).allowed?ok++:bad++;
if(t.database(rules,seed).as({uid:'uKellye'}).write('/'+w.path,w.value).allowed)seen++;}console.log(JSON.stringify({ok,bad,seen}));"""
r = subprocess.run(['node', '-e', js, os.path.join(HERE, 'rules'), os.path.join(HERE, '..'), f.name], capture_output=True, text=True)
ck('the rules let you save your own, and nobody else', r.stdout.strip() == '{"ok":1,"bad":0,"seen":0}', (r.stdout, r.stderr[-200:]))
print(f'\n{checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
