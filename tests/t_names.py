"""Names as labels, any tick counts, the push switches and where a push lands (roadmap step 6, Dec 23, 2026). New data mode, on the
same fake Firebase as t_groups.py. Never touches the real database."""
import os, sys, json, re
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, 't_groups.py'), encoding='utf-8').read().split('\nwith sync_playwright')[0].replace("window.__USER='uNina'", "window.__USER=window.__USER||'uNina'"))
T = lambda pg, p: pg.evaluate("p=>{let n=__T;for(const k of p.split('/')){if(n==null)return null;n=n[k];}return n===undefined?null:n;}", p)
W = lambda pg: pg.evaluate("__W.map(w=>w.op==='update'?Object.keys(w.value).map(k=>(w.path?w.path+'/':'')+k):[w.path]).flat()")
text = lambda pg: pg.inner_text('#app')

def world():
    t = seed()
    t['users']['uErin']['shared'].update({
        'qa': J({TODAY: {'t': '@Nina knows', 'at': 1}}),
        'cmt': J({'f:uErin:e1:' + TODAY: [{'id': 'c1', 't': 'hello @Nina and @Kellye', 'at': 2, 'tg': ['Nina']}]}),
        'cur': J({'reading': {'t': 'Dune'}, 'hist': [{'f': 'reading', 't': 'Dune', 'at': TODAY + 'T20:00:00.000Z'}]}),
        'vibe': J({'l': []})})
    t['users']['uErin'].pop('person'); t['users']['uErin']['name'] = 'Erin'
    t['claims']['erin'] = 'uErin'
    t['users']['uKellye']['shared']['log'] = J({})
    t['recalData'] = {'recal-notif-prefs:Nina': J({'vibe': False, 'nudge': False})}
    return t

with sync_playwright() as pw:
    # ---------- names are labels ----------
    b, pg, errs = open_app(pw, world())
    ck('keys: the coven keep their first names, everyone else is their account id', sorted(pg.evaluate('PEOPLE')) == ['Kellye', 'Nina', 'uErin'], pg.evaluate('PEOPLE'))
    shown = ''
    for h in ['#today', '#coven', '#standings', '#photos', '#person/uErin', '#people', '#group/sage', '#sky', '#me', '#me/settings', '#habits']:
        go(pg, h); shown += '\n' + text(pg)
        labels = pg.evaluate("[...document.querySelectorAll('#app [aria-label],#app [alt]')].map(e=>(e.getAttribute('aria-label')||'')+' '+(e.getAttribute('alt')||'')).join('\\n')")
        ck(f'{h}: a key is never shown, on screen or to a screen reader', 'uErin' not in text(pg) and 'uErin' not in labels, re.findall(r'.{30}uErin.{20}', text(pg) + labels)[:3])
    ck('the friend shows by name', 'Erin' in shown)
    go(pg, '#person/uErin'); ck('their page opens by key, titled with the name', pg.locator('.h1').first.inner_text() == 'Erin', text(pg)[:200])
    go(pg, '#coven')
    pg.evaluate("ui.cmt={id:'f:uErin:e1:%s',o:'uErin'};render()" % TODAY); pg.wait_for_timeout(200)
    ck('an @name in a comment links to the person', pg.evaluate("[...document.querySelectorAll('.cmt .mention')].map(a=>a.getAttribute('href')+' '+a.textContent)") == ['#me @Nina', '#person/Kellye @Kellye'], pg.evaluate("[...document.querySelectorAll('.cmt')].map(a=>a.outerHTML)"))
    ck('typing @Er and picking them writes the name and saves the key', pg.evaluate("(()=>{const i=document.getElementById('cmt-in');i.value='hey @Er';i.setSelectionRange(7,7);ui.cmtText=i.value;atSuggest('cmt',i);const l=[...document.querySelectorAll('#at-cmt button')].map(x=>x.textContent);atPick('cmt','uErin');return [l.map(x=>/Erin$/.test(x)),i.value,tagsOf(null,i.value,me)];})()") == [[True], 'hey @Erin ', ['uErin']])
    ck('the tag button takes the name out again', pg.evaluate("(()=>{tagToggle('cmt','uErin');return document.getElementById('cmt-in').value.trim();})()") == 'hey')

    # ---------- changing your name ----------
    go(pg, '#me/settings')
    ck('Settings: Change name sits beside Signed in as', 'Signed in as Nina.' in text(pg) and pg.locator('[data-act=namechange]').count() == 1)
    pg.click('[data-act=namechange]'); pg.wait_for_timeout(150)
    ck('the box starts with the name and is big enough not to zoom', pg.input_value('#newname') == 'Nina' and float(pg.evaluate("parseFloat(getComputedStyle(document.getElementById('newname')).fontSize)")) >= 16)
    if SHOTS: pg.locator('#newname').scroll_into_view_if_needed(); shot(pg, 'change-name')
    pg.fill('#newname', 'Erin'); pg.click('[data-act=namesave]'); pg.wait_for_timeout(250)
    ck('a name someone holds is refused, with an approved line, and nothing is saved', pg.evaluate("NAME_TAKEN.some(t=>t.replace('{a}','an').replace('{name}','Erin').replace('{names}','Erins')===ui.nameEdit.err)") and T(pg, 'users/uNina/shared/name') == 'Nina' and pg.input_value('#newname') == 'Erin', pg.evaluate('ui.nameEdit'))
    pg.fill('#newname', 'kellye'); pg.click('[data-act=namesave]'); pg.wait_for_timeout(250)
    ck("a coven member's name is taken in every spelling", T(pg, 'users/uNina/shared/name') == 'Nina')
    pg.evaluate('__W.length=0'); pg.fill('#newname', '  Nina   Bee '); pg.click('[data-act=namesave]'); pg.wait_for_timeout(300)
    first = pg.evaluate("Object.keys((__W.find(w=>w.op==='update')||{value:{}}).value).sort()")
    ck('the name, what friends see and its claim land in one write', first == ['claims/nina bee', 'users/uNina/name', 'users/uNina/shared/name'] and T(pg, 'users/uNina/shared/name') == 'Nina Bee' and T(pg, 'claims/nina bee') == 'uNina', first)
    ck('the key does not move: person, old claim and history stay', T(pg, 'users/uNina/person') == 'Nina' and T(pg, 'claims/Nina') == 'uNina' and pg.evaluate("me==='Nina'&&!!D.habits.Nina.a") is True)
    ck('Settings shows the new name', 'Signed in as Nina Bee.' in text(pg))
    go(pg, '#standings'); ck('Standings shows it', 'Nina Bee' in rows(pg), rows(pg))
    go(pg, '#coven'); pg.evaluate("ui.cmt={id:'f:uErin:e1:%s',o:'uErin'};render()" % TODAY); pg.wait_for_timeout(200)
    ck('an older @Nina still points at the same person, by the new name', pg.evaluate("document.querySelector('.cmt .mention').getAttribute('href')+' '+document.querySelector('.cmt .mention').textContent") == '#me @Nina Bee')
    go(pg, '#me/settings'); pg.click('[data-act=namechange]'); pg.fill('#newname', 'Nina'); pg.click('[data-act=namesave]'); pg.wait_for_timeout(300)
    ck('going back to the first name works', T(pg, 'users/uNina/shared/name') == 'Nina' and 'Signed in as Nina.' in text(pg), pg.evaluate('ui.nameEdit'))

    # ---------- any tick counts ----------
    go(pg, '#today')
    ck('ring: nothing done, no ring', pg.evaluate("anyShared('Nina',todayK())||anyShared('Kellye',todayK())") is False)
    pg.evaluate("D.habits.Nina.z={id:'z',name:'Hush',type:'yesno',days:[1,1,1,1,1,1,1],shared:false,created:2,createdDay:'2026-11-01'};save('habits');setVal('z',todayK(),1)"); pg.wait_for_timeout(300)
    ck('ring: your own private tick counts', pg.evaluate("anyShared('Nina',todayK())") is True)
    ck('ring: points still count shared things only', pg.evaluate("pointsFor('Nina',todayK(),todayK()).pts") == 0)
    ck('a private tick is never saved where friends can read', 'z' not in json.loads(T(pg, 'users/uNina/shared/log') or '{}').get(TODAY, {}) and 'Hush' not in T(pg, 'users/uNina/shared/habits'))
    pg.evaluate("firebase.database().ref('users/uKellye/shared/up').set(JSON.stringify({[todayK()]:1}))"); pg.wait_for_timeout(300)
    ck('ring: a friend whose only tick is private gets it from the saved day', pg.evaluate("anyShared('Kellye',todayK())") is True and 'Waiting on Kellye' not in (pg.locator('.strip').get_attribute('aria-label') or ''))

    # ---------- switches ----------
    go(pg, '#me/settings')
    q = pg.locator('[data-act=quietpref]'); v = pg.locator('[data-act=vibepref]')
    ck("switches: the ones already set carry over, Tell friends I'm in starts on", v.get_attribute('aria-checked') == 'false' and q.get_attribute('aria-checked') == 'true')
    if SHOTS: q.scroll_into_view_if_needed(); shot(pg, 'switches')
    q.click(); pg.wait_for_timeout(300)
    new = json.loads(T(pg, 'users/uNina/priv/notif')); old = json.loads(T(pg, 'recalData/recal-notif-prefs:Nina'))
    ck('switches: saved with every other switch kept, in both places', new == {'vibe': False, 'nudge': False, 'quiet': False} == old and pg.locator('[data-act=quietpref]').get_attribute('aria-checked') == 'false', [new, old])

    # ---------- the push address ----------
    pg.evaluate("""async()=>{Object.defineProperty(Notification,'permission',{get:()=>'granted',configurable:true});
      Object.defineProperty(navigator,'serviceWorker',{value:{ready:Promise.resolve({})},configurable:true});firebase.messaging=()=>({getToken:()=>Promise.resolve('tok-1')});await enableNotifs(true);}""")
    ck('push address: saved in the new place, and still in the old one', json.loads(T(pg, 'users/uNina/priv/push/web') or '{}').get('t') == 'tok-1' and T(pg, 'recalData/recal-fcm-token:Nina') == 'tok-1')
    pg.evaluate('__W.length=0'); pg.evaluate('async()=>{await enableNotifs(true)}')
    ck('push address: the same one is not written again', W(pg) == [], W(pg))

    # ---------- the schedule for the Worker ----------
    pg.evaluate("__T.users.uNina.priv.sched=JSON.stringify({ios:{keep:1}});BREW_OK=true;_schedAt=0;_schedLast='';writeSched()"); pg.wait_for_timeout(300)
    sc = json.loads(T(pg, 'users/uNina/priv/sched'))
    want = pg.evaluate("(()=>{const o={};for(let i=0;i<14;i++){const k=addDays(todayK(),i);const ws=weekStart(k);if(!['Waxing Moon','Waning Moon'].includes(spellSlot(ws))&&quarterEvents(ws,addDays(ws,6))[0].k===k)o[k]=spellSlot(ws);}return o;})()")
    ck('schedule: the days the Moon turns are in it, named like the spell card', sc.get('spell') == want and len(want) >= 1, [sc.get('spell'), want])
    ck('schedule: a field from the iPhone app is kept', sc.get('ios') == {'keep': 1}, list(sc))

    # ---------- where a push lands ----------
    def land(t): pg.evaluate("location.hash='#habits'"); pg.wait_for_timeout(150); pg.evaluate("t=>openTarget(t)", t); pg.wait_for_timeout(900); return pg.evaluate('location.hash')
    seen = "s=>{const e=document.querySelector(s);if(!e)return false;const r=e.getBoundingClientRect();return r.top>=0&&r.top<innerHeight-60;}"
    ck('land: the sky', land('sky') == '#sky')
    for t in ['habits', 'spell', 'coven']:
        ck(f'land: Today, with the {t} on screen', land('today:' + t) == '#today' and pg.evaluate(seen, f'[data-land="{t}"]'))
    ck('land: standings', land('standings') == '#standings')
    ck("land: a friend's page", land('person:uErin') == '#person/uErin' and pg.locator('.h1').first.inner_text() == 'Erin')
    ck('land: someone who left goes to The Tea', land('person:nobody') == '#coven')
    ck('land: the vote is on screen', land('vote') == '#coven' and pg.evaluate(seen, '[data-land="vote"]'))
    ck('no page errors', not errs, errs); b.close()

    # ---------- recalData closed, and someone who was never in it ----------
    t = world(); t['config'] = {'oldData': 'closed'}
    b, pg, errs = open_app(pw, t); pg.wait_for_timeout(300); pg.evaluate('__W.length=0')
    pg.evaluate("setVal('a',todayK(),1);D.qa.Nina={x:1};save('qa');prefSet('vibe',true)"); pg.wait_for_timeout(500)
    ck('closed: nothing more is written to recalData, the new places still are', W(pg) and not any(x.startswith('recalData') for x in W(pg)) and 'users/uNina/shared/qa' in W(pg), W(pg)); b.close()

    b = pw.chromium.launch(); pg = b.new_page(viewport={'width': 390, 'height': 844}); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('**/*', lambda r: r.fulfill(status=200, content_type='application/javascript', body=STUB if 'firebase-app-compat' in r.request.url else '') if 'firebasejs' in r.request.url else (r.abort() if r.request.url.startswith('http') else r.continue_()))
    pg.add_init_script("window.__SEED=%s;window.__USER='uErin';" % J(J(world())))
    pg.goto('file://' + APP + '?data=new#today'); pg.wait_for_timeout(1200)
    ck('someone outside the coven: the app starts as them, by account id', pg.evaluate('DATA_NEW&&me') == 'uErin', pg.evaluate('me'))
    pg.evaluate("__W.length=0;D.qa[me]={x:1};save('qa');setVal('e1',todayK(),0)"); pg.wait_for_timeout(400)
    ck('someone outside the coven is never copied to recalData', W(pg) and not any(x.startswith('recalData') for x in W(pg)), W(pg))
    ck('and nothing they see shows an id', 'uErin' not in text(pg), text(pg)[:300])
    ck('no page errors for them', not errs, errs); b.close()

print(f'\n{checks} checks, {fails} failed'); sys.exit(1 if fails else 0)
