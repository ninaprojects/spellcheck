// Tests the push Worker end to end with an in-memory Firebase and a fake notification service.
// Run:  node tests/worker_test.mjs
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SRC = process.env.SPELLCHECK_WORKER || path.join(HERE, '..', 'workers', 'push', 'spellcheck-push-worker.js');
const tmp = path.join(os.tmpdir(), 'spellcheck-push-under-test.mjs');
fs.writeFileSync(tmp, fs.readFileSync(SRC, 'utf8'));
const W = await import(pathToFileURL(tmp).href + '?t=' + Date.now());

const PEOPLE = ['Nina', 'Kellye', 'Lauren', 'Carolina'];
const { privateKey } = crypto.generateKeyPairSync('rsa', { modulusLength: 2048, privateKeyEncoding: { type: 'pkcs8', format: 'pem' }, publicKeyEncoding: { type: 'spki', format: 'pem' } });
const env = { FIREBASE_SERVICE_ACCOUNT: JSON.stringify({ private_key: privateKey, client_email: 'test@example.iam', project_id: 'test-project' }) };

let results = [];
function check(name, ok, detail) { results.push(!!ok); console.log((ok ? 'PASS ' : 'FAIL ') + name + (!ok && detail !== undefined ? '  [' + JSON.stringify(detail) + ']' : '')); }

// ---- fake world ----
let store, pushes;
let root = {}, gone = new Set(), rootReads = 0; // root: everything outside recalData; gone: phone addresses Google no longer knows
let copyMode = 'ok', copyFetches = 0, prefetches = 0, prefetchDown = false;
function resetWorld() {
  store = {}; pushes = [];
  for (const p of PEOPLE) store['recal-fcm-token:' + p] = 'token-' + p;
  root = {}; gone = new Set(); W.forgetForTests();
}
globalThis.fetch = async (url, opts = {}) => {
  url = String(url);
  if (url.startsWith('https://cast-and-check-default-rtdb.firebaseio.com/recalData.json?')) { // key range read (orderBy $key)
    prefetches++;
    if (prefetchDown) return new Response('down', { status: 503 });
    const q = new URL(url).searchParams;
    const a = JSON.parse(q.get('startAt')), b = JSON.parse(q.get('endAt'));
    const out = {};
    for (const k of Object.keys(store).sort()) if (k >= a && k <= b) out[k] = store[k];
    return new Response(JSON.stringify(out), { status: 200 });
  }
  // One saved value: a key in recalData, or a path anywhere else (which needs the Worker's token, config aside).
  const DBROOT = 'https://cast-and-check-default-rtdb.firebaseio.com/';
  if (url.startsWith(DBROOT)) {
    const u = new URL(url), parts = decodeURIComponent(u.pathname).replace(/^\//, '').replace(/\.json$/, '').split('/');
    const h = Object.fromEntries(Object.entries(opts.headers || {}).map(([k, v]) => [k.toLowerCase(), v]));
    const old = parts[0] === 'recalData';
    if (!old && parts[0] !== 'config' && h.authorization !== 'Bearer fake-access-token') return new Response('{"error":"Permission denied"}', { status: 401 });
    const box = old ? store : parts.slice(0, -1).reduce((o, k) => (o && typeof o === 'object' ? o[k] : undefined), root), key = parts[parts.length - 1];
    let v = box && box[key] !== undefined ? box[key] : null;
    const tag = x => (x == null ? 'null_etag' : crypto.createHash('md5').update(JSON.stringify(x)).digest('hex'));
    const method = opts.method || 'GET';
    if (method === 'GET') {
      if (!old) rootReads++;
      if (u.searchParams.get('orderBy') === '"$key"' && v) {
        const a = u.searchParams.get('startAt'), b = u.searchParams.get('endAt');
        v = Object.fromEntries(Object.entries(v).filter(([k]) => (!a || k >= JSON.parse(a)) && (!b || k <= JSON.parse(b))));
      }
      return new Response(JSON.stringify(v), { status: 200, headers: { etag: tag(v) } });
    }
    if (h['if-match'] && h['if-match'] !== tag(v)) return new Response('conflict', { status: 412, headers: { etag: tag(v) } });
    if (method === 'DELETE') { if (box) delete box[key]; return new Response('null', { status: 200 }); }
    let o = old ? store : root; if (!old) for (const k of parts.slice(0, -1)) o = o[k] = o[k] || {};
    o[key] = JSON.parse(opts.body);
    return new Response('null', { status: 200, headers: { etag: tag(o[key]) } });
  }
  if (url === W.COPY_URL) {
    copyFetches++;
    if (copyMode === 'down') return new Response('nope', { status: 503 });
    if (copyMode === 'junk') return new Response(JSON.stringify({ A: [{ id: 'x', title: 'no star', body: 'bad' }], E: 'nope' }), { status: 200 });
    return new Response(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'), { status: 200 });
  }
  if (url.startsWith('https://oauth2.googleapis.com/token')) return new Response(JSON.stringify({ access_token: 'fake-access-token' }), { status: 200 });
  if (url.includes('fcm.googleapis.com')) {
    const m = JSON.parse(opts.body).message, n = m.notification || m.data;
    if (gone.has(m.token)) return new Response('{"error":{"details":[{"errorCode":"UNREGISTERED"}]}}', { status: 404 });
    pushes.push({ to: m.token.replace(/^(token|ios)-/, ''), on: m.token.startsWith('ios-') ? 'ios' : 'web', sound: !!(m.apns && m.apns.payload.aps.sound), title: n.title, body: n.body, target: m.data.target, k: m.data.k, keys: Object.keys(m.data), notification: 'notification' in m });
    return new Response('{}', { status: 200 });
  }
  return new Response('not mocked: ' + url, { status: 500 });
};
const put = (key, obj) => { store[key] = JSON.stringify(obj); };
const at = (iso) => new Date(iso);
const plus = (iso, sec) => new Date(new Date(iso).getTime() + sec * 1000).toISOString();

// ===== habit tracker pushes (h3) =====
{
  const habit = (o) => Object.assign({ id: 'h' + Math.random().toString(36).slice(2, 7), name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false }, o);
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  const THU_EVE = '2026-11-06T03:30:00Z'; // Thu Nov 5, 7:30pm Pacific
  resetWorld();
  const hRead = habit({ id: 'r1' }); const hDone = habit({ id: 'r2' });
  put('h3-habits-Nina', { r1: hRead });
  put('h3-habits-Kellye', { r2: hDone }); put('h3-log-Kellye', { '2026-11-05': { r2: 1 } });
  put('h3-habits-Carolina', { r3: habit({ id: 'r3' }) }); put('recal-notif-prefs:Carolina', { nudge: false });
  // Lauren has no habits in the new app
  await runH(THU_EVE);
  check('h3 nudge: only the person with a habit still due gets it', pushes.length === 1 && pushes[0].to === 'Nina', pushes);
  const COPY = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'));
  const eveBodies = COPY.E.map(l => l.body.replace(/\{name\}/g, 'Nina'));
  check('h3 nudge: wording is one of the approved evening lines', eveBodies.includes(pushes[0].body) && /\u2726$/.test(pushes[0].title), pushes[0]);
  await runH(plus(THU_EVE, 60));
  check('h3 nudge: once per person per day', pushes.length === 0, pushes);
  await runH('2026-11-05T23:00:00Z'); // 3pm Pacific
  check('h3 nudge: nothing outside the evening window', pushes.length === 0, pushes);
  // weekly habit: only nags when every remaining day is needed
  resetWorld();
  put('h3-habits-Nina', { w1: habit({ id: 'w1', perWeek: 3 }) });
  await runH(THU_EVE); // Thu, 0 of 3, 4 days left including today: not yet
  check('h3 nudge: weekly habit not nagged early in the week', pushes.length === 0, pushes);
  resetWorld();
  put('h3-habits-Nina', { w1: habit({ id: 'w1', perWeek: 3 }) }); put('h3-log-Nina', { '2026-11-02': { w1: 1 } });
  await runH('2026-11-09T03:30:00Z'); // Sun Nov 8, 7:30pm: 1 of 3, need 2, only 1 day left
  check('h3 nudge: weekly habit nagged when every remaining day is needed', pushes.some(x => x.to === 'Nina' && eveBodies.includes(x.body)), pushes);
  // vote reminder, Sunday 6:30pm Pacific
  resetWorld();
  for (const p of ['Nina', 'Kellye', 'Lauren']) put('h3-habits-' + p, { a: habit({ id: 'a' }) });
  put('h3-vote-Nina', { '2026-11-09': 'walk' });
  await runH('2026-11-09T02:30:00Z');
  const VT = COPY.V.map(l => l.title), RT = COPY.R.map(l => l.title);
  const votePush = pushes.filter(x => VT.includes(x.title));
  check('h3 vote reminder: skips people who already voted', votePush.length === 2 && !votePush.some(x => x.to === 'Nina'), pushes);
  check('h3 vote reminder: wording is an approved vote line', votePush.every(x => COPY.V.some(l => l.title === x.title && l.body === x.body)), votePush);
  // result, Monday 9am Pacific
  resetWorld();
  for (const p of ['Nina', 'Kellye', 'Lauren']) put('h3-habits-' + p, { a: habit({ id: 'a' }) });
  put('h3-vote-Nina', { '2026-11-09': 'walk' }); put('h3-vote-Kellye', { '2026-11-09': 'walk' }); put('h3-vote-Lauren', { '2026-11-09': 'tidy' });
  await runH('2026-11-09T17:00:00Z');
  const res = pushes.filter(x => x.body.includes('10 minute walk outside'));
  check('h3 result: winner announced to people using the app', res.length === 3 && pushes.filter(x => RT.includes(x.title)).length === 3, pushes);
  check('h3 result: wording is an approved result line', res.every(x => COPY.R.some(l => l.title === x.title && l.body.replace('{habit}', '10 minute walk outside') === x.body)), res);
  resetWorld();
  for (const p of PEOPLE) put('h3-habits-' + p, { a: habit({ id: 'a' }) });
  await runH('2026-11-09T17:00:00Z');
  check('h3 result: no push when nobody voted', pushes.filter(x => RT.includes(x.title)).length === 0, pushes);
  check('h3 tie break matches the app (stable per week)', W.h3Winner({ a: 'walk', b: 'tidy' }, '2026-11-09') === W.h3Winner({ c: 'tidy', d: 'walk' }, '2026-11-09'));
  check('h3 stays under the call budget', W.callsUsed() < 46, W.callsUsed());
  check('h3 vote and result are switched on (copy approved Nov 11)', W.H3_JOBS_ON.vote === true && W.H3_JOBS_ON.result === true);
}

// ===== h3 morning pushes and the copy file =====
{
  const habit = (o) => Object.assign({ id: 'h' + Math.random().toString(36).slice(2, 7), name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false }, o);
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  const COPY = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'));
  const bodiesOf = (g, who) => COPY[g].map(l => l.body.replace(/\{name\}/g, who));
  // 8:05am Pacific on each weekday of the week of Nov 9 2026 (Mon is Nov 9). PST = UTC-8.
  const MORN = { Mon: '2026-11-09T16:05:00Z', Tue: '2026-11-10T16:05:00Z', Wed: '2026-11-11T16:05:00Z', Thu: '2026-11-12T16:05:00Z', Fri: '2026-11-13T16:05:00Z', Sat: '2026-11-14T16:05:00Z', Sun: '2026-11-15T16:05:00Z' };
  check('copy file: every line is clean (star title, no dashes, no exclamation points, short)', ['A', 'J', 'C', 'E'].every(g => COPY[g].length > 0 && COPY[g].every(l => l.title.endsWith('✦') && !/[–—!]/.test(l.title + l.body) && l.body.length <= 110 && l.title.length <= 30)));
  check('copy file: ids are unique within each group', ['A', 'J', 'C', 'E'].every(g => new Set(COPY[g].map(l => l.id)).size === COPY[g].length));
  check('copy file: held journaling lines (J4, J9, J10) are not in it', !COPY.J.some(l => /^J(4|9|10)/.test(l.id)) && !COPY.J.some(l => /only copy|home here|Plot thickens|Gossip/.test(l.title + l.body)));
  check('copy file: cleanCopy drops lines with links, dashes or no star', (() => { const c = W.cleanCopy({ A: [{ id: 'a', title: 'Hi ✦', body: 'ok' }, { id: 'b', title: 'Hi ✦', body: 'see https://x.com' }, { id: 'c', title: 'Hi', body: 'ok' }, { id: 'd', title: 'Hi ✦', body: 'a — b' }] }); return c.A.length === 1 && c.A[0].id === 'a' && JSON.stringify(c.J.map(l => l.id)) === JSON.stringify(W.H3_FALLBACK.J.map(l => l.id)); })());
  // Which day of the week of Nov 9 each person gets which kind (the mix is shuffled per person and week)
  const DAYS7 = Object.keys(MORN);
  const kindOn = (day, who, jr) => W.morningKind(MORN[day].slice(0, 10), who, jr);
  const findDay = (pred) => DAYS7.find(pred);
  // Weekly mix: 2 rituals, plus 2 journaling days for the Journal habit, stable, different per person, mostly not back to back
  {
    let ok = true, jok = true, stable = true, adjacent = 0, weeks = 0, sameAdj = 0; const sigs = new Set();
    for (let w = 0; w < 40; w++) {
      const ws = new Date(Date.parse('2026-11-09T12:00:00Z') + w * 7 * 86400000).toISOString().slice(0, 10);
      for (const who of PEOPLE) {
        const a = W.weekPlan(ws, who, false), b = W.weekPlan(ws, who, true);
        if (Object.values(a).filter(k => k === 'C').length !== 2 || Object.values(a).some(k => k === 'J')) ok = false;
        if (Object.values(b).filter(k => k === 'C').length !== 2 || Object.values(b).filter(k => k === 'J').length !== 2) jok = false;
        if (JSON.stringify(a) !== JSON.stringify(W.weekPlan(ws, who, false))) stable = false;
        const days = Object.keys(b).map(Number).sort((x, y) => x - y); weeks++;
        if (days.some((d, i) => i && d - days[i - 1] === 1)) adjacent++;
        for (const pl of [a, b]) for (let d = 1; d < 7; d++) if (pl[d] && pl[d] === pl[d - 1]) sameAdj++;
        sigs.add(JSON.stringify(b));
      }
    }
    check('morning mix: 2 ritual days a week, plus 2 journaling days for the Journal habit', ok && jok);
    check('morning mix: the same person and week always get the same plan', stable);
    check('morning mix: shuffled, many different plans across people and weeks', sigs.size > 20, sigs.size);
    check('morning mix: the same kind is never on back-to-back days', sameAdj === 0, sameAdj);
  }
  check('morning mix: a person with no plan day gets a habits line', ['A', 'C'].includes(kindOn('Mon', 'Nina', false)) && W.morningKind('2026-11-09', 'Nina', false) !== 'J');
  // Ritual lines match her habits about two times in three, and never repeat inside her last 8 rituals
  {
    const tidyIds = COPY.C.filter(l => (l.tags || []).includes('tidy')).map(l => l.id);
    let tidyHits = 0;
    for (let i = 0; i < 300; i++) { const l = W.pickRitual(COPY.C, [], 'seed' + i, new Set(['tidy'])); if (tidyIds.includes(l.id)) tidyHits++; }
    check('ritual pick: about two in three match a habit she tracks', tidyHits > 300 * 0.5 && tidyHits < 300 * 0.8, tidyHits);
    let noTags = 0; const ids = new Set();
    for (let i = 0; i < 200; i++) ids.add(W.pickRitual(COPY.C, [], 'x' + i, new Set()).id);
    check('ritual pick: with no matching habit she still gets rituals (all of them in play)', ids.size > 6, ids.size);
    const rec = ['C1', 'C2', 'C3', 'C4', 'C6', 'C7', 'C8', 'C9'];
    let bad = 0; for (let i = 0; i < 200; i++) if (rec.includes(W.pickRitual(COPY.C, rec, 'r' + i, new Set(['tidy', 'move'])).id)) bad++;
    check('ritual pick: nothing from her last 8 rituals comes back', bad === 0, bad);
    const t = W.habitTags([{ preset: 'tidy', name: 'Tidy' }, { name: 'Morning meditation' }, { preset: 'read', name: 'Read' }, { name: 'Evening Journal' }]);
    check('habit tags: the Morning Show counts by preset and by name', W.habitTags([{ preset: 'show', name: 'The Morning Show 8 min' }]).has('show') && W.habitTags([{ name: 'morning show' }]).has('show'));
    check('habit tags: preset id and custom names both count', t.has('tidy') && t.has('meditate') && t.has('journal') && !t.has('move'), [...t]);
    const cc = W.cleanCopy({ C: [{ id: 'z', title: 'Hi ✦', body: 'ok', tags: ['tidy', 'BAD TAG', 5] }] });
    check('copy file: tags are kept and cleaned', JSON.stringify(cc.C[0].tags) === '["tidy"]', cc.C);
    check('copy file: every ritual tag is a known habit tag', COPY.C.every(l => (l.tags || []).every(t => ['move', 'stretch', 'outside', 'call', 'ootd', 'cook', 'tidy', 'meditate', 'journal', 'sleep', 'noscroll', 'show'].includes(t))));
  }

  // Monday: habits line, only to people with something open
  resetWorld(); copyMode = 'ok'; copyFetches = 0;
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) });
  const monDay = findDay(d => ['Nina', 'Kellye', 'Carolina'].every(p => kindOn(d, p, false) === 'A'));
  check('morning: a day exists where all three get a habits line (test setup)', !!monDay);
  put('h3-habits-Kellye', { r2: habit({ id: 'r2' }) }); put('h3-log-Kellye', { [MORN[monDay].slice(0, 10)]: { r2: 1 } }); // already done
  put('recal-notif-prefs:Carolina', { morning: false }); put('h3-habits-Carolina', { r3: habit({ id: 'r3' }) });
  // Lauren is not using the new app
  await runH(MORN[monDay]);
  check('morning: habits line goes to the person with something open', pushes.length === 1 && pushes[0].to === 'Nina' && bodiesOf('A', 'Nina').includes(pushes[0].body), pushes);
  check('morning: no push to someone already done, to the Morning switch off, or to someone not in the new app', !pushes.some(x => ['Kellye', 'Carolina', 'Lauren'].includes(x.to)), pushes);
  check('morning: the name is filled in and no placeholder leaks', pushes.every(x => !/\{|\}/.test(x.title + x.body)), pushes);
  check('morning: wording is fetched once per run', copyFetches === 1, copyFetches);
  await runH(plus(MORN[monDay], 60));
  check('morning: once per person per day', pushes.length === 0, pushes);
  await runH(MORN[monDay].slice(0, 10) + 'T14:00:00Z'); // 6am Pacific
  check('morning: nothing before 8am Pacific', pushes.length === 0, pushes);

  // Tuesday: ritual goes even to someone who is done
  resetWorld(); copyMode = 'ok';
  const ritDay = findDay(d => kindOn(d, 'Kellye', false) === 'C');
  put('h3-habits-Kellye', { r2: habit({ id: 'r2' }) }); put('h3-log-Kellye', { [MORN[ritDay].slice(0, 10)]: { r2: 1 } });
  await runH(MORN[ritDay]);
  check('morning: a ritual day still goes to someone who finished everything', pushes.length === 1 && pushes[0].to === 'Kellye' && bodiesOf('C', 'Kellye').includes(pushes[0].body), pushes);

  // Wednesday: journaling line for the person with the Journal habit only
  resetWorld(); copyMode = 'ok';
  const jDay = findDay(d => kindOn(d, 'Nina', true) === 'J' && kindOn(d, 'Kellye', false) === 'A');
  check('morning: a journaling day exists for Nina where Kellye gets a habits line (test setup)', !!jDay);
  put('h3-habits-Nina', { j: habit({ id: 'j', name: 'Journal', preset: 'journal' }) });
  put('h3-habits-Kellye', { r: habit({ id: 'r' }) });
  await runH(MORN[jDay]);
  check('morning: journaling line goes to the person with the Journal habit', pushes.find(x => x.to === 'Nina') && bodiesOf('J', 'Nina').includes(pushes.find(x => x.to === 'Nina').body), pushes);
  check('morning: others get a habits line that day', pushes.find(x => x.to === 'Kellye') && bodiesOf('A', 'Kellye').includes(pushes.find(x => x.to === 'Kellye').body), pushes);
  // Journal habit found by name too, and a finished journal day skips the journaling line
  resetWorld();
  put('h3-habits-Nina', { j: habit({ id: 'j', name: 'Evening journal' }) }); put('h3-log-Nina', { [MORN[jDay].slice(0, 10)]: { j: 1 } });
  await runH(MORN[jDay]);
  check('morning: nothing left open means no journaling line', pushes.length === 0, pushes);

  // Rotation: a line is not reused until the whole group has been used (28 days, then more)
  resetWorld(); copyMode = 'ok';
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) });
  const seen = []; let repeatWithin28 = false;
  for (let d = 0; d < 56; d++) {
    const t = new Date(Date.parse('2026-11-16T16:05:00Z') + d * 86400000); // from Mon Nov 16
    const wd = (t.getUTCDay() + 6) % 7;
    await runH(t.toISOString());
    for (const x of pushes) {
      const id = COPY.A.concat(COPY.C).find(l => (l.titles || [l.title]).includes(x.title) && l.body.replace(/\{name\}/g, 'Nina') === x.body)?.id;
      seen.push({ d, wd, id, kind: W.morningKind(t.toISOString().slice(0, 10), 'Nina', false) });
    }
  }
  const lastUse = {}; const gaps = [];
  for (const x of seen) { const key = x.kind + x.id; if (key in lastUse) gaps.push(x.d - lastUse[key]); lastUse[key] = x.d; }
  check('morning rotation: 56 days of pushes went out', seen.length === 56, seen.length);
  const gapsOf = k => { const lu = {}, g = []; for (const x of seen.filter(y => y.kind === k)) { if (x.id in lu) g.push(x.d - lu[x.id]); lu[x.id] = x.d; } return g; };
  check('morning rotation: habits lines do not repeat within 28 days', Math.min(...gapsOf('A')) >= 28, Math.min(...gapsOf('A')));
  check('morning rotation: ritual lines do not repeat within about 3 weeks (pool of 12, about 2 a week)', Math.min(...gapsOf('C')) >= 21, Math.min(...gapsOf('C')));
  check('morning rotation: about 2 ritual days a week', seen.filter(x => x.kind === 'C').length === 16, seen.filter(x => x.kind === 'C').length);
  const stateNow = JSON.parse(store['h3-push-state']);
  check('morning rotation: memory stays small', JSON.stringify(stateNow).length < 4000, JSON.stringify(stateNow).length);

  // Evening rotation cycles through the whole group before repeating
  resetWorld(); copyMode = 'ok';
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) });
  const eve = [];
  for (let d = 0; d < 9; d++) { await runH(new Date(Date.parse('2026-11-16T03:30:00Z') + d * 86400000).toISOString()); eve.push(...pushes.filter(x => COPY.E.some(l => (l.titles || [l.title]).includes(x.title))).map(x => x.body)); }
  check('evening rotation: nine nights, nine different lines', eve.length === 9 && new Set(eve).size === 9, eve.length);

  // The copy file is down, or junk: the built-in lines go out and nothing is lost
  resetWorld(); copyMode = 'down';
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) });
  const aDay = findDay(d => kindOn(d, 'Nina', false) === 'A');
  await runH(MORN[aDay]);
  check('copy file down: the built-in line still goes out', pushes.length === 1 && W.H3_FALLBACK.A.some(l => l.body.replace(/\{name\}/g, 'Nina') === pushes[0].body), pushes);
  resetWorld(); copyMode = 'junk';
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) });
  await runH(MORN[aDay]);
  check('copy file junk: invalid lines are ignored, built-in line goes out', pushes.length === 1 && W.H3_FALLBACK.A.some(l => l.body.replace(/\{name\}/g, 'Nina') === pushes[0].body), pushes);
  copyMode = 'ok';

  // Budget: a Monday 8am run with everything on stays under the limit
  resetWorld();
  W.H3_JOBS_ON.result = true;
  for (const p of PEOPLE) { put('h3-habits-' + p, { r1: habit({ id: 'r1' }), j: habit({ id: 'j', name: 'Journal', preset: 'journal' }) }); put('h3-vote-' + p, { '2026-11-09': 'walk' }); }
  pushes = [];
  await W.habitsRun(env, at(MORN.Mon), { fresh: true });
  check('morning: Monday 8am (morning plus coven habit result) stays under the call budget', W.callsUsed() < 46, W.callsUsed());
  check('morning: Monday sends a habits line and the result to each person', PEOPLE.every(p => pushes.filter(x => x.to === p).length === 2), pushes.map(x => x.to + ':' + x.title));
}

// ===== h3 refresh (Nov 2026): sky, brew, streaks, comeback and the social pushes =====
{
  const COPY = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'));
  const html = fs.readFileSync(path.join(HERE, '..', 'index.html'), 'utf8');
  const grab = (name) => { const m = html.match(new RegExp('const ' + name + '=([\\s\\S]*?);\\n')); return new Function('return ' + m[1])(); };
  const appHash = s => { let h = 0; for (const c of String(s)) { h = (h * 31 + c.charCodeAt(0)) | 0; } return Math.abs(h); };
  const appPick = (arr, seed) => arr[appHash(seed) % arr.length];
  const L_GROUP = grab('L_GROUP'), L_MILE = grab('L_MILE'), CUR_LINES = grab('CUR_LINES');
  const toWho = t => t.replace(/\{name\}/g, '{who}');
  const titlesOf = l => l.titles || [l.title];
  const fillIn = (t, o) => t.replace(/\{(\w+)\}/g, (m, k) => o[k] != null ? o[k] : m);
  check('copy sync: GH matches the app L_GROUP word for word, in order', JSON.stringify(COPY.GH.map(l => l.body)) === JSON.stringify(L_GROUP.map(toWho)));
  check('copy sync: CM matches the app L_MILE word for word, in order', [7, 14, 30].every(n => JSON.stringify(COPY.CM.filter(l => l.tags.includes('d' + n)).map(l => l.body)) === JSON.stringify(L_MILE[n].map(toWho))));
  check('copy sync: CU matches the app CUR_LINES word for word, in order', ['reading', 'watching', 'listening'].every(f => JSON.stringify(COPY.CU.filter(l => l.tags.includes(f)).map(l => l.title)) === JSON.stringify(CUR_LINES[f].map(t => toWho(t) + ' ✦'))));
  const groups = Object.keys(COPY).filter(k => k !== '_note');
  check('copy file: every group the Worker knows is in the file', Object.keys(W.H3_FALLBACK).every(g => groups.includes(g) && COPY[g].length));
  check('copy file: every line survives cleanCopy', (() => { const c = W.cleanCopy(COPY); return groups.every(g => c[g].length === COPY[g].length); })());
  check('copy file: multi-title lines keep the first title in title, for the Worker version still deployed', groups.every(g => COPY[g].every(l => !l.titles || l.title === l.titles[0])));
  check('copy file: no em or en dashes anywhere', !/[–—]/.test(JSON.stringify(COPY)));

  const habit = (o) => Object.assign({ id: 'h' + Math.random().toString(36).slice(2, 7), name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false, shared: false }, o);
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  W.H3_JOBS_ON.vote = true; W.H3_JOBS_ON.result = true;
  const TUE = '2026-11-17', TUE_2PM = '2026-11-17T22:00:00Z';
  const dayBack = (n) => new Date(Date.parse(TUE + 'T12:00:00Z') - n * 86400000).toISOString().slice(0, 10);

  // --- sky push on her sky day, morning line waits until 9 ---
  resetWorld();
  for (const p of ['Nina', 'Kellye']) put('h3-habits-' + p, { r1: habit({ id: 'r1' }) });
  put('h3-sched-Nina', { brew: {}, sky: { '2026-11-18': { h: 'Your timing is sharp today. Say the bold thing first.', ev: '' } } });
  await runH('2026-11-18T16:05:00Z'); // Wed 8:05am Pacific
  const sky = pushes.filter(x => x.to === 'Nina');
  check('sky: her sky headline goes out at 8 with an approved sky title', sky.length === 1 && sky[0].body === 'Your timing is sharp today. Say the bold thing first.' && COPY.B.some(l => l.title === sky[0].title), pushes);
  check('sky: people without a sky day get the usual morning line at 8', pushes.filter(x => x.to === 'Kellye').length === 1, pushes);
  await runH('2026-11-18T16:35:00Z');
  check('sky: her morning line does not go out before 9', pushes.length === 0, pushes);
  await runH('2026-11-18T17:05:00Z');
  check('sky: her morning line goes out at 9', pushes.length === 1 && pushes[0].to === 'Nina' && !COPY.B.some(l => l.title === pushes[0].title), pushes);
  check('sky: B26 (needs an upbeat headline) is held out of the rotation', !COPY.B.some(l => l.id === 'B26'));

  // --- brew push ---
  resetWorld();
  for (const p of PEOPLE) put('h3-habits-' + p, { r1: habit({ id: 'r1' }) });
  put('h3-sched-Kellye', { brew: { [TUE]: 'Who in your life has the best poker face?' }, sky: {} });
  put('h3-qa-Kellye', { [TUE]: { t: 'my mom', at: 1 } });
  await runH('2026-11-17T20:05:00Z'); // noon Pacific
  const brew = pushes.filter(x => x.body === 'Who in your life has the best poker face?');
  check('brew: the day’s question goes to everyone who has not answered', brew.length === 3 && !brew.some(x => x.to === 'Kellye') && brew.every(x => titlesOf(COPY.BT[0]).includes(x.title)), pushes);
  await runH('2026-11-17T20:35:00Z');
  check('brew: once a day', pushes.filter(x => x.body.includes('poker face')).length === 0, pushes);
  resetWorld(); for (const p of PEOPLE) put('h3-habits-' + p, { r1: habit({ id: 'r1' }) });
  await runH('2026-11-17T20:05:00Z');
  check('brew: no question known (nobody has opened the app this week), no push', pushes.length === 0, pushes);

  // --- streak at risk replaces the evening nudge ---
  resetWorld();
  const log4 = {}; for (let i = 1; i <= 4; i++) log4[dayBack(i)] = { r1: 1 };
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) }); put('h3-log-Nina', log4);
  put('h3-habits-Kellye', { r1: habit({ id: 'r1' }) });
  await runH('2026-11-18T03:30:00Z'); // Tue 7:30pm Pacific
  const st = pushes.find(x => x.to === 'Nina');
  check('streak at risk: one push, the streak line instead of the nudge', pushes.filter(x => x.to === 'Nina').length === 1 && st.title === 'Your streak is glowing ✦' && COPY.ST.some(l => fillIn(l.body, { n: 4, n1: 5 }) === st.body), pushes);
  check('streak at risk: no streak means the usual nudge', pushes.some(x => x.to === 'Kellye' && COPY.E.some(l => titlesOf(l).includes(x.title))), pushes);

  // --- comeback replaces the morning line once ---
  resetWorld();
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) }); put('h3-log-Nina', { [dayBack(3)]: { r1: 1 } });
  await runH('2026-11-17T16:05:00Z'); // Tue 8:05am
  check('comeback: after two days with nothing done, the comeback line goes out', pushes.length === 1 && COPY.CB.some(l => titlesOf(l).includes(pushes[0].title) && fillIn(l.body, { name: 'Nina' }) === pushes[0].body), pushes);
  await runH('2026-11-18T16:05:00Z');
  check('comeback: not again until she does something', pushes.length <= 1 && !pushes.some(x => COPY.CB.some(l => titlesOf(l).includes(x.title))), pushes);

  // --- social ---
  resetWorld();
  const shared = (id, name) => habit({ id, name, shared: true });
  put('h3-habits-Nina', { m: shared('m', 'Move'), p: habit({ id: 'p', name: 'Secret thing' }) });
  put('h3-habits-Kellye', { k: shared('k', 'Cook at home') });
  put('h3-habits-Lauren', { l: shared('l', 'Stretch') });
  put('h3-habits-Carolina', { c: shared('c', 'Read') });
  put('h3-qa-Nina', { [TUE]: { t: 'my dog', at: 1 } });
  await runH(TUE_2PM);
  check('social: first run sends nothing (marks what exists as seen)', pushes.length === 0, pushes);
  put('h3-log-Nina', { [TUE]: { p: 1 } });
  await runH(plus(TUE_2PM, 60));
  check('social: a private habit never reaches the coven', pushes.length === 0, pushes);
  put('h3-log-Nina', { [TUE]: { p: 1, m: 1 } });
  await runH(plus(TUE_2PM, 120));
  check('social: friend showed up goes to the other three', pushes.length === 3 && pushes.every(x => x.to !== 'Nina' && x.title === 'Nina is in ✦' && x.body.includes('Move') && !x.body.includes('Secret')), pushes);
  check('social: friend showed up uses approved wording', pushes.every(x => COPY.IN.some(l => fillIn(l.body, { who: 'Nina', habit: 'Move' }) === x.body)), pushes);
  await runH(plus(TUE_2PM, 180));
  check('social: friend showed up is once a day', pushes.length === 0, pushes);
  put('h3-log-Kellye', { [TUE]: { k: 1 } }); put('h3-log-Lauren', { [TUE]: { l: 1 } });
  await runH(plus(TUE_2PM, 240));
  check('social: two friends at once, each to her three', pushes.length === 6, pushes.map(x => x.to + ':' + x.title));
  put('h3-log-Carolina', { [TUE]: { c: 1 } });
  await runH(plus(TUE_2PM, 300));
  check('social: all four showed up goes to all four, and replaces the last one in', pushes.length === 4 && pushes.every(x => COPY.ALL.some(l => l.title === x.title && l.body === x.body)), pushes);
  await runH(plus(TUE_2PM, 360));
  check('social: all four is once a day', pushes.length === 0, pushes);

  // brew answers: to people who answered earlier, with her answer (or the teaser)
  put('h3-qa-Kellye', { [TUE]: { t: 'my sister, by a mile', at: 2 } });
  await runH(plus(TUE_2PM, 420));
  check('brew answers: only people who already answered get it', pushes.length === 1 && pushes[0].to === 'Nina', pushes);
  check('brew answers: approved title, her answer or the teaser', pushes.length === 1 && titlesOf(COPY.QA[0]).map(t => t.replace('{who}', 'Kellye')).includes(pushes[0].title) && ['my sister, by a mile', COPY.QA[1].body].includes(pushes[0].body), pushes);

  // reactions: held about a minute, then to the post owner with the approved line
  const post = 'f:Nina:m:' + TUE;
  put('h3-rx-Kellye', { [post]: { heart: true } });
  put('h3-rx-Nina', { [post]: { spell: true } }); // her own post: never pushed
  await runH(plus(TUE_2PM, 480));
  check('reactions: held on the first run', pushes.length === 0, pushes);
  await runH(plus(TUE_2PM, 540));
  check('reactions: Kellye’s heart reaches Nina with the approved line', pushes.length === 1 && pushes[0].to === 'Nina' && pushes[0].title === 'Kellye\'s heart is swelling ♡' && pushes[0].body === 'On your Move. We\'d ask you to stay humble, but we\'ve met you.', pushes);
  check('reactions: the push points at the post', pushes[0] && pushes[0].target === 'post:' + post.replace(/[.#$\[\]\/]/g, '_'), pushes);
  await runH(plus(TUE_2PM, 600));
  check('reactions: once per reaction', pushes.length === 0, pushes);
  put('h3-rx-Lauren', { [post]: { moon: true } });
  await runH(plus(TUE_2PM, 610)); put('h3-rx-Lauren', {}); await runH(plus(TUE_2PM, 680));
  check('reactions: a quick tap and untap never sends', pushes.length === 0, pushes);
  put('recal-notif-prefs:Nina', { reactions: false });
  put('h3-rx-Carolina', { [post]: { spell: true } });
  await runH(plus(TUE_2PM, 690)); await runH(plus(TUE_2PM, 760));
  check('reactions: the Reactions and comments switch turns them off', pushes.length === 0, pushes);
  put('recal-notif-prefs:Nina', {});

  // shared read, Currently, group habit
  const at1 = '2026-11-17T22:15:00.000Z';
  put('h3-shr-Lauren', [{ id: 's1', u: 'https://example.com/a', l: 'The best essay on naps', at: at1 }]);
  put('h3-cur-Carolina', { reading: { t: 'Dune' }, hist: [{ f: 'reading', t: 'Dune', u: '', at: at1 }] });
  put('h3-habits-Lauren', { l: shared('l', 'Stretch'), g1: Object.assign(shared('g1', 'Sunday reset'), { groupOwner: 'Lauren', groupId: 'g1' }) });
  await runH(plus(TUE_2PM, 900));
  const sr = pushes.filter(x => x.body === 'The best essay on naps');
  check('shared read: to the other three with an approved title', sr.length === 3 && !sr.some(x => x.to === 'Lauren') && sr.every(x => COPY.SR.some(l => l.title.replace('{who}', 'Lauren') === x.title)), pushes);
  const cu = pushes.filter(x => x.body === 'Dune');
  const cuId = 'cur:Carolina:' + at1;
  const cuTitle = toWho(appPick(CUR_LINES.reading, cuId)).replace('{who}', 'Carolina') + ' ✦';
  check('Currently: to the other three, same line the Tea post shows', cu.length === 3 && cu.every(x => x.title === cuTitle), { cu, cuTitle });
  const gh = pushes.filter(x => titlesOf(COPY.GH[0]).includes(x.title));
  check('group habit: to the other three, same line the Tea post shows', gh.length === 3 && gh.every(x => x.body === fillIn(toWho(appPick(L_GROUP, 'g1')), { who: 'Lauren', habit: 'Sunday reset' })), gh);
  check('social: a busy minute stays under the call budget', W.callsUsed() < 46, W.callsUsed());

  // tags (Dec 9, 2026): photo, brew answer and shared read pushes to the tagged friend, once, with the approved TG lines
  const tagT = new Date(plus(TUE_2PM, 1000)).getTime();
  const isTG = (x, where, who) => COPY.TG.some(l => titlesOf(l).includes(x.title) && fillIn(l.body, { who, where }) === x.body);
  put('h3-pic-Nina', { p1: { day: TUE, hid: '', cap: 'cozy szn', at: tagT, sh: true, tg: ['Kellye'] }, p2: { day: TUE, hid: '', cap: 'secret', at: tagT, sh: false, tg: ['Lauren'] } });
  await runH(plus(TUE_2PM, 1000));
  const t0 = pushes.filter(x => /tagged you/.test(x.body));
  check('tags: a tagged photo pushes the tagged friend', t0.length === 1 && t0[0].to === 'Kellye' && isTG(t0[0], 'a photo', 'Nina'), pushes);
  put('h3-pic-Nina', { p1: { day: TUE, hid: '', cap: 'cozy szn', at: tagT, sh: true, tg: ['Kellye', 'Carolina'] }, p2: { day: TUE, hid: '', cap: 'secret', at: tagT, sh: false, tg: ['Lauren'] } });
  await runH(plus(TUE_2PM, 1010));
  const tp = pushes.filter(x => /tagged you/.test(x.body));
  check('tags: a name added to a photo pushes only her, with an approved line', tp.length === 1 && tp[0].to === 'Carolina' && isTG(tp[0], 'a photo', 'Nina'), pushes);
  check('tags: the push opens the photo post', tp[0] && tp[0].target === 'post:pic:Nina:p1', tp[0]);
  check('tags: a private photo never pushes', !pushes.some(x => x.to === 'Lauren'), pushes);
  await runH(plus(TUE_2PM, 1020));
  check('tags: never sent twice', !pushes.some(x => /tagged you/.test(x.body)), pushes);
  put('h3-qa-Lauren', { [TUE]: { t: '@Kellye said it first', at: tagT, tg: ['Kellye'] } });
  await runH(plus(TUE_2PM, 1030));
  const tk = pushes.filter(x => x.to === 'Kellye');
  check('tags: brew answer, the tagged friend gets the tag push instead of the plain answer push', tk.length === 1 && isTG(tk[0], 'her brew answer', 'Lauren'), pushes);
  check('tags: the others who answered still get the plain answer push', pushes.some(x => x.to === 'Nina' && !/tagged you/.test(x.body)), pushes);
  put('h3-shr-Lauren', [{ id: 's1', u: 'https://example.com/a', l: 'The best essay on naps', at: at1 }, { id: 's2', u: 'https://example.com/b', l: 'For you', at: new Date(tagT).toISOString(), tg: ['Nina'] }]);
  await runH(plus(TUE_2PM, 1040));
  const tn = pushes.filter(x => x.to === 'Nina');
  check('tags: shared read, the tagged friend gets one push, the tag one', tn.length === 1 && isTG(tn[0], 'a read', 'Lauren'), pushes);
  check('tags: the rest still get the shared read push', pushes.filter(x => x.body === 'For you').length === 2, pushes);
  put('recal-notif-prefs:Carolina', { reactions: false });
  put('h3-pic-Kellye', { k9: { day: TUE, hid: '', cap: '', at: tagT, sh: true, tg: ['Carolina'] } });
  await runH(plus(TUE_2PM, 1050));
  check('tags: the Reactions and comments switch turns them off', !pushes.some(x => x.to === 'Carolina'), pushes);
  put('recal-notif-prefs:Carolina', {});
  { const st = JSON.parse(store['h3-push-state']); delete st.soc.tgInit; delete st.soc.tgSeen; store['h3-push-state'] = JSON.stringify(st);
    put('h3-pic-Lauren', { l9: { day: TUE, hid: '', cap: '', at: tagT, sh: true, tg: ['Nina'] } });
    await runH(plus(TUE_2PM, 1060));
    check('tags: the first run of the new Worker only records tags that already exist', !pushes.some(x => /tagged you/.test(x.body)), pushes); }
  { const old = tagT - 3 * 86400000;
    put('h3-pic-Kellye', { k8: { day: TUE, hid: '', cap: '', at: old, sh: true } });
    await runH(plus(TUE_2PM, 1070));
    put('h3-pic-Kellye', { k8: { day: TUE, hid: '', cap: '', at: old, sh: true, tg: ['Lauren'], ta: tagT } });
    await runH(plus(TUE_2PM, 1080));
    check('tags: a tag added later to an old photo still pushes', pushes.some(x => x.to === 'Lauren' && /tagged you in a photo/.test(x.body)), pushes);
    put('h3-pic-Kellye', { k8: { day: TUE, hid: '', cap: '', at: old, sh: true, tg: ['Lauren', 'Nina'] } });
    await runH(plus(TUE_2PM, 1090));
    check('tags: an old photo with no tag time stays quiet', !pushes.some(x => x.to === 'Nina' && /tagged you/.test(x.body)), pushes); }
  check('tags: TG lines have no em dashes and titles end with the star', COPY.TG.length === 17 && COPY.TG.every(l => !/[–—]/.test(l.title + l.body) && /✦$/.test(l.title)), COPY.TG);

  // vibe checks (Dec 12, 2026): one push per new vibe after 2 minutes; a twin replaces it for everyone
  { resetWorld();
    for (const p of PEOPLE) put('h3-habits-' + p, { x: habit({ id: 'x' }) });
    await runH(TUE_2PM); await runH(plus(TUE_2PM, 5));
    const t0 = new Date(plus(TUE_2PM, 100)).getTime();
    const vib = (id, t, at, extra) => Object.assign({ id, t, c: 'chaos', n: at, at }, extra || {});
    put('h3-vibe-Kellye', { l: [vib('v1', 'in her villain era', t0)] });
    await runH(plus(TUE_2PM, 160));
    check('vibe: nothing goes out in the first 2 minutes', pushes.length === 0, pushes);
    await runH(plus(TUE_2PM, 240));
    const isVB = x => COPY.VB.some(l => fillIn(l.title, { who: 'Kellye' }) === x.title && fillIn(l.body, { who: 'Kellye', vibe: 'in her villain era' }) === x.body);
    check('vibe: the three friends get an approved line', pushes.length === 3 && !pushes.some(x => x.to === 'Kellye') && pushes.every(isVB), pushes);
    check('vibe: the push opens the Tea post', pushes[0] && pushes[0].target === 'post:vb:Kellye:v1', pushes[0]);
    put('h3-vibe-Kellye', { l: [vib('v1', 'one text away from a bad idea', t0 + 60000)] });
    await runH(plus(TUE_2PM, 500));
    check('vibe: a quiet edit is never sent again', pushes.length === 0, pushes);
    put('h3-vibe-Lauren', { l: [vib('v2', 'horizontal', t0, { x: 1 })] });
    await runH(plus(TUE_2PM, 560));
    check('vibe: a cleared or undone vibe sends nothing', pushes.length === 0, pushes);
    put('h3-vibe-Nina', { l: [vib('v3', 'one text away from a bad idea', t0 + 400000, { tw: 'Kellye' })] });
    await runH(plus(TUE_2PM, 700));
    const k = pushes.filter(x => x.to === 'Kellye'), rest = pushes.filter(x => x.to !== 'Kellye');
    const fits = (g, x, vars) => COPY[g].some(l => fillIn(l.title, vars) === x.title) && COPY[g].some(l => fillIn(l.body, vars) === x.body);
    const two = { who: 'Nina', twin: 'Kellye', n: 'two' };
    check('twin: the friend she twinned gets one push, from her own list', k.length === 1 && fits('VY', k[0], two), pushes);
    check('twin: the rest hear the two matched, not the usual line', rest.length === 2 && rest.every(x => fits('VA', x, two)), pushes);
    await runH(plus(TUE_2PM, 760));
    check('twin: never sent twice', pushes.length === 0, pushes);
    put('recal-notif-prefs:Carolina', { vibe: false });
    put('h3-vibe-Lauren', { l: [vib('v4', 'sore and not saying from what', t0 + 600000)] });
    await runH(plus(TUE_2PM, 900));
    check('vibe: the Vibe checks switch turns them off', pushes.length === 2 && !pushes.some(x => x.to === 'Carolina'), pushes);
    put('recal-notif-prefs:Carolina', {});
    const uniqOf = (g, f) => new Set(COPY[g].map(l => l[f])).size;
    check('match copy: the approved counts', JSON.stringify(['VY', 'VA', 'V3', 'V4', 'V5'].map(g => [uniqOf(g, 'title'), uniqOf(g, 'body')])) === '[[7,9],[14,10],[7,16],[10,23],[8,21]]');
    const seen = [];
    const round = async (at, words, chain) => { // each friend copies the one before, ten seconds apart
      chain.forEach((p, i) => put('h3-vibe-' + p, { l: [vib(p[0] + at, words, at + i * 10000, i ? { tw: chain[i - 1] } : {})] }));
      await runH(plus(TUE_2PM, (at - new Date(TUE_2PM).getTime()) / 1000 + 200));
    };
    const of = (g, x, who) => COPY[g].some(l => fillIn(l.title, { who }) === x.title) && COPY[g].some(l => fillIn(l.body, { who }) === x.body);
    for (let i = 0; i < 7; i++) {
      await round(t0 + 2000000 + i * 1000000, 'round ' + i, ['Kellye', 'Nina', 'Lauren']);
      const c = pushes.filter(x => x.to === 'Carolina');
      check('three match: her post, the two-match push, then one three-match push, round ' + i, c.length === 3 && c.filter(x => of('V3', x, 'Lauren')).length === 1, c);
      seen.push(...c.filter(x => of('V3', x, 'Lauren')));
    }
    check('three match: no title or body repeats before the list is used up', new Set(seen.map(x => x.title)).size === 7 && new Set(seen.map(x => x.body)).size === 7, seen);
    await round(t0 + 9500000, 'all of us', ['Kellye', 'Nina', 'Lauren', 'Carolina']);
    check('four match: the four lines go out once, to everyone else', ['Nina', 'Kellye', 'Lauren'].every(p => pushes.filter(x => x.to === p && of('V4', x, 'Carolina')).length === 1) && !pushes.some(x => x.to === 'Carolina' && of('V4', x, 'Carolina')), pushes);
    check('vibe: owner and noun for reactions and comments', W.h3PostInfo('vb:Nina:v3', {}).owner === 'Nina' && W.h3PostInfo('vb:Nina:v3', {}).noun === 'vibe' && W.h3Owner('vb:Nina:v3') === 'Nina' && W.h3Noun('vb:Nina:v3') === 'vibe');
    check('vibe: lines have no em dashes and titles end with the star', COPY.VB.length === 6 && ['VY', 'VA', 'V3', 'V4', 'V5'].every(g => COPY[g].length) && ['VB', 'VY', 'VA', 'V3', 'V4', 'V5'].flatMap(g => COPY[g]).every(l => !/[–—]/.test(l.title + l.body) && /✦$/.test(l.title)));
  }

  // milestones: private line to her, Tea line to the coven (shared habits only)
  resetWorld();
  const six = {}; for (let i = 1; i <= 6; i++) six[dayBack(i)] = { k: 1, q: 1 };
  put('h3-habits-Kellye', { k: shared('k', 'Cook at home'), q: habit({ id: 'q', name: 'Quiet hour' }) }); put('h3-log-Kellye', six);
  for (const p of ['Nina', 'Lauren', 'Carolina']) put('h3-habits-' + p, { x: habit({ id: 'x' }) });
  await runH(TUE_2PM);
  put('h3-log-Kellye', Object.assign({}, six, { [TUE]: { k: 1, q: 1 } }));
  await runH(plus(TUE_2PM, 60));
  const mine = pushes.filter(x => x.to === 'Kellye');
  check('milestone: private seven-day line for each of her habits, shared or not', mine.length === 2 && mine.every(x => COPY.MP.some(l => l.tags.includes('d7') && titlesOf(l).some(t => fillIn(t, { habit: 'Cook at home' }) === x.title || fillIn(t, { habit: 'Quiet hour' }) === x.title))), mine);
  const cov = pushes.filter(x => x.to !== 'Kellye' && x.body !== '' && COPY.CM.some(l => titlesOf(l).includes(x.title)));
  const tea = fillIn(toWho(appPick(L_MILE[7], 'Kellye' + 'k' + 7)), { who: 'Kellye', habit: 'Cook at home', n: 7 });
  check('milestone: coven gets the same line as the Tea post, shared habit only', cov.length === 3 && cov.every(x => x.body === tea) && !pushes.some(x => x.body.includes('Quiet hour') && x.to !== 'Kellye'), { cov, tea });

  // the social job sits out when the bulk read fails, scheduled pushes still go
  resetWorld(); prefetchDown = true;
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) });
  await runH('2026-11-17T16:05:00Z');
  prefetchDown = false;
  check('bulk read down: the morning push still goes out', pushes.length === 1 && pushes[0].to === 'Nina', pushes);

  // Round 2 is skipped after Oct 31: no r2: reads at all
  resetWorld(); let r2reads = 0; const realFetch = globalThis.fetch;
  globalThis.fetch = async (u, o) => { if (String(u).includes('/recalData/r2')) r2reads++; return realFetch(u, o); };
  let p = null; await W.default.scheduled({}, env, { waitUntil: x => { p = x; } }); await p;
  globalThis.fetch = realFetch;
  check('Round 2 jobs are skipped after Oct 31', r2reads === 0, r2reads);
}

// ===== habit tracker comments (h3-cmt) =====
{
  const NOW = '2026-11-12T20:00:00Z';
  const ms = (iso, mins = 0) => new Date(iso).getTime() - mins * 60000;
  const runC = async (iso) => { pushes = []; return W.h3CommentsRun(env, at(iso), { fresh: true }); };
  resetWorld();
  put('h3-cmt-Lauren', { 'pic:Kellye:k1': [{ id: 'c0', t: 'old one', at: ms(NOW, 30) }] });
  await runC(NOW);
  check('h3 comments: first run marks existing comments as seen, sends nothing', pushes.length === 0, pushes);
  put('h3-cmt-Lauren', { 'pic:Kellye:k1': [{ id: 'c0', t: 'old one', at: ms(NOW, 30) }, { id: 'c1', t: 'the shoulders on this', at: ms(NOW, 1) }] });
  await runC(NOW);
  check('h3 comments: the photo owner hears about a new comment', pushes.length === 1 && pushes[0].to === 'Kellye', pushes);
  check('h3 comments: Round 2 owner wording with the photo noun', pushes[0] && pushes[0].title === 'Lauren has opinions about your photo' && pushes[0].body === 'the shoulders on this', pushes[0]);
  check('h3 comments: push opens that post', pushes[0] && pushes[0].target === 'post:pic:Kellye:k1', pushes[0]);
  await runC(NOW);
  check('h3 comments: never sent twice', pushes.length === 0, pushes);
  put('h3-cmt-Carolina', { 'pic:Kellye:k1': [{ id: 'c2', t: 'stealing it, see you never', at: ms(NOW, 0) }] });
  await runC(NOW);
  const toL = pushes.find(x => x.to === 'Lauren'), toK = pushes.find(x => x.to === 'Kellye');
  check('h3 comments: earlier commenter and owner both hear, the author does not', pushes.length === 2 && toL && toK && !pushes.some(x => x.to === 'Carolina'), pushes);
  check('h3 comments: earlier commenter gets the stay-out-of-it line', toL && toL.title === 'Carolina couldn’t stay out of it' && toL.body === 'On Kellye’s photo: stealing it, see you never', toL);
  // a comment on your own post sends nothing
  put('h3-cmt-Nina', { 'f:Nina:h1:2026-11-12': [{ id: 'c3', t: 'me again', at: ms(NOW, 0) }] });
  await runC(NOW);
  check('h3 comments: commenting on your own post sends nothing', pushes.length === 0, pushes);
  // check-in noun, switch off, old news
  put('h3-cmt-Kellye', { 'f:Nina:h1:2026-11-12': [{ id: 'c4', t: 'proud of you', at: ms(NOW, 0) }], 'sh:Lauren:s1': [{ id: 'c5', t: 'reading this tonight', at: ms(NOW, 0) }], 'pic:Carolina:z': [{ id: 'c6', t: 'ancient', at: ms(NOW, 600) }] });
  put('recal-notif-prefs:Lauren', { reactions: false });
  await runC(NOW);
  check('h3 comments: check-in noun', pushes.length === 1 && pushes[0].to === 'Nina' && pushes[0].title === 'Kellye has opinions about your check-in', pushes);
  check('h3 comments: Reactions and comments switch off means no push', !pushes.some(x => x.to === 'Lauren'), pushes);
  check('h3 comments: comments older than 6 hours do not push', !pushes.some(x => x.to === 'Carolina'), pushes);
  // several at once
  put('h3-cmt-Lauren', { 'pic:Kellye:k1': [{ id: 'c0', t: 'old one', at: ms(NOW, 30) }, { id: 'c1', t: 'the shoulders on this', at: ms(NOW, 1) }, { id: 'c7', t: 'one', at: ms(NOW, 0) }, { id: 'c8', t: 'two', at: ms(NOW, 0) }] });
  await runC(NOW);
  const k = pushes.filter(x => x.to === 'Kellye');
  check('h3 comments: several at once are one rowdy push', k.length === 1 && k[0].title === 'The comments are getting rowdy' && k[0].body === '2 new on your photo. Go see who said what.', pushes);
  // group habit uses the stored owner; brew answers have no owner
  put('h3-cmt-Nina', { 'g:abc': [{ id: 'c9', t: 'in', at: ms(NOW, 0), o: 'Carolina' }], 'qa:2026-11-12': [{ id: 'c10', t: 'same', at: ms(NOW, 0), o: 'Lauren' }] });
  await runC(NOW);
  check('h3 comments: group habit goes to its owner', pushes.some(x => x.to === 'Carolina' && x.title === 'Nina has opinions about your group habit'), pushes);
  check('h3 comments: brew answers have no owner, so nobody new hears', !pushes.some(x => x.to === 'Lauren'), pushes);
  put('h3-cmt-Kellye', { 'qa:2026-11-12': [{ id: 'c11', t: 'ha', at: ms(NOW, -1) }] });
  await runC(NOW);
  check('h3 comments: earlier brew commenter hears On the brew answers', pushes.some(x => x.to === 'Nina' && x.body === 'On the brew answers: ha'), pushes);
  // tagged in a comment: the tag push wins over the usual comment push (Dec 9, 2026)
  {
    const C = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'));
    put('h3-cmt-Kellye', { 'pic:Nina:n1': [{ id: 'c20', t: '@Carolina look', at: ms(NOW, 0), tg: ['Carolina'] }] });
    await runC(NOW);
    const tl = pushes.filter(x => x.to === 'Carolina'), tn = pushes.filter(x => x.to === 'Nina');
    check('h3 comments: tagged friend gets the tag push', tl.length === 1 && C.TG.some(l => l.title === tl[0].title && l.body.replace('{who}', 'Kellye').replace('{where}', 'a comment') === tl[0].body), pushes);
    check('h3 comments: tag push opens the post', tl[0] && tl[0].target === 'post:pic:Nina:n1', tl[0]);
    check('h3 comments: the owner still gets the usual comment push', tn.length === 1 && tn[0].title === 'Kellye has opinions about your photo', pushes);
    put('h3-cmt-Kellye', { 'pic:Nina:n1': [{ id: 'c20', t: '@Carolina look', at: ms(NOW, 0), tg: ['Carolina'] }], 'pic:Lauren:l1': [{ id: 'c21', t: 'mine', at: ms(NOW, 0), tg: ['Kellye'] }] });
    await runC(NOW);
    check('h3 comments: tagging yourself sends nothing to you', !pushes.some(x => x.to === 'Kellye'), pushes);
  }
  // junk values do not break it
  put('h3-cmt-Carolina', { 'pic:Kellye:k1': 'nope', x: [null, 5, { id: 'q' }] });
  let threw = false; try { await runC(NOW); } catch (e) { threw = true; }
  check('h3 comments: junk records are skipped', !threw, threw);
  // budget: Monday 8am with every job, then comments for everyone
  const MORN = { Mon: '2026-11-09T16:05:00Z' };
  resetWorld();
  W.H3_JOBS_ON.result = true;
  const habit = (o) => Object.assign({ id: 'h', name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false }, o);
  for (const p of PEOPLE) { put('h3-habits-' + p, { r1: habit({ id: 'r1' }), j: habit({ id: 'j', name: 'Journal', preset: 'journal' }) }); put('h3-vote-' + p, { '2026-11-09': 'walk' }); }
  put('h3-cmt-push-state', { init: true, seen: [] });
  const mon = new Date(MORN.Mon).getTime();
  for (const p of PEOPLE) put('h3-cmt-' + p, { ['pic:' + PEOPLE[(PEOPLE.indexOf(p) + 1) % 4] + ':x']: [{ id: 'b' + p, t: 'hi', at: mon - 60000 }] });
  pushes = [];
  await W.habitsRun(env, at(MORN.Mon), { fresh: true }); await W.h3CommentsRun(env, at(MORN.Mon));
  W.H3_JOBS_ON.result = false;
  check('h3 comments: Monday 8am with every job plus comments stays under the 50 call limit', W.callsUsed() < 50, W.callsUsed());
  const firstMin = pushes.filter(x => /opinions/.test(x.title)).length;
  const next = new Date(new Date(MORN.Mon).getTime() + 60000).toISOString();
  await W.habitsRun(env, at(next), { fresh: true }); await W.h3CommentsRun(env, at(next));
  const cp = pushes.filter(x => /opinions/.test(x.title));
  check('h3 comments: on a busy minute nothing is lost, each comment push goes out once by the next minute', PEOPLE.every(p => cp.filter(x => x.to === p).length === 1), { firstMin, sent: cp.map(x => x.to) });
  check('h3 comments: the next minute stays under the call limit too', W.callsUsed() < 50, W.callsUsed());
}

// ===== Sunday recap (h3recap) =====
{
  const COPY = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'));
  const habit = (o) => Object.assign({ id: 'h' + Math.random().toString(36).slice(2, 7), name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false, shared: true }, o);
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  const SUN_5PM = '2026-11-23T01:05:00Z'; // Sun Nov 22, 5:05pm Pacific; the week is Mon Nov 16 to Sun Nov 22
  const week = ['2026-11-16', '2026-11-17', '2026-11-18', '2026-11-19', '2026-11-20', '2026-11-21', '2026-11-22'];
  const fillIn = (t, o) => t.replace(/\{(\w+)\}/g, (m, k) => o[k] != null ? o[k] : m);
  const setup = (fullDays, extra = {}) => {
    resetWorld();
    for (const p of PEOPLE) {
      put('h3-habits-' + p, { s: habit({ id: 's' }), q: habit({ id: 'q', shared: false }) });
      const log = {}; for (const k of week) log[k] = { q: 1 }; // private habits never count
      for (const k of week.slice(0, fullDays)) log[k].s = 1;
      put('h3-log-' + p, log);
    }
    for (const [k, v] of Object.entries(extra)) put(k, v);
  };
  setup(3, { 'h3-qa-Nina': { '2026-11-17': { t: 'a' }, '2026-11-18': { t: 'b' }, '2026-11-01': { t: 'old' } }, 'h3-qa-Kellye': { '2026-11-17': { t: 'c' } },
    'h3-rx-Lauren': { 'f:Nina:s:2026-11-17': { heart: true, spell: true }, 'qa:2026-11-18': { moon: true }, 'f:Nina:s:2026-11-02': { heart: true } } });
  await runH(SUN_5PM);
  const reg = COPY.RC.filter(l => l.tags.includes('regular'));
  check('recap: a regular week goes to all four at 5pm', pushes.length === 4 && pushes.every(x => reg.some(l => l.title === x.title)), pushes);
  check('recap: real numbers (3 full-coven days, 3 brew answers, 3 reactions on this week’s posts; private habits and older posts left out)', pushes[0] && reg.some(l => fillIn(l.body, { days: 3, brews: 3, rx: 3 }) === pushes[0].body), pushes[0]);
  check('recap: everyone gets the same line', new Set(pushes.map(x => x.title + x.body)).size === 1, pushes);
  await runH('2026-11-23T01:35:00Z');
  check('recap: once a week', pushes.length === 0, pushes);
  setup(7); await runH(SUN_5PM);
  check('recap: a perfect week uses a perfect-week line', pushes.length === 4 && pushes.every(x => COPY.RC.some(l => l.tags.includes('perfect') && l.title === x.title && l.body === x.body)), pushes);
  setup(1); await runH(SUN_5PM);
  check('recap: a quiet week uses a kind quiet-week line', pushes.length === 4 && pushes.every(x => COPY.RC.some(l => l.tags.includes('quiet') && l.title === x.title && l.body === x.body)), pushes);
  setup(3); await runH('2026-11-23T00:30:00Z'); // 4:30pm
  check('recap: not before 5pm', pushes.filter(x => COPY.RC.some(l => l.title === x.title)).length === 0, pushes);
  setup(3); await runH('2026-11-22T01:05:00Z'); // Saturday 5:05pm
  check('recap: Sundays only', pushes.filter(x => COPY.RC.some(l => l.title === x.title)).length === 0, pushes);
  setup(3, { 'recal-notif-prefs:Lauren': { activity: false } }); await runH(SUN_5PM);
  check('recap: Coven activity switch off means no recap', pushes.length === 3 && !pushes.some(x => x.to === 'Lauren'), pushes);
  check('recap: stays under the call budget', W.callsUsed() < 46, W.callsUsed());
}


// ===== send log (Dec 2026): the last send result per person is saved in h3-push-state, so a rejected push is visible =====
{
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  resetWorld(); put('h3-habits-Lauren', { r1: { id: 'r1', name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false } });
  await runH('2026-11-06T03:30:00Z');
  let sl = (JSON.parse(store['h3-push-state'] || '{}')).sendLog || {};
  check('send log: a delivered push is recorded as ok with a time', sl.Lauren && sl.Lauren.ok === true && !!sl.Lauren.at, sl);
  resetWorld(); put('h3-habits-Lauren', { r1: { id: 'r1', name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false } });
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, opts) => String(url).includes('fcm.googleapis.com') ? new Response('{"error":"UNREGISTERED"}', { status: 404 }) : realFetch(url, opts);
  await runH('2026-11-06T03:30:00Z');
  globalThis.fetch = realFetch;
  sl = (JSON.parse(store['h3-push-state'] || '{}')).sendLog || {};
  check('send log: a rejected push is recorded as not ok with the reason', sl.Lauren && sl.Lauren.ok === false && /fcm 404/.test(sl.Lauren.err || ''), sl);
  check('send log: stays under the call budget', W.callsUsed() < 46, W.callsUsed());
}
// ===== two groups (step 5, Dec 2026): bulk reads and the send queue =====
{
  const habit = (o) => Object.assign({ id: 'h' + Math.random().toString(36).slice(2, 7), name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false }, o);
  const MON = '2026-11-09T16:05:00Z'; // Mon 8:05am Pacific
  // Count single-key reads of phone addresses and notification switches.
  const realFetch = globalThis.fetch; let single = 0;
  globalThis.fetch = async (url, opts) => { const u = String(url); if (/\/recalData\/recal-(fcm-token|notif-prefs)/.test(u)) single++; return realFetch(url, opts); };
  resetWorld();
  for (const p of PEOPLE) put('h3-habits-' + p, { a: habit({ id: 'a' }) });
  pushes = []; single = 0;
  await W.habitsRun(env, at(MON), { fresh: true });
  check('bulk reads: phone addresses and switches come from two range reads, not one read per person', single === 0 && pushes.length === 4, { single, pushes: pushes.length });
  const calls4 = W.callsUsed();

  for (const n of [8, 16]) {
    const many = Array.from({ length: n }, (_, i) => 'P' + (i + 1));
    W.setPeopleForTests(many);
    resetWorld();
    for (const p of many) { store['recal-fcm-token:' + p] = 'token-' + p; put('h3-habits-' + p, { a: habit({ id: 'a' }) }); }
    const got = {}; let maxCalls = 0, runs = 0;
    for (let m = 0; m < 6; m++) {
      pushes = [];
      await W.habitsRun(env, at(new Date(Date.parse(MON) + m * 60000).toISOString()), { fresh: true });
      maxCalls = Math.max(maxCalls, W.callsUsed()); runs++;
      for (const x of pushes) got[x.to] = (got[x.to] || 0) + 1;
    }
    const st = JSON.parse(store['h3-push-state']);
    check(`${n} people: every run stays under the 50 outside-call limit`, maxCalls <= 50, maxCalls);
    check(`${n} people: everyone gets the morning push exactly once`, many.every(p => got[p] === 1) && Object.keys(got).length === n, got);
    check(`${n} people: the queue is empty once everything is sent`, !(st.queue && st.queue.length), st.queue);
    check(`${n} people: no single-key reads of phone addresses or switches`, single === 0, single);
  }
  // A busy minute queues, the next minute sends, nothing is sent twice
  {
    const many = Array.from({ length: 40 }, (_, i) => 'Q' + (i + 1));
    W.setPeopleForTests(many);
    resetWorld();
    for (const p of many) { store['recal-fcm-token:' + p] = 'token-' + p; put('h3-habits-' + p, { a: habit({ id: 'a' }) }); }
    pushes = [];
    await W.habitsRun(env, at(MON), { fresh: true });
    const first = pushes.length; const st1 = JSON.parse(store['h3-push-state']);
    check('queue: a run that cannot fit every push sends what fits and queues the rest', first > 0 && first < 40 && st1.queue && st1.queue.length === 40 - first, { first, queued: st1.queue && st1.queue.length });
    check('queue: that busy run still stays under the limit', W.callsUsed() <= 50, W.callsUsed());
    const all = pushes.map(x => x.to);
    for (let m = 1; m < 5; m++) { pushes = []; await W.habitsRun(env, at(new Date(Date.parse(MON) + m * 60000).toISOString()), { fresh: true }); all.push(...pushes.map(x => x.to)); }
    check('queue: everyone gets it within a few minutes, nobody twice', new Set(all).size === 40 && all.length === 40, { sent: all.length, unique: new Set(all).size });
    // An old queue is dropped, not sent late
    resetWorld();
    put('h3-push-state', { queue: [{ person: 'Q1', job: 'h3morning', msg: { title: 'Old ✦', body: 'old' }, at: Date.parse('2026-11-09T02:00:00Z') - 3 * 3600000 }] });
    store['recal-fcm-token:Q1'] = 'token-Q1';
    pushes = [];
    await W.habitsRun(env, at('2026-11-09T02:00:00Z'), { fresh: true }); // Sunday 6pm, no morning job
    check('queue: a push queued more than 2 hours ago is dropped', !pushes.some(x => x.title === 'Old ✦') && !(JSON.parse(store['h3-push-state']).queue || []).length, pushes);
    // A queued push is sent once even if the save after sending fails
    resetWorld();
    put('h3-push-state', { queue: [{ person: 'Q2', job: 'h3morning', msg: { title: 'Queued ✦', body: 'q' }, at: Date.parse(MON) }] });
    store['recal-fcm-token:Q2'] = 'token-Q2';
    pushes = [];
    await W.habitsRun(env, at(new Date(Date.parse(MON) + 60000).toISOString()), { fresh: true });
    await W.habitsRun(env, at(new Date(Date.parse(MON) + 120000).toISOString()), { fresh: true });
    check('queue: a queued push goes out once', pushes.filter(x => x.title === 'Queued ✦').length === 1, pushes);
  }
  W.setPeopleForTests(PEOPLE);
  globalThis.fetch = realFetch;
  check('bulk reads: four people use no more calls than before plus the two range reads', calls4 <= 20, calls4);
}
// ===== scheduled(): the cron entry point runs the habit jobs and the comments, with a fresh call budget =====
{
  resetWorld();
  for (const p of PEOPLE) put('h3-habits-' + p, { a: { id: 'a', name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false } });
  pushes = [];
  const RealDate = Date; const fixed = new RealDate('2026-11-09T16:05:00Z').getTime();
  globalThis.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [fixed])); } static now() { return fixed; } };
  let job; await W.default.scheduled({}, env, { waitUntil: p => { job = p; } }); await job;
  globalThis.Date = RealDate;
  check('scheduled: one cron run sends the morning line to everyone', PEOPLE.every(p => pushes.some(x => x.to === p)), pushes.map(x => x.to));
  check('scheduled: stays under the call budget', W.callsUsed() < 46, W.callsUsed());
}

// ===== each person's own clock (Nina, Dec 12, 2026) =====
{
  const habit = (o) => Object.assign({ id: 'r1', name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false, shared: false }, o);
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  W.H3_JOBS_ON.vote = true; W.H3_JOBS_ON.result = true;
  const setup = () => {
    resetWorld();
    for (const p of PEOPLE) put('h3-habits-' + p, { r1: habit() });
    put('h3-sched-Kellye', { tz: 'America/New_York', brew: {}, sky: {} });
    put('h3-sched-Lauren', { tz: 'Not/AZone', brew: {}, sky: {} });
  };
  // Tue Nov 17, 2026: 8:05am Eastern is 5:05am Pacific.
  setup();
  await runH('2026-11-17T13:05:00Z');
  check('local: the morning line reaches her at 8am her time (Eastern)', pushes.length === 1 && pushes[0].to === 'Kellye', pushes);
  await runH('2026-11-17T13:35:00Z');
  check('local: still once a day for her', pushes.length === 0, pushes);
  await runH('2026-11-17T16:05:00Z'); // 8:05am Pacific, 11:05am Eastern
  check('local: Pacific people get theirs at 8am Pacific, she is not sent a second one', pushes.length === 3 && !pushes.some(x => x.to === 'Kellye'), pushes.map(x => x.to));
  check('local: a time zone the phone saved wrong falls back to Pacific', pushes.some(x => x.to === 'Lauren'), pushes.map(x => x.to));

  // Habit nudge at 7pm her time: 7:05pm Eastern is 4:05pm Pacific.
  setup();
  await runH('2026-11-18T00:05:00Z');
  check('local: the habit nudge reaches her at 7pm Eastern, nobody on Pacific yet', pushes.length === 1 && pushes[0].to === 'Kellye', pushes);
  // 10:05pm Eastern (7:05pm Pacific): her window is over, Pacific people get theirs.
  await runH('2026-11-18T03:05:00Z');
  check('local: Pacific people get the nudge at 7pm Pacific', pushes.length === 3 && !pushes.some(x => x.to === 'Kellye'), pushes.map(x => x.to));

  // No nudge after her midnight about a day that is over: 12:30am Eastern Wed is 9:30pm Pacific Tue.
  setup();
  await runH('2026-11-18T05:30:00Z');
  check('local: no nudge after her midnight', !pushes.some(x => x.to === 'Kellye'), pushes.map(x => x.to));

  // Her own date decides what is due: she did Wednesday's habit, Pacific is still on Tuesday.
  setup();
  put('h3-log-Kellye', { '2026-11-18': { r1: 1 } });
  put('h3-sched-Nina', { brew: { '2026-11-18': 'What made you laugh this week?' }, sky: {} });
  await runH('2026-11-18T17:05:00Z'); // Wed noon Eastern (9:05am Pacific): her brew window is open, Pacific's is not
  const brewSent = pushes.filter(x => x.body === 'What made you laugh this week?');
  check('local: the brew question goes out at noon her time, using her date, and not yet on Pacific', brewSent.length === 1 && brewSent[0].to === 'Kellye', pushes);

  // Sunday recap at 5pm her time (Sun Nov 22, 2026: 5:05pm Eastern is 2:05pm Pacific).
  setup();
  await runH('2026-11-22T22:05:00Z');
  const RC = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8')).RC;
  check('local: the Sunday recap reaches her at 5pm her time', pushes.length === 1 && pushes[0].to === 'Kellye' && RC.some(l => (l.titles || [l.title]).includes(pushes[0].title)), pushes);

  // The day this version ships: someone already sent today's morning line under the old Pacific record is not sent it again.
  setup();
  store['h3-push-state'] = JSON.stringify({ sched: { h3morning: { date: '2026-11-17', done: ['Nina', 'Lauren'] } } });
  await runH('2026-11-17T16:35:00Z');
  check('local: no repeat of a push already sent under the old record', pushes.length === 2 && !pushes.some(x => x.to === 'Nina' || x.to === 'Lauren'), pushes.map(x => x.to));
  check('local: still under the call budget', W.callsUsed() < 46, W.callsUsed());
}
// ===== the usage counter: push kind and the sent tally (Dec 20, 2026) =====
{
  const habit = (o) => Object.assign({ id: 'h' + Math.random().toString(36).slice(2, 7), name: 'Read', type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false }, o);
  check('pushKind: the job without h3, letters and digits only', W.pushKind('h3brewanswer') === 'brewanswer' && W.pushKind('oneOffLauren') === 'oneofflauren' && W.pushKind('') === 'other' && W.pushKind('h3<x>') === 'x');
  const t = {};
  W.tallySent(t, '2026-11-20', 'Nina', 'h3brew'); W.tallySent(t, '2026-11-20', 'Nina', 'h3brew'); W.tallySent(t, '2026-11-20', 'Kellye', 'h3sky');
  check('tallySent: counts per day, person and kind', t.sent['2026-11-20'].Nina.brew === 2 && t.sent['2026-11-20'].Kellye.sky === 1, t);
  W.tallySent(t, '2026-12-20', 'Nina', 'h3vibe');
  check('tallySent: keeps only the last 30 days', !t.sent['2026-11-20'] && t.sent['2026-12-20'].Nina.vibe === 1, Object.keys(t.sent));
  // a scheduled push carries its kind, stays data-only, and is tallied in the state it already saves
  resetWorld();
  put('h3-habits-Nina', { r1: habit({ id: 'r1' }) });
  pushes = []; await W.habitsRun(env, at('2026-11-06T03:30:00Z'), { fresh: true }); // Thu Nov 5, 7:30pm Pacific: the evening nudge
  const calls1 = W.callsUsed();
  check('usage: the evening nudge carries its kind', pushes.length === 1 && pushes[0].k === 'nudge', pushes);
  check('usage: still data-only, only title, body, target and kind', pushes.every(x => !x.notification && x.keys.every(k => ['title', 'body', 'target', 'k'].includes(k))), pushes);
  const st1 = JSON.parse(store['h3-push-state']);
  check('usage: the sent tally is in the push state', st1.sent && st1.sent['2026-11-05'] && st1.sent['2026-11-05'].Nina.nudge === 1, st1.sent);
  check('usage: the tally costs no extra calls (still under the budget)', calls1 < 46, calls1);
  // comment pushes: kind and tally in the comment state
  const NOW = '2026-11-12T20:00:00Z'; const ms = (iso, mins = 0) => new Date(iso).getTime() - mins * 60000;
  resetWorld();
  put('h3-cmt-Lauren', { 'pic:Kellye:k1': [{ id: 'c0', t: 'old', at: ms(NOW, 30) }] });
  await W.h3CommentsRun(env, at(NOW), { fresh: true });
  put('h3-cmt-Lauren', { 'pic:Kellye:k1': [{ id: 'c0', t: 'old', at: ms(NOW, 30) }, { id: 'c1', t: 'yes', at: ms(NOW, 1) }] });
  put('h3-cmt-Carolina', { 'pic:Nina:n1': [{ id: 'c2', t: '@Lauren look', at: ms(NOW, 0), tg: ['Lauren'] }] });
  pushes = []; await W.h3CommentsRun(env, at(NOW), { fresh: true });
  const pk = pushes.find(x => x.to === 'Kellye'), pl = pushes.find(x => x.to === 'Lauren');
  check('usage: a comment push carries the comments kind', pk && pk.k === 'comments', pushes);
  check('usage: a tag push carries the tag kind', pl && pl.k === 'tag', pushes);
  const cs = JSON.parse(store['h3-cmt-push-state']);
  check('usage: comment pushes are tallied in the comment state', cs.sent && cs.sent['2026-11-12'].Kellye.comments === 1 && cs.sent['2026-11-12'].Lauren.tag === 1 && Array.isArray(cs.seen), cs);
  pushes = []; await W.h3CommentsRun(env, at(NOW), { fresh: true });
  const cs2 = JSON.parse(store['h3-cmt-push-state']);
  check('usage: a quiet run keeps the comment tally as it was', pushes.length === 0 && cs2.sent && cs2.sent['2026-11-12'].Kellye.comments === 1, cs2.sent);
}
// ===== the new source (roadmap step 6, Dec 23, 2026): config/pushSource = 'new' =====
{
  const COPY = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'));
  const habit = (id, name, shared) => ({ id, name, type: 'yesno', target: 1, days: [1, 1, 1, 1, 1, 1, 1], archived: false, shared: !!shared });
  const UIDS = { Nina: 'uNina', Kellye: 'uKellye', Lauren: 'uLauren', Carolina: 'uCarolina', Erin: 'uErinxxxx1', Olivia: 'uOliviaxx2' };
  const E = UIDS.Erin, O = UIDS.Olivia;
  const S = (who, kind, v) => { root.users[UIDS[who]].shared[kind] = typeof v === 'string' ? v : JSON.stringify(v); };
  const P = (who, kind, v) => { root.users[UIDS[who]].priv[kind] = JSON.stringify(v); };
  const world = ({ two = true, source = 'new' } = {}) => {
    resetWorld(); store = {};
    root = { config: { pushSource: source, dataMode: 'new', oldData: 'closed' }, claims: {}, users: {}, groups: { coven: { info: { name: 'The coven' }, members: {}, data: {} } } };
    for (const p of PEOPLE) root.claims[p] = UIDS[p];
    for (const [n, u] of Object.entries(UIDS)) {
      root.users[u] = { shared: { name: n, photo: 'x'.repeat(50) }, priv: { push: { web: JSON.stringify({ t: 'token-' + n }) } } };
      S(n, 'habits', { m: habit('m', 'Move', true) }); P(n, 'habits', { s: habit('s', 'Secret thing') });
    }
    PEOPLE.forEach((p, i) => { root.groups.coven.members[UIDS[p]] = { seat: i + 1, at: 1000 + i }; });
    if (two) root.groups.sage = { info: { name: 'sagechicks' }, members: Object.fromEntries(['Nina', 'Lauren', 'Erin', 'Olivia'].map((p, i) => [UIDS[p], { seat: i + 1, at: 9000 + i }])), data: {} };
  };
  const run = async (iso) => { pushes = []; await W.habitsRun(env, at(iso), { fresh: true }); const h = pushes; pushes = []; await W.h3CommentsRun(env, at(iso)); pushes = h.concat(pushes); return pushes; };
  const DAY = '2026-12-29', T = '2026-12-29T22:00:00Z'; // Tuesday, 2pm Pacific
  const min = n => plus(T, n * 60);
  const to = () => pushes.map(x => x.to).sort().join();
  const lines = g => COPY[g].flatMap(l => l.titles || [l.title]);
  const clean = () => pushes.every(x => !/uErin|uOlivia|\{|\}|undefined|null/.test(x.title + x.body));

  // A quiet minute stays light (Cloudflare's free plan allows 10 ms of work a run): no wording file, few reads
  world(); await run(T); copyFetches = 0; await run(min(1));
  check('light: a quiet minute never loads the wording', copyFetches === 0, copyFetches);
  S('Kellye', 'log', { [DAY]: { m: 1 } }); await run(min(2));
  check('light: news loads it once, and is sent once', copyFetches === 1 && pushes.filter(x => x.to === 'Lauren').length === 1, [copyFetches, pushes]);
  await run(min(3)); check('light: quiet again right after', copyFetches === 1 && !pushes.length, [copyFetches, pushes]);
  { root.config.oldData = 'open'; const n = prefetches;
    for (const p of PEOPLE) P(p, 'notif', { activity: true });
    await run(min(4)); check('light: the old addresses are left alone once everyone has a new one', prefetches === n, prefetches - n);
    delete root.users.uKellye.priv.push; store['recal-fcm-token:Kellye'] = 'token-Kellye';
    S('Carolina', 'log', { [DAY]: { m: 1 } }); await run(min(5));
    check('light: someone without one still gets pushes at the old address', prefetches > n && to() === 'Kellye', [prefetches - n, pushes]); }
  { const z = (iso, tz) => { const x = W.zoneNow(new Date(iso), tz); return [x.date, x.hour, x.dow].join(' '); };
    check('clock: midnight is hour 0 of the new day', z('2026-12-24T08:00:00Z', 'America/Los_Angeles') === '2026-12-24 0 Thu', z('2026-12-24T08:00:00Z', 'America/Los_Angeles'));
    check('clock: another zone, and summer time', z('2026-12-24T04:59:00Z', 'America/New_York') === '2026-12-23 23 Wed' && z('2027-07-01T06:30:00Z', 'America/Los_Angeles') === '2027-06-30 23 Wed'); }

  // Any tick counts, a private one never says what
  world(); await run(T);
  check('new source: the first run sends nothing', pushes.length === 0, pushes);
  P('Kellye', 'log', { [DAY]: { s: 1 } });
  await run(min(1));
  check('private tick: friends hear she is in, and only her friends', to() === 'Carolina,Lauren,Nina', pushes);
  check('private tick: an approved line that never says what', pushes.every(x => x.title === 'Kellye is in ✦' && COPY.INP.some(l => l.body.replace(/\{who\}/g, 'Kellye') === x.body) && !/Secret/.test(x.body)), pushes);
  check('private tick: the push opens her page', pushes.every(x => x.target === 'person:Kellye'), pushes);
  check('gold ring: the day is saved where friends can read it, with nothing about what was done', root.users.uKellye.shared.up === JSON.stringify({ [DAY]: 1 }), root.users.uKellye.shared.up);
  check('gold ring: nobody else gets one', !root.users.uNina.shared.up, root.users.uNina.shared);
  await run(min(2)); check('private tick: once a day', pushes.length === 0, pushes);
  S('Kellye', 'log', { [DAY]: { m: 1 } });
  await run(min(3)); check('a shared tick after a private one does not push again', pushes.length === 0, pushes);
  world(); P('Kellye', 'notif', { quiet: false }); await run(T); P('Kellye', 'log', { [DAY]: { s: 1 } }); await run(min(1));
  check('Tell friends I\'m in, off: no push for a private tick, the ring still shows', pushes.length === 0 && root.users.uKellye.shared.up, pushes);
  S('Kellye', 'log', { [DAY]: { m: 1 } }); await run(min(2));
  check('Tell friends I\'m in, off: a shared tick still pushes, and opens that post', pushes.length === 3 && pushes.every(x => /Move/.test(x.body) && x.target === 'post:f:Kellye:m:' + DAY), pushes);

  // Two groups: only friends hear, names not ids, the pushes of an hour come together for people with many friends
  world(); await run(T);
  S('Erin', 'log', { [DAY]: { m: 1 } }); await run(min(1));
  check('two groups: Erin\'s tick reaches sagechicks, never Kellye or Carolina', to() === 'Lauren,Nina,Olivia', pushes);
  check('two groups: Erin shows by name, in a line that never says she or her', clean() && pushes.every(x => x.title === 'Erin is in ✦' && !/\b(she|her|girl)\b/i.test(x.body)), pushes);
  S('Kellye', 'log', { [DAY]: { m: 1 } }); await run(min(5));
  check('bundle: Carolina (three friends) hears at once, Nina and Lauren (five) wait', to() === 'Carolina', pushes);
  S('Olivia', 'log', { [DAY]: { m: 1 } }); await run(min(9));
  check('bundle: Olivia\'s tick is held for Nina and Lauren too', to() === 'Erin', pushes);
  await run(min(60)); check('bundle: nothing before the hour is up', pushes.length === 0, pushes);
  await run(min(62));
  check('bundle: no line leaves a blank unfilled or says "all" about two people', pushes.every(x => !/[{}]/.test(x.title + x.body)) && COPY.INM.filter(l => /\ball\b/i.test(l.body.replace(/\{all\}/g, ''))).length === 0, pushes);
  check('bundle: one push with both names, to each', to() === 'Lauren,Nina' && clean() && pushes.every(x => lines('INM').includes(x.title) && x.body.includes('Kellye and Olivia')), pushes);
  await run(min(63)); check('bundle: sent once', pushes.length === 0, pushes);
  P('Carolina', 'log', { [DAY]: { s: 1 } }); await run(min(70));
  check('bundle: a new hour starts after each one', to() === 'Kellye', pushes);
  S('Nina', 'log', { [DAY]: { m: 1 } }); await run(min(75));
  check('bundle: Nina\'s tick is held for Lauren only', to() === 'Carolina,Erin,Kellye,Olivia', pushes);
  S('Lauren', 'log', { [DAY]: { m: 1 } }); await run(min(80));
  const all = pushes.filter(x => lines('ALL').includes(x.title));
  check('everyone is in: said for each full group, private ticks count', all.length === 8 && all.filter(x => x.to === 'Nina').length === 2 && pushes.length === 8, pushes);
  await run(min(150)); check('everyone is in: the held ones it covers are dropped', pushes.length === 0, pushes);

  // Held news never crosses midnight
  world(); const LATE = '2026-12-30T07:20:00Z'; await run('2026-12-30T07:10:00Z');
  S('Erin', 'log', { [DAY]: { m: 1 } }); await run(LATE); S('Kellye', 'log', { [DAY]: { m: 1 } }); await run(plus(LATE, 60));
  await run('2026-12-30T08:30:00Z');
  check('bundle: what is still held at midnight is dropped', !pushes.some(x => /is in/.test(x.title) || lines('INM').includes(x.title)), pushes);

  // Her own date: 9:30pm Pacific is already tomorrow in New York
  world(); P('Erin', 'sched', { tz: 'America/New_York' }); await run('2026-12-30T05:20:00Z');
  S('Erin', 'log', { '2026-12-30': { m: 1 } }); await run('2026-12-30T05:30:00Z');
  check('local date: a tick after her own midnight counts for her new day', pushes.filter(x => x.title === 'Erin is in ✦').length === 3, pushes);
  world(); P('Erin', 'sched', { tz: 'America/New_York' }); await run(T);
  for (const p of ['Erin', 'Nina', 'Olivia']) S(p, 'log', { [DAY]: { m: 1 } });
  await run('2026-12-30T04:00:00Z'); S('Lauren', 'log', { [DAY]: { m: 1 } }); await run('2026-12-30T05:30:00Z');
  check('local date: everyone is in still counts for the day that is ending', pushes.filter(x => lines('ALL').includes(x.title)).length === 4, pushes);

  // A weekly vote and a shared habit for each group (Nina, Jan 1, 2027). First: sagechicks has not voted yet.
  {
    const HABIT = W.H3_VOTE_NAMES.walk, WEEK = '2026-12-28', tick = { [DAY]: { ['_coven_' + WEEK]: 1 } };
    const votes = who => { for (const p of who) root.groups.coven.data[UIDS[p]] = { vote: JSON.stringify({ [WEEK]: 'walk' }) }; };
    const of = k => pushes.filter(x => x.k === k).map(x => x.to).sort().join();
    const inp = x => COPY.INP.some(l => l.body.replace(/\{who\}/g, 'Nina') === x.body);
    world(); votes(['Nina', 'Lauren']); await run('2026-12-28T01:00:00Z'); await run('2026-12-28T02:10:00Z');
    check('group vote: one Sunday reminder to everyone who has not voted, in any group', of('vote') === 'Carolina,Erin,Kellye,Olivia', pushes);
    await run('2026-12-28T17:00:00Z');
    check('group vote: a group where nobody voted hears no result', of('result') === 'Carolina,Kellye,Lauren,Nina', pushes);
    await run(T); S('Nina', 'log', tick); await run(min(1));
    const named = pushes.filter(x => x.body.includes(HABIT)), rest = pushes.filter(x => !x.body.includes(HABIT));
    check('coven habit: the coven hears what Nina did, Lauren (in both groups) too', named.map(x => x.to).sort().join() === 'Carolina,Kellye,Lauren', pushes);
    check('coven habit: sagechicks hear Nina is in, never what it was', rest.map(x => x.to).sort().join() === 'Erin,Olivia' && rest.every(x => x.title === 'Nina is in ✦' && inp(x)), pushes);
    await run(min(2)); check('coven habit: said once', pushes.length === 0, pushes);
    world(); votes(['Nina']); P('Nina', 'notif', { quiet: false, activity: true }); await run(T); S('Nina', 'log', tick); await run(min(1));
    check('coven habit, Tell friends I\'m in off: only the coven hears', to() === 'Carolina,Kellye,Lauren', pushes);
    world(); votes(['Nina']); await run(T); S('Erin', 'log', { [DAY]: { m: 1 } }); await run(min(1)); S('Nina', 'log', { [DAY]: { m: 1, ['_coven_' + WEEK]: 1 } }); await run(min(2));
    check('coven habit: a shared habit is still named to everyone', to() === 'Carolina,Erin,Kellye,Lauren,Olivia'.split(',').filter(x => x !== 'Lauren').join() && pushes.every(x => /Move/.test(x.body)), pushes);

    // Both groups have a habit
    const WATER = W.H3_VOTE_NAMES.water, SAT = '2026-12-28T01:00:00Z', MON = '2026-12-28T17:00:00Z';
    const sage = (who, pick) => { for (const p of who) root.groups.sage.data[UIDS[p]] = { vote: JSON.stringify({ [WEEK]: pick }) }; };
    const both = { [DAY]: { ['_coven_' + WEEK]: 1, ['_coven_' + WEEK + ':sage']: 1 } }, who = f => pushes.filter(f).map(x => x.to).sort().join();
    world(); sage(['Lauren'], 'walk'); await run(SAT); await run('2026-12-28T02:10:00Z');
    check('group vote: a vote in one group is enough, no reminder', of('vote') === 'Carolina,Erin,Kellye,Nina,Olivia', pushes);
    world(); votes(['Nina', 'Lauren']); sage(['Nina', 'Lauren'], 'walk'); await run(SAT); await run(MON);
    check('groups agree: one result each, one habit', of('result') === 'Carolina,Erin,Kellye,Lauren,Nina,Olivia' && pushes.filter(x => x.k === 'result').every(x => x.body.includes(HABIT) && !x.body.includes(HABIT + ' and')), pushes);
    world(); votes(['Kellye']); sage(['Erin'], 'water'); await run(SAT); await run(MON);
    const R = pushes.filter(x => x.k === 'result'), names = (p, a, b) => R.some(x => x.to === p && x.body.includes(HABIT) === a && x.body.includes(WATER) === b);
    check('groups split: still one result each', R.length === 6 && new Set(R.map(x => x.to)).size === 6, R);
    check('groups split: only the two in both hear both', names('Nina', true, true) && names('Lauren', true, true) && names('Kellye', true, false) && names('Carolina', true, false) && names('Erin', false, true) && names('Olivia', false, true), R);
    check('groups split: the two are said together in a line that reads right', R.filter(x => x.to === 'Nina').every(x => x.body.startsWith(HABIT + ' and ' + WATER + ' won')), R);
    world(); votes(['Nina']); sage(['Nina'], 'walk'); await run(T); S('Nina', 'log', both); await run(min(1));
    check('groups agree: everyone hears what Nina did, once', who(x => x.body.includes(HABIT)) === 'Carolina,Erin,Kellye,Lauren,Olivia' && pushes.length === 5, pushes);
    world(); votes(['Kellye']); sage(['Erin'], 'water'); await run(T); S('Nina', 'log', { [DAY]: { ['_coven_' + WEEK + ':sage']: 1 } }); await run(min(1));
    check("groups split: sagechicks' habit is named to sagechicks only", who(x => x.body.includes(WATER)) === 'Erin,Lauren,Olivia' && who(x => inp(x)) === 'Carolina,Kellye' && pushes.length === 5, pushes);
    world(); votes(['Kellye']); sage(['Erin'], 'water'); await run(T); S('Nina', 'log', both); await run(min(1));
    check('groups split, both done: each group hears its own', who(x => x.body.includes(HABIT)) === 'Carolina,Kellye,Lauren' && who(x => x.body.includes(WATER)) === 'Erin,Olivia' && pushes.length === 5, pushes);
    world(); votes(['Kellye']); root.groups.coven.members[UIDS.Nina].at = 99999; await run(SAT); await run(MON);
    check("joining the coven last changes nothing about its vote", of('result') === 'Carolina,Kellye,Lauren,Nina', pushes);
  }

  // Sized lines
  check('group size: four stays as written, others get their number', W.sized({ title: 'All four showed up ✦', body: 'All four of us did something today.' }, 4).title === 'All four showed up ✦'
    && W.sized({ title: 'All four showed up ✦', body: 'All four of us did it.' }, 5).body === 'All five of us did it.' && W.sized({ title: 'All four showed up ✦', body: 'Seven days, four witches.' }, 2).title === 'Both showed up ✦');

  // Someone new brings no old news with them
  world({ two: false }); await run(T);
  S('Erin', 'log', { [DAY]: { m: 1 } }); S('Erin', 'rx', { ['f:Nina:m:' + DAY]: { heart: true } }); S('Erin', 'cmt', { ['f:Nina:m:' + DAY]: [{ id: 'c1', t: 'hi', at: at(T).getTime() }] });
  S('Erin', 'shr', [{ id: 's1', u: 'https://example.com', l: 'old read', at: min(-1) }]); S('Erin', 'vibe', { l: [{ id: 'v1', t: 'thriving', at: at(min(-9)).getTime() }] });
  root.groups.sage = { members: { uNina: { seat: 1, at: 9 }, [E]: { seat: 2, at: 10 } } };
  await run(min(1)); await run(min(3)); await run(min(5));
  check('someone new: nothing they did before joining is pushed', pushes.length === 0, pushes);
  S('Erin', 'cmt', { ['f:Nina:m:' + DAY]: [{ id: 'c1', t: 'hi', at: at(T).getTime() }, { id: 'c2', t: 'love this', at: at(min(6)).getTime() }] }); await run(min(6));
  check('someone new: what they do next is, by name', pushes.length === 1 && pushes[0].to === 'Nina' && pushes[0].title === 'Erin has opinions about your check-in', pushes);

  // Strangers: no news across groups, even when a record points at each other
  world(); await run(T);
  S('Erin', 'rx', { ['f:Kellye:m:' + DAY]: { heart: true } }); S('Erin', 'cmt', { ['f:Kellye:m:' + DAY]: [{ id: 'c1', t: 'hi', at: at(T).getTime(), tg: ['Carolina'] }] });
  S('Olivia', 'qa', { [DAY]: { t: 'x', at: at(T).getTime(), tg: ['Kellye'] } });
  await run(min(1)); const a1 = pushes.length; await run(min(3));
  check('strangers: a reaction, comment or tag from someone she shares no group with sends nothing', a1 === 0 && pushes.length === 0, pushes);
  S('Nina', 'pic', { p1: { day: DAY, cap: '', at: at(min(4)).getTime(), sh: true, tg: [E] } }); await run(min(4));
  check('tags: by permanent key, a friend from the second group hears', pushes.length === 1 && pushes[0].to === 'Erin' && /Nina/.test(pushes[0].title + pushes[0].body), pushes);

  // The weekly spell
  world({ two: false }); P('Nina', 'sched', { spell: { [DAY]: 'Last Quarter Moon' } }); await run(T);
  S('Kellye', 'log', { '2026-12-28': { '_spell_2026-12-28': 1 } }); await run('2026-12-30T00:59:00Z');
  check('weekly spell: nothing before 5pm', !pushes.some(x => x.k === 'spell'), pushes);
  await run('2026-12-30T01:01:00Z');
  const sp = pushes.filter(x => x.k === 'spell');
  check('weekly spell: at 5pm on the Moon\'s day, not to whoever already did it, opens the spell', sp.map(x => x.to).sort().join() === 'Carolina,Lauren,Nina' && sp.every(x => /Last Quarter Moon/.test(x.body) && x.target === 'today:spell' && lines('SP').includes(x.title)), pushes);
  await run('2026-12-30T01:10:00Z'); check('weekly spell: once', !pushes.some(x => x.k === 'spell'), pushes);

  // Two apps, one push
  world({ two: false }); await run(T);
  root.users.uNina.priv.push.ios = JSON.stringify({ t: 'ios-Nina', can: ['in', 'morning'] });
  delete root.users.uLauren.priv.push.web; root.users.uLauren.priv.push.ios = JSON.stringify({ t: 'ios-Lauren', can: ['morning'] });
  S('Kellye', 'log', { [DAY]: { m: 1 } }); await run(min(1));
  const n1 = pushes.filter(x => x.to === 'Nina');
  check('two apps: one push, to the iPhone app when it can open it, shown by Apple with a sound', n1.length === 1 && n1[0].on === 'ios' && n1[0].notification && n1[0].sound && n1[0].target && !n1[0].keys.includes('title'), n1);
  check('two apps: the web app still gets data only', pushes.filter(x => x.on === 'web').every(x => !x.notification && x.keys.includes('title')), pushes);
  check('iPhone app only: no push about something it cannot show', !pushes.some(x => x.to === 'Lauren'), pushes);
  S('Kellye', 'cur', { reading: { t: 'Dune' }, hist: [{ f: 'reading', t: 'Dune', at: min(2) }] }); await run(min(2));
  check('two apps: a kind the iPhone app cannot open yet goes to the Home Screen app', pushes.some(x => x.to === 'Nina' && x.on === 'web'), pushes);
  gone.add('ios-Nina'); S('Carolina', 'log', { [DAY]: { m: 1 } }); await run(min(3));
  check('a dead address is forgotten and the push lands on the other app', pushes.some(x => x.to === 'Nina' && x.on === 'web') && !root.users.uNina.priv.push.ios && root.users.uNina.priv.push.web, root.users.uNina.priv.push);

  // Two runs at once: the second one to save stops before sending
  world({ two: false }); await run(T); S('Kellye', 'log', { [DAY]: { m: 1 } });
  { const real = globalThis.fetch; let hit = 0;
    globalThis.fetch = async (u, o = {}) => { if (/worker\/h3-push-state/.test(String(u)) && o.method === 'PUT' && !hit++) root.worker['h3-push-state'] = JSON.stringify({ ...JSON.parse(root.worker['h3-push-state']), other: 1 }); return real(u, o); };
    await run(min(1)); globalThis.fetch = real;
    check('two runs at once: the one that lost the save sends nothing', hit > 0 && pushes.length === 0, pushes);
    await run(min(2)); check('two runs at once: the next run sends it, once', pushes.length === 3, pushes); }

  // The switch: nothing repeats in either direction
  const flip = v => { root.config.pushSource = v; };
  world({ two: false, source: 'old' }); root.config.oldData = 'open';
  for (const p of PEOPLE) { put('h3-habits-' + p, { m: habit('m', 'Move', true) }); store['recal-fcm-token:' + p] = 'token-' + p; delete root.users[UIDS[p]].priv.push; }
  const both = (who, kind, v) => { put('h3-' + kind + '-' + who, v); S(who, kind, v); };
  await run(T); both('Kellye', 'log', { [DAY]: { m: 1 } }); await run(min(1));
  check('switch: on old, today\'s way', pushes.length === 3, pushes);
  flip('new'); await run(min(2));
  check('switch: old to new repeats nothing', pushes.length === 0 && JSON.parse(root.worker['h3-push-state']).soc.din.Kellye === DAY, pushes);
  both('Nina', 'log', { [DAY]: { m: 1 } }); await run(min(3));
  check('switch: on new, a phone that has only saved the old address still gets its push', pushes.length === 3, pushes);
  flip('old'); await run(min(4)); check('switch: new back to old repeats nothing', pushes.length === 0, pushes);
  both('Lauren', 'log', { [DAY]: { m: 1 } }); await run(min(5)); check('switch: and old carries on', pushes.length === 3, pushes);
  flip('new'); await run(min(6)); check('switch: and forward again, nothing repeats', pushes.length === 0, pushes);
  { const real = globalThis.fetch; const cfg = f => { globalThis.fetch = async (u, o) => (/config\.json/.test(String(u)) ? f() : real(u, o)); };
    cfg(() => new Response('down', { status: 503 })); both('Carolina', 'log', { [DAY]: { m: 1 } }); await run(min(7)); globalThis.fetch = real;
    check('switch: when it cannot be read, the last known answer holds', pushes.length === 4, pushes); }

  // The comparison
  flip('old'); await run(min(8));
  let cmp = await W.compareSources(env, at(min(8)));
  check('compare: the habits that are only in the new place show as extra', cmp.lost === 0 && cmp.extra === 4 && root.worker.compare.extra === 4, cmp);
  put('h3-log-Nina', { [DAY]: { m: 1, s: 1 } }); await run(min(9)); cmp = await W.compareSources(env, at(min(9)));
  check('compare: a tick missing from the new place shows as lost', cmp.lost === 1 && cmp.by['Nina log'].lost === 1, cmp);
  check('compare: only record ids, nothing anyone typed', !/Move|Secret/.test(JSON.stringify(cmp)), cmp);

  // Budget
  world(); await run(T); for (const p of Object.keys(UIDS)) S(p, 'log', { [DAY]: { m: 1 } });
  await run(min(1)); check('budget: six people, everyone in at once, stays under 50', W.callsUsed() < 50, W.callsUsed());
  const n8 = pushes.length; await run(min(2)); check('budget: and all of it lands by the next minute', n8 + pushes.length === 8, [n8, pushes.length]);
  await run(min(3)); console.log('quiet minute, six people:', W.callsUsed(), 'calls');
}
console.log('\n' + results.length + ' checks, ' + results.filter(x => !x).length + ' failed');
process.exit(results.every(Boolean) ? 0 : 1);
