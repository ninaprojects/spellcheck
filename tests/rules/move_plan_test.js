// The coven's one-time move, plan only (tools/move-plan.mjs). Checks on made-up data that every record and photo
// round-trips, that nothing private lands in a shared part, that the split matches index.html's own splitOf, and that
// each person's writes pass firebase-rules.json when made as her. Nothing here touches the real database.
const path = require('path');
const fs = require('fs');
const vm = require('vm');
const targaryen = require('targaryen');
const rules = require(path.join(__dirname, '..', '..', 'firebase-rules.json'));
let fails = 0, checks = 0;
const ck = (name, ok, extra) => { checks++; if (!ok) { fails++; console.log('FAIL ' + name + (extra ? ' ' + JSON.stringify(extra).slice(0, 400) : '')); } };

(async () => {
  const M = await import(path.join(__dirname, '..', '..', 'tools', 'move-plan.mjs'));
  const IMG = 'data:image/jpeg;base64,' + 'A'.repeat(200);
  const habitsN = { h1: { name: 'Walk', shared: true }, h2: { name: 'Therapy', shared: false } };
  const all = {
    'h3-habits-Nina': JSON.stringify(habitsN),
    'h3-log-Nina': JSON.stringify({ '2026-12-01': { h1: 1, h2: 1, _spell_w49: 1, gone: 1 }, '2026-12-02': { h2: 1 } }),
    'h3-ts-Nina': JSON.stringify({ '2026-12-01': { h1: 111, h2: 222 } }),
    'h3-pic-Nina': JSON.stringify({ p1: { sh: true, hid: 'h1' }, p2: { sh: false, hid: 'h2' } }),
    'h3-pic-Nina-p1': IMG, 'h3-pic-Nina-p1-t': IMG, 'h3-pic-Nina-p2': IMG, 'h3-pic-Nina-p2-t': IMG, 'h3-pic-Nina-orphan': IMG,
    'h3-prof-Nina': JSON.stringify({ setup: true, sun: 'Aries' }),
    'h3-vote-Nina': JSON.stringify({ w: 'h1' }),
    'h3-sched-Nina': JSON.stringify({ tz: 'America/Chicago', brew: {} }),
    'h3-qa-Nina': JSON.stringify({ '2026-12-01': { t: 'hi', tg: ['Lauren'] } }),
    'h3-cmt-Nina': JSON.stringify({ 'f:x': [{ id: 'c1', t: 'yay', at: 1 }] }),
    'h3-shr-Nina': JSON.stringify([{ id: 's1', url: 'https://x.test' }]),
    'h3-vibe-Nina': JSON.stringify({ l: [] }),
    'h3-habits-Lauren': JSON.stringify({ a: { name: 'Read', shared: true } }),
    'h3-log-Lauren': JSON.stringify({ '2026-12-01': { a: 1 } }),
    'h3-pic-Lauren-z9': 'not an image',
    'h3-habits-Kellye': JSON.stringify({ k: { name: 'Swim', shared: true } }),
    'h3-push-state': JSON.stringify({ oneOff: {} }), 'h3-cmt-push-state': '{}',
    'recal-fcm-token:Nina': 'tok', 'recal:Nina': { old: 1 }, 'r2:recal-qa:Lauren': { a: 1 },
    'h3-habits-Erin': '{}'
  };
  const uidOf = { Nina: 'uNina', Lauren: 'uLauren', Kellye: 'uKellye' };
  const plan = M.movePlan(all, uidOf, 'coven');
  const R = plan.records, P = plan.pics;

  ck('round-trip: no problems', M.checkPlan(all, uidOf, 'coven', plan).length === 0, M.checkPlan(all, uidOf, 'coven', plan));
  ck('name written for each person', R['users/uNina/shared/name'] === 'Nina' && R['users/uKellye/shared/name'] === 'Kellye');
  ck('shared habit in shared, private habit in priv', JSON.parse(R['users/uNina/shared/habits']).h1 && !JSON.parse(R['users/uNina/shared/habits']).h2 && JSON.parse(R['users/uNina/priv/habits']).h2);
  const sl = JSON.parse(R['users/uNina/shared/log']), ql = JSON.parse(R['users/uNina/priv/log']);
  ck('check-ins follow their habit', sl['2026-12-01'].h1 === 1 && !sl['2026-12-01'].h2 && ql['2026-12-01'].h2 === 1 && ql['2026-12-02'].h2 === 1 && !sl['2026-12-02']);
  ck('the weekly spell is shared', sl['2026-12-01']._spell_w49 === 1);
  ck('a check-in for a deleted habit stays private', ql['2026-12-01'].gone === 1 && !sl['2026-12-01'].gone);
  ck('done times follow their habit', JSON.parse(R['users/uNina/shared/ts'])['2026-12-01'].h1 === 111 && JSON.parse(R['users/uNina/priv/ts'])['2026-12-01'].h2 === 222);
  ck('vote goes to the home group', R['groups/coven/data/uNina/vote'] === all['h3-vote-Nina'] && !R['users/uNina/shared/vote']);
  ck('sched is private and keeps the time zone', JSON.parse(R['users/uNina/priv/sched']).tz === 'America/Chicago' && !R['users/uNina/shared/sched']);
  ck('everything else is shared, word for word', ['prof', 'qa', 'cmt', 'shr', 'vibe'].every(k => R['users/uNina/shared/' + k] === all['h3-' + k + '-Nina']));
  ck('photo files follow the index', P['pics/uNina/shared/p1'] && P['pics/uNina/shared/p1-t'] && P['pics/uNina/priv/p2'] && P['pics/uNina/priv/p2-t'] && !P['pics/uNina/shared/p2']);
  ck('a photo file with no index entry is shared, like picSh', !!P['pics/uNina/shared/orphan']);
  ck('photo files are not in the records write', !Object.keys(R).some(k => k.startsWith('pics/')));
  ck('a non-image is skipped and reported', !Object.keys(P).some(k => k.includes('z9')) && plan.report.skipped.some(s => s.includes('h3-pic-Lauren-z9')));
  ck('worker state, push addresses and old rounds are not moved', !Object.values(R).includes(all['h3-push-state']) && plan.report.notMoved.includes('h3-habits-Erin') && !plan.report.notMoved.includes('h3-push-state'));
  ck('someone with no account yet is skipped and reported', (() => { const p2 = M.movePlan(all, { Nina: 'uNina', Kellye: '' }, 'coven'); return p2.report.skipped.some(s => s.startsWith('Kellye')) && !Object.keys(p2.records).some(k => k.includes('undefined')); })());
  ck('the plan never changes the snapshot', all['h3-log-Nina'] === JSON.stringify({ '2026-12-01': { h1: 1, h2: 1, _spell_w49: 1, gone: 1 }, '2026-12-02': { h2: 1 } }));
  ck('a broken record is left in place and reported', (() => { const p3 = M.movePlan({ ...all, 'h3-qa-Nina': '{oops' }, { Nina: 'uNina' }, 'coven'); return !p3.records['users/uNina/shared/qa'] && p3.report.skipped.some(s => s.includes('h3-qa-Nina')); })());
  ck('checkPlan catches a dropped record', M.checkPlan(all, uidOf, 'coven', { records: { ...R, 'users/uNina/shared/qa': undefined }, pics: P }).some(s => s.includes('qa')));
  ck('checkPlan catches a private habit leaking into shared', (() => { const bad = { ...R, 'users/uNina/shared/habits': JSON.stringify(habitsN) }; return M.checkPlan(all, uidOf, 'coven', { records: bad, pics: P }).some(s => s.includes('private habit h2')); })());

  // Same split as the app's own splitOf (index.html), run on the same data.
  const html = fs.readFileSync(path.join(__dirname, '..', '..', 'index.html'), 'utf8');
  const grab = (name) => { const i = html.indexOf('function ' + name + '('); let d = 0, j = html.indexOf('{', i); for (; j < html.length; j++) { if (html[j] === '{') d++; else if (html[j] === '}' && !--d) break; } return html.slice(i, j + 1); };
  const ctx = { D: { habits: { Nina: habitsN } }, me: 'Nina' }; vm.createContext(ctx);
  vm.runInContext(grab('sharedHid') + '\n' + grab('splitOf') + '\n' + grab('mergeParts') + '\n' + grab('newPath') + '\nthis.splitOf=splitOf;this.mergeParts=mergeParts;this.newPath=newPath;', ctx);
  for (const kind of ['habits', 'log', 'ts', 'pic']) {
    const v = JSON.parse(all['h3-' + kind + '-Nina']);
    ck('same split as the app for ' + kind, JSON.stringify(ctx.splitOf(kind, v)) === JSON.stringify(M.splitFor(kind, v, habitsN)));
  }
  ctx.NX = { uidOf: { Nina: 'uNina' }, home: 'coven' };
  ck('same paths as the app', ['habits', 'qa', 'vote', 'sched'].every(k => ['shared', 'priv'].every(part => ctx.newPath(k, 'Nina', part) === M.pathFor(k, 'uNina', 'coven', part))));

  // Each person's part of the plan, written as her, passes the published rules.
  const NOW = 1765300000000;
  const seed = {
    users: { uNina: { person: 'Nina', at: NOW }, uLauren: { person: 'Lauren', at: NOW }, uKellye: { person: 'Kellye', at: NOW } },
    claims: { Nina: 'uNina', Lauren: 'uLauren', Kellye: 'uKellye' },
    groups: { coven: { info: { name: 'the coven', by: 'uNina', at: NOW }, members: { uNina: { seat: '1', code: 'COVENABC', at: NOW }, uLauren: { seat: '3', code: 'COVENABC', at: NOW }, uKellye: { seat: '2', code: 'COVENABC', at: NOW } }, seats: { 1: 'uNina', 2: 'uKellye', 3: 'uLauren' } } },
    codes: { COVENABC: { g: 'coven', n: 'the coven' } }
  };
  for (const uid of Object.values(uidOf)) {
    const mine = {};
    for (const [k, v] of Object.entries({ ...R, ...P })) if (k.includes('/' + uid + '/')) mine['/' + k] = v;
    const r = targaryen.database(rules, seed).as({ uid }).update('/', mine);
    ck('rules: ' + uid + "'s own part passes when written as her", r.allowed, r.info && r.info.slice(0, 300));
    const other = Object.values(uidOf).find(x => x !== uid);
    ck('rules: someone else cannot write ' + uid + "'s part", !targaryen.database(rules, seed).as({ uid: other }).update('/', mine).allowed);
  }
  console.log(`move_plan_test.js: ${checks} checks, ${fails} failed`);
  process.exit(fails ? 1 : 0);
})();
