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
let copyMode = 'ok', copyFetches = 0, prefetches = 0, prefetchDown = false;
function resetWorld() {
  store = {}; pushes = [];
  for (const p of PEOPLE) store['recal-fcm-token:' + p] = 'token-' + p;
  store['h3-push-state'] = JSON.stringify({ oneOff: { ninaTest: 'sent' } }); // the one-time test push to Nina is already used, so other tests see only their own pushes
}
const freshTestPush = () => { store['h3-push-state'] = JSON.stringify({}); };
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
  if (url.startsWith('https://cast-and-check-default-rtdb.firebaseio.com/recalData/')) {
    const key = decodeURIComponent(url.split('/recalData/')[1].replace(/\.json$/, ''));
    if ((opts.method || 'GET') === 'PUT') { store[key] = JSON.parse(opts.body); return new Response('null', { status: 200 }); }
    return new Response(JSON.stringify(key in store ? store[key] : null), { status: 200 });
  }
  if (url === W.COPY_URL) {
    copyFetches++;
    if (copyMode === 'down') return new Response('nope', { status: 503 });
    if (copyMode === 'junk') return new Response(JSON.stringify({ A: [{ id: 'x', title: 'no star', body: 'bad' }], E: 'nope' }), { status: 200 });
    return new Response(fs.readFileSync(path.join(HERE, '..', 'push-copy.json'), 'utf8'), { status: 200 });
  }
  if (url.startsWith('https://oauth2.googleapis.com/token')) return new Response(JSON.stringify({ access_token: 'fake-access-token' }), { status: 200 });
  if (url.includes('fcm.googleapis.com')) {
    const m = JSON.parse(opts.body).message;
    pushes.push({ to: m.token.replace('token-', ''), title: m.data.title, body: m.data.body, target: m.data.target });
    return new Response('{}', { status: 200 });
  }
  return new Response('not mocked: ' + url, { status: 500 });
};
const put = (key, obj) => { store[key] = JSON.stringify(obj); };
const putPerson = (p, data) => put('r2:recal:' + p, data);
const cast = (extra = {}) => Object.assign({ journaled: true, noPhone: true, waterOz: 0 }, extra);
const person = (days = {}, weeks = {}) => ({ days, weeks });
const at = (iso) => new Date(iso);
const sentTo = (who) => pushes.filter(x => x.to === who);
async function runAt(iso) { pushes = []; return W.run(env, at(iso)); }
// When several jobs are due in the same minute the Worker spreads them over a few minutes to stay under the
// call limit. This runs the same moment and the next minutes, collecting everything that went out.
async function runSettled(iso, minutes = 4) {
  const all = [];
  for (let i = 0; i < minutes; i++) { await runAt(plus(iso, i * 60)); all.push(...pushes); }
  pushes = all;
}
// The Worker marks what already exists as seen over its first two runs, silently. Do both before changing the data.
async function baseline() { await runAt(D5); await runAt(plus(D5, 5)); pushes = []; }

// 3:30pm Pacific on Mon Oct 5 2026 = Day 5, outside the morning and nudge windows
const D5 = '2026-10-05T22:30:00Z';
const plus = (iso, sec) => new Date(new Date(iso).getTime() + sec * 1000).toISOString();

// ===== exact copy =====
{
  check('reaction copy: heart', W.composeMessage([{ reactor: 'Kellye', glyph: '\u2661', eventKey: 'photo:Nina:5', text: 'your Day 5 photo' }]).title === 'Kellye\u2019s heart is swelling \u2661');
  check('reaction copy: sparkle body', W.composeMessage([{ reactor: 'Kellye', glyph: '\u2726', eventKey: 'photo:Nina:5', text: 'your Day 5 photo' }]).body === 'On your Day 5 photo. A bow is customary. Several bows are encouraged.');
  check('reaction copy: moon title', W.composeMessage([{ reactor: 'Kellye', glyph: '\u263E', eventKey: 'cast:Nina:5', text: 'your Day 5 spell' }]).title === 'Kellye sent you calm tides \u263E');
  const note = W.composeMessage([{ reactor: 'Kellye', glyph: '\u2726', eventKey: 'photo:Nina:5', text: 'your Day 5 photo', note: 'you\u2019ve got this' }]);
  check('reaction copy: note rides along', note.body === '\u201cyou\u2019ve got this\u201d On your Day 5 photo.', note);
  check('reaction copy: bundled', W.composeMessage([{ reactor: 'Kellye', glyph: '\u2661', eventKey: 'photo:Nina:5', text: 'x' }, { reactor: 'Lauren', glyph: '\u2726', eventKey: 'photo:Nina:5', text: 'x' }]).title === 'Kellye and Lauren reacted \u2661 \u2726');
  check('every-time copy rotates by day', W.covenMessage(5, 1).title === 'Day 5 is officially ours \u2726' && W.covenMessage(6, 1).title === 'Day 6, conjured \u2726' && W.covenMessage(7, 1).title === 'All four of us, Day 7 \u2726');
  check('every-time adds the days-running line', W.covenMessage(5, 4).body.endsWith('That\u2019s four days running.'), W.covenMessage(5, 4));
  check('milestone replaces the everyday line', [3, 7, 14, 21, 31].every(n => W.covenMessage(20, n).title === W.COVEN_MILESTONES[n][0]));
  check('roll copy: others and self', W.rollMessage({ type: 'roll', actor: 'Lauren', streak: 20 }).body === 'Twenty days in a row. Somebody get her a cape.' && W.rollMessage({ type: 'rollself', actor: 'Lauren', streak: 20 }).body === 'Twenty days in a row. Your cape is on order and ships whenever we get around to it.');
  check('recap copy: perfect, quiet, strong', W.recapMessage({ perfect: true, spells: 28, possible: 28, photos: 0, reactions: 0 }).title === 'A perfect week \u2726'
    && W.recapMessage({ perfect: false, spells: 11, possible: 28 }).title === 'A softer week'
    && W.recapMessage({ perfect: false, spells: 22, possible: 28, photos: 9, reactions: 31 }).body === 'We cast 22 spells, shared 9 photos, and sent 31 reactions. Come see the damage.');
}

// ===== baseline is silent =====
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 1: cast() }));
put('r2:recal-comments:Kellye', { 'photo:Nina:1': [{ id: 'c1', t: 'old comment', at: '2026-10-01T18:00:00Z' }] });
await runAt(D5);
check('first run sends nothing', pushes.length === 0, pushes);
await runAt(plus(D5, 60));
check('existing comments are not announced', pushes.length === 0, pushes);

// ===== reactions: wait a minute, then send with the note =====
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 5: p === 'Nina' ? { hasPhoto: true } : {} }));
await baseline();
put('r2:recal-reactions:Kellye', { 'photo:Nina:5': ['\u2661'] });
put('r2:recal-reactions:Lauren', { 'photo:Nina:5': ['\u2726'] });
put('r2:recal-comments:Lauren', { 'photo:Nina:5': [{ id: 'n1', t: 'you\u2019ve got this', at: plus(D5, 20), g: '\u2726' }] });
await runAt(plus(D5, 30));
check('reactions wait about a minute (so a note can arrive)', pushes.length === 0, pushes);
await runAt(plus(D5, 120));
{
  const n = sentTo('Nina');
  check('two reactions bundle into one push', n.length === 1 && n[0].title === 'Kellye and Lauren reacted \u2661 \u2726', n);
  await runAt(plus(D5, 300));
  check('and it is not sent twice', pushes.length === 0, pushes);
}
// single reaction with a note
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 5: p === 'Nina' ? { hasPhoto: true } : {} }));
await baseline();
put('r2:recal-reactions:Lauren', { 'photo:Nina:5': ['\u2726'] });
put('r2:recal-comments:Lauren', { 'photo:Nina:5': [{ id: 'n1', t: 'you\u2019ve got this', at: plus(D5, 20), g: '\u2726' }] });
await runAt(plus(D5, 30)); await runAt(plus(D5, 130));
{
  const n = sentTo('Nina');
  check('a note shows up in the reaction push', n.length === 1 && n[0].title === 'Lauren is spellbound \u2726' && n[0].body === '\u201cyou\u2019ve got this\u201d On your Day 5 photo.', n);
  check('a note does not send its own comment push', pushes.length === 1 || pushes.filter(x => x.title.includes('opinions')).length === 0, pushes);
}

// ===== comments =====
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 5: p === 'Nina' ? { hasPhoto: true } : {} }));
await baseline();
put('r2:recal-comments:Kellye', { 'photo:Nina:5': [{ id: 'k1', t: 'This is gorgeous, where is this?', at: plus(D5, 10) }] });
await runAt(plus(D5, 30));
check('poster is told about a comment', sentTo('Nina').length === 1 && sentTo('Nina')[0].title === 'Kellye has opinions about your Day 5 photo' && sentTo('Nina')[0].body === 'This is gorgeous, where is this?', sentTo('Nina'));
check('nobody else is pinged by the first comment', pushes.length === 1, pushes);
put('r2:recal-comments:Lauren', { 'photo:Nina:5': [{ id: 'l1', t: 'Seconded.', at: plus(D5, 100) }] });
await runAt(plus(D5, 130));
check('poster hears the next comment too', sentTo('Nina').some(x => x.title === 'Lauren has opinions about your Day 5 photo'), pushes);
{
  const k = sentTo('Kellye');
  check('an earlier commenter hears the reply', k.length === 1 && k[0].title === 'Lauren couldn\u2019t stay out of it' && k[0].body === 'On Nina\u2019s Day 5 photo: Seconded.', k);
}
check('the author is never pinged about her own comment', sentTo('Lauren').length === 0 && sentTo('Carolina').length === 0, pushes);
// two at once
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 5: p === 'Nina' ? { hasPhoto: true } : {} }));
await baseline();
put('r2:recal-comments:Kellye', { 'photo:Nina:5': [{ id: 'k1', t: 'one', at: plus(D5, 10) }] });
put('r2:recal-comments:Lauren', { 'photo:Nina:5': [{ id: 'l1', t: 'two', at: plus(D5, 12) }] });
await runAt(plus(D5, 30));
check('several comments bundle', sentTo('Nina').length === 1 && sentTo('Nina')[0].title === 'The comments are getting rowdy' && sentTo('Nina')[0].body === '2 new on your Day 5 photo. Go see who said what.', sentTo('Nina'));
// switch off
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 5: p === 'Nina' ? { hasPhoto: true } : {} }));
put('recal-notif-prefs:Nina', { reactions: false });
await baseline();
put('r2:recal-comments:Kellye', { 'photo:Nina:5': [{ id: 'k1', t: 'hi', at: plus(D5, 10) }] });
await runAt(plus(D5, 30));
check('the Reactions and comments switch is respected', sentTo('Nina').length === 0, pushes);
// old comment
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 5: {} }));
await baseline();
put('r2:recal-comments:Kellye', { 'photo:Nina:5': [{ id: 'k1', t: 'ancient', at: '2026-10-05T01:00:00Z' }] });
await runAt(plus(D5, 30));
check('a comment from hours ago is never pushed', pushes.length === 0, pushes);

// ===== every time all four cast =====
resetWorld();
for (const p of PEOPLE) putPerson(p, person({}));
await baseline();
for (const p of ['Nina', 'Kellye', 'Lauren']) putPerson(p, person({ 5: cast() }));
await runAt(plus(D5, 30));
check('three of four casting does not trigger the coven push', !pushes.some(x => x.title.includes('officially ours')), pushes);
putPerson('Carolina', person({ 5: cast() }));
await runAt(plus(D5, 90));
{
  const ok = PEOPLE.every(p => sentTo(p).length === 1 && sentTo(p)[0].title === 'Day 5 is officially ours \u2726' && sentTo(p)[0].body === 'All four of us cast. Go be smug about it.');
  check('all four get one push when the fourth casts', ok, pushes);
  await runAt(plus(D5, 200));
  check('and only once', pushes.length === 0, pushes);
}
// streak line and milestone
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 3: cast(), 4: cast() }));
await baseline();
for (const p of PEOPLE) putPerson(p, person({ 3: cast(), 4: cast(), 5: cast() }));
await runAt(plus(D5, 60));
check('day 3 of the all-four streak uses the milestone line', sentTo('Nina').length === 1 && sentTo('Nina')[0].title === 'Three in a row \u2726', sentTo('Nina'));
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 1: cast(), 2: cast(), 3: cast(), 4: cast() }));
await baseline();
for (const p of PEOPLE) putPerson(p, person({ 1: cast(), 2: cast(), 3: cast(), 4: cast(), 5: cast() }));
await runAt(plus(D5, 60));
check('a longer streak adds the days-running line', sentTo('Kellye').some(x => x.title === 'Day 5 is officially ours \u2726' && x.body.endsWith('That\u2019s five days running.')), sentTo('Kellye'));
check('when everyone hits a streak at once, the coven push covers it', sentTo('Kellye').length === 2 && sentTo('Kellye').some(x => x.title === 'You\u2019re on a roll \u2726') && !sentTo('Kellye').some(x => x.title === 'Nina is on a roll \u2726'), sentTo('Kellye'));
// backfilling an old day never pings
resetWorld();
for (const p of PEOPLE) putPerson(p, person({}));
await baseline();
for (const p of PEOPLE) putPerson(p, person({ 2: cast() }));
await runAt(plus(D5, 60));
check('casting an old day does not ping anyone', pushes.length === 0, pushes);

// ===== on a roll =====
resetWorld();
for (const p of PEOPLE) putPerson(p, person({ 1: cast(), 2: cast(), 3: cast(), 4: cast() }));
for (const p of ['Kellye', 'Lauren', 'Carolina']) putPerson(p, person({}));
await baseline();
putPerson('Nina', person({ 1: cast(), 2: cast(), 3: cast(), 4: cast(), 5: cast() }));
await runAt(plus(D5, 60));
check('others hear that she is on a roll', ['Kellye', 'Lauren', 'Carolina'].every(p => sentTo(p).length === 1 && sentTo(p)[0].title === 'Nina is on a roll \u2726' && sentTo(p)[0].body === 'Five days in a row. Somebody say something nice before it goes to her head.'), pushes);
check('she gets her own private one', sentTo('Nina').length === 1 && sentTo('Nina')[0].title === 'You\u2019re on a roll \u2726', sentTo('Nina'));
check('the plain "cast her spell" push is replaced, not doubled', pushes.length === 4, pushes);

// ===== Sunday recap =====
resetWorld();
const week = {};
for (let n = 5; n <= 11; n++) week[n] = cast();
const SUN = '2026-10-12T01:30:00Z'; // Sun Oct 11, 6:30pm Pacific = Day 11
for (const p of PEOPLE) putPerson(p, person(week));
put('r2:recal-reactions:Kellye', { 'cast:Nina:8': ['\u2661'], 'photo:Nina:9': ['\u2726', '\u263E'] });
await baseline();
await runSettled(SUN);
{
  const rec = PEOPLE.map(p => sentTo(p).find(x => x.title.includes('perfect') || x.title.includes('numbers') || x.title.includes('softer')));
  check('everyone gets the recap on Sunday evening', rec.every(Boolean), pushes);
  check('a week where everyone cast every day is "perfect"', rec.every(r => r && r.title === 'A perfect week \u2726'), rec);
  await runAt(plus(SUN, 120));
  check('the recap goes out once', !pushes.some(x => x.title.includes('perfect')), pushes);
}
resetWorld();
const half = {};
for (let n = 5; n <= 11; n++) half[n] = (n % 2) ? cast() : {};
for (const p of PEOPLE) putPerson(p, person(half));
await baseline();
await runSettled(SUN);
check('a regular week reports the numbers', sentTo('Lauren').some(x => x.title === 'The week, in numbers \u2726' && x.body.startsWith('We cast 16 spells')), sentTo('Lauren'));
resetWorld();
const few = {}; few[8] = cast();
for (const p of PEOPLE) putPerson(p, person(few));
await baseline();
await runSettled(SUN);
check('a quiet week is kind about it', sentTo('Nina').some(x => x.title === 'A softer week' && x.body.includes('Even witches nap')), sentTo('Nina'));
resetWorld();
for (const p of PEOPLE) putPerson(p, person(week));
await runAt('2026-10-11T01:30:00Z'); // Saturday evening
check('no recap on a Saturday', !pushes.some(x => x.title.includes('week')), pushes);
resetWorld();
for (const p of PEOPLE) putPerson(p, person(week));
await runAt('2026-10-05T01:30:00Z'); // Sunday Oct 4, day 4, the short first week
check('no recap in the short first week', !pushes.some(x => x.title.includes('week')), pushes);

// ===== missing device or switch =====
resetWorld();
delete store['recal-fcm-token:Carolina'];
for (const p of PEOPLE) putPerson(p, person({}));
await baseline();
for (const p of PEOPLE) putPerson(p, person({ 5: cast() }));
await runAt(plus(D5, 60));
check('someone without notifications is skipped, the others still hear', sentTo('Carolina').length === 0 && sentTo('Nina').length === 1, pushes);

// ===== the daily brew =====
{
  const D6 = '2026-10-06T19:10:00Z'; // 12:10pm Pacific, Day 6
  const brewTo = (who) => sentTo(who).filter(x => x.title === 'Today\u2019s brew');
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  await runAt('2026-10-06T18:30:00Z'); // 11:30am Pacific
  check('brew: not before noon Pacific', !pushes.some(x => x.title === 'Today\u2019s brew'), pushes);
  put('recal-notif-prefs:Lauren', { morning: false });
  put('r2:recal-qa:Kellye', { 6: { t: 'My sense of humor.', at: '2026-10-06T16:00:00Z' } });
  await runAt(D6);
  check('brew: Nina gets the Day 6 question', brewTo('Nina').length === 1 && brewTo('Nina')[0].body === W.QUESTIONS[6], brewTo('Nina'));
  check('brew: Day 6 question text', W.QUESTIONS[6] === 'What is something about yourself you like more than you did a year ago?');
  check('brew: someone who already answered is skipped', brewTo('Kellye').length === 0);
  check('brew: the morning switch off means no brew', brewTo('Lauren').length === 0);
  check('brew: Carolina gets it too', brewTo('Carolina').length === 1);
  await runAt(plus(D6, 120));
  check('brew: sent once per person per day', brewTo('Nina').length === 0 && brewTo('Carolina').length === 0, pushes);
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  await runAt('2026-10-05T22:30:00Z');
  check('brew: no question on a day without one', !pushes.some(x => x.title === 'Today\u2019s brew'), pushes);
}

// ===== letters: "you got one" ping =====
{
  const pingTo = (who) => sentTo(who).filter(x => / wrote (you something|all of us something) ✦$/.test(x.title));

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:0', to: 'Nina', body: 'already there', opensDay: 10, writtenAt: '2026-10-01T12:00:00Z' }]);
  await runAt(D5);
  check('letters: first run marks existing letters as seen, sends nothing', pingTo('Nina').length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'secret', opensDay: 25, writtenAt: plus(D5, 0) }]);
  await runAt(plus(D5, 60));
  check('letter ping: recipient gets pinged', pingTo('Nina').length === 1, pingTo('Nina'));
  check('letter ping: title names the sender', pingTo('Nina')[0].title === 'Kellye wrote you something ✦', pingTo('Nina'));
  check('letter ping: exact body with the date label', pingTo('Nina')[0].body === 'Kellye sealed a letter with your name on it. It opens Oct 25, Full Moon in Taurus. You\'re the main event, apparently.', pingTo('Nina'));
  check('letter ping: never reveals the letter text', !pingTo('Nina')[0].body.includes('secret'));
  check('letter ping: the sender gets nothing', pingTo('Kellye').length === 0);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Lauren', [{ id: 'Lauren:1', to: 'all', body: 'group secret', opensDay: 25, writtenAt: plus(D5, 0) }]);
  await runAt(plus(D5, 60));
  check('letter ping: a group letter reaches the other three, never the sender',
    pingTo('Nina').length === 1 && pingTo('Kellye').length === 1 && pingTo('Carolina').length === 1 && pingTo('Lauren').length === 0, pushes);
  check('letter ping: group title and exact body', pingTo('Kellye')[0].title === 'Lauren wrote all of us something ✦'
    && pingTo('Kellye')[0].body === 'Lauren sealed a letter for the whole coven. It opens Oct 25, Full Moon in Taurus. Four of us, one envelope, no peeking.', pingTo('Kellye'));

  // sealed for a date that is already open: says so instead of "making you wait"
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Carolina', [{ id: 'Carolina:1', to: 'Nina', body: 'late one', opensDay: 10, writtenAt: '2026-10-20T20:00:00Z' }]);
  await runAt('2026-10-20T20:00:00Z'); // Day 20, well after Day 10 already opened
  check('letter ping: already-open date replaces the wait line',
    pingTo('Nina')[0] && pingTo('Nina')[0].body === 'Carolina sealed a letter with your name on it. It\'s open right now, so there\'s no waiting this time. Go on.', pingTo('Nina'));

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Carolina', [{ id: 'Carolina:1', to: 'Carolina', body: 'to future me', opensDay: 31, writtenAt: plus(D5, 0) }]);
  await runAt(plus(D5, 60));
  check('letter ping: a letter to yourself never pings anyone', pingTo('Nina').length === 0 && pingTo('Carolina').length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('recal-notif-prefs:Nina', { activity: false });
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'secret', opensDay: 25, writtenAt: plus(D5, 0) }]);
  await runAt(plus(D5, 60));
  check('letter ping: the activity switch off blocks it', pingTo('Nina').length === 0, pushes);

  // a letter discovered more than 6 hours after it was written is old news, no ping
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'secret', opensDay: 25, writtenAt: plus(D5, 0) }]);
  await runAt(plus(D5, 7 * 3600));
  check('letter ping: a letter written more than 6 hours before it is first seen is skipped', pingTo('Nina').length === 0, pushes);
}

// ===== letters: evening nudge (every night, not just the night a letter opens) =====
{
  const O10 = '2026-10-11T03:30:00Z'; // 8:30pm Pacific, Oct 10 (Day 10, New Moon in Libra, inside the window)
  const laterNight = '2026-10-13T03:30:00Z'; // 8:30pm Pacific, Oct 12 (Day 12, two nights after opening, still unopened)
  const nudgeTo = (who) => sentTo(who).filter(x => x.title === 'Break the seal ✦');

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 25, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt(O10);
  check('nudge: nothing before the letter is open', nudgeTo('Nina').length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt('2026-10-11T02:30:00Z'); // 7:30pm Pacific, Oct 10: open, but before the 8pm window
  check('nudge: nothing before 8pm Pacific even once open', nudgeTo('Nina').length === 0, pushes);
  await runAt(O10);
  check('nudge: the recipient gets nudged the night her letter opens', nudgeTo('Nina').length === 1, nudgeTo('Nina'));
  check('nudge: exact body, night it opens, one letter', nudgeTo('Nina')[0].body === 'Kellye\'s letter is ready and so, we suspect, are you. New Moon in Libra. Break the seal.', nudgeTo('Nina'));
  check('nudge: only the recipient, never the sender', nudgeTo('Kellye').length === 0);
  await runAt(plus(O10, 300));
  check('nudge: sent once per person per day, not every run', nudgeTo('Nina').length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  put('r2:recal-letters-opened:Nina', { 'Kellye:1': '2026-10-10T20:00:00.000Z' });
  await runAt(O10);
  check('nudge: an already-opened letter does not nudge', nudgeTo('Nina').length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  put('r2:recal-letters:Lauren', [{ id: 'Lauren:1', to: 'all', body: 'y', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt(O10);
  check('nudge: two letters opening the same night pluralize, exact body', nudgeTo('Nina').length === 1
    && nudgeTo('Nina')[0].body === '2 letters are ready for you tonight. Go be adored, one seal at a time.', nudgeTo('Nina'));

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt(laterNight);
  check('nudge: still nudges on a later night, not just the opening night', nudgeTo('Nina').length === 1, nudgeTo('Nina'));
  check('nudge: later-night single-letter line rotates by day (today % 4)',
    nudgeTo('Nina')[0].body === 'Kellye\'s letter isn\'t going anywhere. Neither are we. Break the seal when you\'re ready.', nudgeTo('Nina'));

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  put('r2:recal-letters:Lauren', [{ id: 'Lauren:1', to: 'Nina', body: 'y', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt(laterNight);
  check('nudge: later-night several-letter line rotates too (today % 2)',
    nudgeTo('Nina')[0].body === '2 letters are waiting for you, all from people who adore you. Take them in any order.', nudgeTo('Nina'));

  // self-letters: included in the count, but the sender-named single-letter copy isn't approved for them
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Nina', [{ id: 'Nina:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt(O10);
  check('nudge: a letter only to yourself is skipped, not invented copy', nudgeTo('Nina').length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Nina', [{ id: 'Nina:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'y', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt(O10);
  check('nudge: a self-letter alongside another still counts toward the plural nudge', nudgeTo('Nina').length === 1
    && nudgeTo('Nina')[0].body === '2 letters are ready for you tonight. Go be adored, one seal at a time.', nudgeTo('Nina'));

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runAt('2026-10-09T03:30:00Z'); // 8:30pm Pacific, Oct 8 (Day 8, before the Oct 10-31 window even opens)
  check('nudge: nothing before Day 10, even if (hypothetically) something were open', nudgeTo('Nina').length === 0, pushes);
}

// ===== Oct 11 regression: a failing job must never make earlier pushes repeat =====
// What happened: the letters job pushed a run past Cloudflare's 50 outside calls. The run crashed before it saved
// "already sent", so the same pushes went out again every minute. These tests pin the three guards:
// a call budget, claim-before-send, and one job failing without taking the others down.
{
  const realFetch = globalThis.fetch;
  let calls = 0, failGet = null, failStatePut = false;
  globalThis.fetch = async (url, opts = {}) => {
    calls++;
    const u = String(url);
    if (failGet && u.includes(failGet) && (opts.method || 'GET') === 'GET') return new Response('boom', { status: 500 });
    if (failStatePut && u.includes('recal-push-state') && opts.method === 'PUT') return new Response('boom', { status: 500 });
    return realFetch(url, opts);
  };
  const SUNDAY_630 = '2026-10-12T01:30:00Z'; // Sun Oct 11, 6:30pm Pacific, Day 11
  const dupes = (list) => { const seenK = new Map(); for (const x of list) { const k = x.to + '|' + x.title; seenK.set(k, (seenK.get(k) || 0) + 1); } return [...seenK].filter(([, n]) => n > 1).map(([k]) => k); };
  const sundayWorld = () => {
    resetWorld();
    const wk = {}; for (let n = 5; n <= 11; n++) wk[n] = cast();
    for (const p of PEOPLE) putPerson(p, person(wk));
    put('r2:recal-letters:Kellye', [{ id: 'Kellye:1', to: 'Nina', body: 'x', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
    put('r2:recal-letters:Lauren', [{ id: 'Lauren:1', to: 'all', body: 'y', opensDay: 10, writtenAt: '2026-10-05T12:00:00Z' }]);
  };

  // 1. The real evening: 6:30pm to 10pm, every minute, with letters waiting. Nothing repeats, every run stays under 50 calls.
  sundayWorld();
  await baseline();
  let everything = [], maxCalls = 0;
  for (let m = 0; m < 215; m++) {
    calls = 0; pushes = [];
    await W.run(env, at(plus(SUNDAY_630, m * 60)));
    maxCalls = Math.max(maxCalls, calls);
    everything.push(...pushes);
  }
  check('regression: no push ever repeats across an evening of one-minute runs', dupes(everything.filter(x => /perfect|numbers|softer|still yours|Break the seal|brew/i.test(x.title))).length === 0, dupes(everything));
  check('regression: every run stays under the 50 outside-call limit', maxCalls <= 50, maxCalls);
  check('regression: the letters nudge still reached Nina exactly once', everything.filter(x => x.to === 'Nina' && x.title === 'Break the seal ✦').length === 1, everything.filter(x => x.title === 'Break the seal ✦'));
  check('regression: recap and nudge each reached all four once', ['perfect', 'still yours'].every(k => PEOPLE.every(p => everything.filter(x => x.to === p && x.title.toLowerCase().includes(k)).length <= 1)), everything.map(x => x.to + ':' + x.title));

  // 2. One job's data read fails every minute: the others still send, nothing repeats.
  sundayWorld();
  await baseline();
  failGet = 'recal-letters-opened';
  everything = [];
  for (let m = 0; m < 215; m++) { pushes = []; await W.run(env, at(plus(SUNDAY_630, m * 60))); everything.push(...pushes); }
  failGet = null;
  check('failing job: the letters job failing does not stop the recap and nudge', PEOPLE.every(p => everything.some(x => x.to === p && /perfect|numbers|softer/i.test(x.title))), everything.map(x => x.to + ':' + x.title));
  check('failing job: and nothing repeats while it keeps failing', dupes(everything.filter(x => /perfect|numbers|softer|still yours|brew/i.test(x.title))).length === 0, dupes(everything));

  // 3. If the "already sent" state cannot be saved, scheduled pushes are NOT sent (a missed push beats a repeating one).
  sundayWorld();
  await baseline();
  failStatePut = true;
  everything = [];
  for (let m = 0; m < 10; m++) { pushes = []; await W.run(env, at(plus(SUNDAY_630, m * 60))).catch(() => {}); everything.push(...pushes); }
  failStatePut = false;
  check('state cannot be saved: nothing scheduled is sent', everything.filter(x => /perfect|numbers|softer|still yours|brew|Break the seal/i.test(x.title)).length === 0, everything.map(x => x.title));

  // 4. The call counter is exposed and the cache means a key is never fetched twice in one run.
  sundayWorld();
  await baseline();
  const seenGets = [];
  const f2 = globalThis.fetch;
  globalThis.fetch = async (url, opts = {}) => { if ((opts.method || 'GET') === 'GET') seenGets.push(String(url)); return f2(url, opts); };
  await runAt(plus(SUNDAY_630, 90 * 60));
  globalThis.fetch = f2;
  check('one run never reads the same key twice', new Set(seenGets).size === seenGets.length, seenGets.filter((u, i) => seenGets.indexOf(u) !== i));
  check('callsUsed reports a sane number after a run', typeof W.callsUsed() === 'number' && W.callsUsed() > 0 && W.callsUsed() <= 50, W.callsUsed());
  globalThis.fetch = realFetch;
}

// ===== Nina's one-time intro letter, and a letter ping that fails once must never repeat =====
{
  const realFetch = globalThis.fetch;
  let failLanded = 0; // how many upcoming letter-ping sends to fail
  globalThis.fetch = async (url, opts = {}) => {
    if (failLanded > 0 && String(url).includes('fcm.googleapis.com')) {
      const m = JSON.parse(opts.body).message;
      if (/ wrote (you something|all of us something) ✦$/.test(m.data.title)) { failLanded--; return new Response('boom', { status: 500 }); }
    }
    return realFetch(url, opts);
  };
  const landed = (who) => sentTo(who).filter(x => / wrote (you something|all of us something) ✦$/.test(x.title));
  const introPush = (who) => sentTo(who).filter(x => x.title === "You've got mail, witches ✦");
  const INTRO_BODY = "Nina wrote all of us a letter and it's open. Drop everything. Okay, finish your sentence first.";
  const world = async () => { resetWorld(); for (const p of PEOPLE) putPerson(p, person({})); await baseline(); };
  const fresh = (extra) => Object.assign({ id: 'Nina:9', to: 'all', body: 'private words', opensDay: 5, writtenAt: plus(D5, 0) }, extra);

  await world();
  put('r2:recal-letters:Nina', [fresh({ intro: true })]);
  await runAt(plus(D5, 60));
  check('intro letter: the other three each get the special push, exact copy', ['Kellye', 'Lauren', 'Carolina'].every(p => introPush(p).length === 1 && introPush(p)[0].body === INTRO_BODY), pushes);
  check('intro letter: Nina does not get her own announcement', introPush('Nina').length === 0 && landed('Nina').length === 0, pushes);
  check('intro letter: it replaces the standard ping instead of adding to it', ['Kellye', 'Lauren', 'Carolina'].every(p => landed(p).length === 0), pushes);
  check('intro letter: the push never carries the letter text', !pushes.some(x => (x.title + x.body).includes('private words')), pushes);
  await runAt(plus(D5, 120));
  check('intro letter: not sent twice', pushes.length === 0, pushes);

  await world();
  put('r2:recal-letters:Kellye', [fresh({ id: 'Kellye:9', intro: true })]);
  await runAt(plus(D5, 60));
  check('intro mark from anyone but Nina is ignored, standard ping instead', introPush('Nina').length === 0 && landed('Nina').length === 1 && landed('Nina')[0].title === 'Kellye wrote all of us something ✦', pushes);

  await world();
  put('r2:recal-letters:Nina', [fresh({ to: 'Lauren', intro: true })]);
  await runAt(plus(D5, 60));
  check('intro mark on a letter that is not to All of us is ignored', introPush('Lauren').length === 0 && landed('Lauren').length === 1 && landed('Lauren')[0].title === 'Nina wrote you something ✦', pushes);

  await world();
  put('r2:recal-letters:Nina', [fresh({})]);
  await runAt(plus(D5, 60));
  check('an ordinary letter from Nina to everyone still gets the standard open-now ping', introPush('Kellye').length === 0 && landed('Kellye').length === 1 && landed('Kellye')[0].body === 'Nina sealed a letter for the whole coven. It\'s open right now, so there\'s no waiting this time. Go on.', pushes);

  // retry fix: one failed send, then success, must send exactly once in total
  await world();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:2', to: 'Nina', body: 'x', opensDay: 25, writtenAt: plus(D5, 0) }]);
  failLanded = 1;
  let perRun = [];
  for (let i = 1; i <= 5; i++) { await runAt(plus(D5, i * 60)); perRun.push(landed('Nina').length); }
  check('retry: a ping that fails once is sent exactly once on the retry, then never again', JSON.stringify(perRun) === '[0,1,0,0,0]', perRun);
  check('retry: nothing is left queued after it went out', !JSON.parse(store['r2:recal-push-state']).pendingLetters || Object.keys(JSON.parse(store['r2:recal-push-state']).pendingLetters).length === 0, store['r2:recal-push-state']);

  // a ping that keeps failing gives up after 5 tries and stops
  await world();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:3', to: 'Nina', body: 'x', opensDay: 25, writtenAt: plus(D5, 0) }]);
  failLanded = 99;
  perRun = [];
  for (let i = 1; i <= 8; i++) { await runAt(plus(D5, i * 60)); perRun.push(landed('Nina').length); }
  failLanded = 0;
  check('retry: a ping that always fails sends nothing and stops after 5 tries', perRun.every(n => n === 0), perRun);
  const stuck = JSON.parse(store['r2:recal-push-state']).pendingLetters;
  check('retry: the failed ping is dropped from the queue, not kept forever', !stuck || Object.keys(stuck).length === 0, stuck);

  // evening nudge on a day with no sky tag: no "Day N."
  await world();
  put('r2:recal-letters:Nina', [{ id: 'Nina:7', to: 'all', body: 'x', opensDay: 16, writtenAt: '2026-10-05T12:00:00Z' }]);
  await runSettled('2026-10-17T03:30:00Z'); // 8:30pm Pacific, Oct 16 (Day 16, no sky tag); jobs due together spread over a few minutes
  const n16 = sentTo('Lauren').filter(x => x.title === 'Break the seal ✦');
  check('nudge: on a day with no sky tag the line drops the night name', n16.length === 1 && n16[0].body === 'Nina\'s letter is ready and so, we suspect, are you. Break the seal.', n16);
  check('nudge: no stray "Day N" in it', n16.length === 1 && !/Day \d/.test(n16[0].body), n16);

  globalThis.fetch = realFetch;
}


// ===== casting a spell must never cost anyone a notification (only the 7pm "not cast yet" nudge stops) =====
{
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person(p === 'Kellye' ? { 10: cast() } : {}));
  await baseline();
  put('r2:recal-letters:Nina', [{ id: 'Nina:cast1', to: 'all', body: 'x', opensDay: 10, writtenAt: '2026-10-10T15:20:00Z' }]);
  put('r2:recal-reactions:Lauren', { 'cast:Kellye:10': ['\u2661'] });
  await runSettled('2026-10-10T15:30:00Z');   // 8:30am Pacific, Day 10
  const morning = sentTo('Kellye');
  check('cast her spell and still gets the letter push', morning.some(x => x.title === 'Nina wrote all of us something \u2726'), morning.map(x => x.title));
  check('cast her spell and still gets the morning spell', morning.some(x => /Day 10 of Spells/.test(x.title)), morning.map(x => x.title));
  check('cast her spell and still gets reactions to that spell', morning.some(x => /heart is swelling/.test(x.title)), morning.map(x => x.title));
  await runSettled('2026-10-10T20:30:00Z');   // 1:30pm Pacific
  check('cast her spell and still gets the daily question', sentTo('Kellye').some(x => x.title === 'Today\u2019s brew'), sentTo('Kellye').map(x => x.title));
  await runSettled('2026-10-11T02:30:00Z');   // 7:30pm Pacific
  const NUDGE = /Still time for Day|spell isn\u2019t cast|still yours|streak/i;
  check('the 7pm not-cast-yet nudge skips her, because she has cast', !sentTo('Kellye').some(x => NUDGE.test(x.title)), sentTo('Kellye').map(x => x.title));
  check('and it still goes to people who have not cast', sentTo('Lauren').some(x => NUDGE.test(x.title)), sentTo('Lauren').map(x => x.title));
  await runSettled('2026-10-11T03:30:00Z');   // 8:30pm Pacific
  check('cast her spell and still gets the evening letters nudge', sentTo('Kellye').some(x => x.title === 'Break the seal \u2726'), sentTo('Kellye').map(x => x.title));
}


// ===== the one-time resend of Nina's intro push: Oct 18, 10pm Pacific, to everyone but Nina =====
{
  const INTRO = { id: 'Nina:intro', to: 'all', body: 'x', opensDay: 16, writtenAt: '2026-10-16T22:00:00Z', intro: true };
  const TITLE = "You've got mail, witches \u2726";
  const BODY = "Nina wrote all of us a letter and it's open. Drop everything. Okay, finish your sentence first.";
  const intro = (who) => sentTo(who).filter(x => x.title === TITLE && x.body === BODY);
  const world = async (letters, setup) => {
    resetWorld();
    for (const p of PEOPLE) putPerson(p, person({}));
    if (setup) setup();
    put('r2:recal-letters:Nina', letters);
    await baseline();
  };

  await world([INTRO]);
  await runSettled('2026-10-19T04:40:00Z');   // 9:40pm Pacific, too early
  check('one-time resend: nothing goes out before 10pm', PEOPLE.every(p => intro(p).length === 0), pushes.map(x => x.to + ': ' + x.title));
  await runSettled('2026-10-19T05:05:00Z');   // 10:05pm Pacific
  check('one-time resend: at 10pm the other three get the original push, same words', ['Kellye', 'Lauren', 'Carolina'].every(p => intro(p).length === 1), pushes.map(x => x.to + ': ' + x.title));
  check('one-time resend: Nina does not get her own letter push', intro('Nina').length === 0);
  await runSettled('2026-10-19T05:20:00Z');
  check('one-time resend: and it does not send again later that morning', PEOPLE.every(p => intro(p).length === 0), pushes.map(x => x.to + ': ' + x.title));
  await runSettled('2026-10-19T07:05:00Z');   // 12:05am, a new day
  check('one-time resend: nor after midnight', PEOPLE.every(p => intro(p).length === 0));

  await world([INTRO]);
  await runSettled('2026-10-20T05:05:00Z');   // the next night
  check('one-time resend: it never fires on another day', PEOPLE.every(p => intro(p).length === 0));

  await world([INTRO], () => put('r2:recal-letters-opened:Lauren', { 'Nina:intro': '2026-10-17T05:00:00Z' }));
  await runSettled('2026-10-19T05:05:00Z');
  check('one-time resend: everyone gets it, even someone who already opened the letter', ['Kellye', 'Lauren', 'Carolina'].every(p => intro(p).length === 1), pushes.map(x => x.to + ': ' + x.title));

  await world([INTRO], () => put('recal-notif-prefs:Carolina', { activity: false }));
  await runSettled('2026-10-19T05:05:00Z');
  check('one-time resend: it respects the Coven activity switch', intro('Carolina').length === 0 && intro('Kellye').length === 1 && intro('Lauren').length === 1);

  await world([{ id: 'Nina:plain', to: 'all', body: 'x', opensDay: 16, writtenAt: '2026-10-16T22:00:00Z' }]);
  await runSettled('2026-10-19T05:05:00Z');
  check('one-time resend: an ordinary letter without the intro mark is never resent', PEOPLE.every(p => intro(p).length === 0));

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:fake', to: 'all', body: 'x', opensDay: 16, writtenAt: '2026-10-16T22:00:00Z', intro: true }]);
  await baseline();
  await runSettled('2026-10-19T05:05:00Z');
  check('one-time resend: the intro mark only counts on a letter from Nina', PEOPLE.every(p => intro(p).length === 0));
}


// ===== pushes say which post they are about, so a tap can open that post =====
{
  const cm = (author, eventKey, role = 'owner') => ({ author, eventKey, t: 'hi', owner: 'Nina', noun: 'Day 5 spell', role });
  check('comment push: one post means that post', W.composeComments([cm('Kellye', 'cast:Nina:5')]).target === 'post:cast:Nina:5', W.composeComments([cm('Kellye', 'cast:Nina:5')]));
  check('comment push: several comments on the same post still mean that post', W.composeComments([cm('Kellye', 'cast:Nina:5'), cm('Lauren', 'cast:Nina:5')]).target === 'post:cast:Nina:5');
  check('comment push: several posts mean the feed', W.composeComments([cm('Kellye', 'cast:Nina:5'), cm('Lauren', 'photo:Nina:5')]).target === 'tea');
  check('comment push: the wording is unchanged', W.composeComments([cm('Kellye', 'cast:Nina:5')]).title === 'Kellye has opinions about your Day 5 spell');
  const rx = (reactor, eventKey) => ({ reactor, glyph: '\u2661', eventKey, text: 'your Day 5 spell' });
  check('reaction push: one post means that post', W.composeMessage([rx('Kellye', 'cast:Nina:5')]).target === 'post:cast:Nina:5');
  check('reaction push: several posts mean the feed', W.composeMessage([rx('Kellye', 'cast:Nina:5'), rx('Lauren', 'photo:Nina:5')]).target === 'tea');
  check('reaction push: held overnight still carries it', W.composeMessage([{ ...rx('Kellye', 'cast:Nina:5'), heldOvernight: true }]).target === 'post:cast:Nina:5');
  check('activity push: one spell means that post', W.composeActivity([{ id: 'cast:Kellye:10', type: 'cast', actor: 'Kellye', day: 10 }], 2).target === 'post:cast:Kellye:10');
  check('activity push: the post id uses the same swap the app does', W.composeActivity([{ id: 'cur:Kellye:reading:2026-10-10T18:00:00.123Z', type: 'currently', actor: 'Kellye', field: 'reading', value: 'x', at: '2026-10-10T18:00:00.123Z' }], 2).target === 'post:cur:Kellye:reading:2026-10-10T18:00:00_123Z');
  check('activity push: the full-coven moment means its post', W.composeActivity([{ id: 'coven:10', type: 'coven', day: 10, streak: 2 }], 4).target === 'post:coven:10');
  check('activity push: several things at once mean the feed', W.composeActivity([{ id: 'cast:Kellye:10', type: 'cast', actor: 'Kellye' }, { id: 'photo:Kellye:10', type: 'photo', actor: 'Kellye' }], 2).target === 'tea');
  check('streak pushes mean the feed', W.rollMessage({ type: 'roll', actor: 'Kellye', streak: 5 }).target === 'tea' && W.rollMessage({ type: 'rollself', actor: 'Kellye', streak: 5 }).target === 'tea');
}
{
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('r2:recal-letters:Nina', [{ id: 'Nina:intro', to: 'all', body: 'x', opensDay: 16, writtenAt: '2026-10-16T22:00:00Z', intro: true }]);
  await baseline();
  await runSettled('2026-10-19T05:05:00Z');   // 10:05pm Pacific, the resend and the morning spell
  const resend = sentTo('Kellye').find(x => x.title === "You've got mail, witches \u2726");
  check('the letter resend says it is about letters, in the push itself', resend && resend.target === 'letters', resend);
  await runSettled('2026-10-18T15:35:00Z');   // the next morning, 8:35am Pacific: the morning spell
  const morning = sentTo('Kellye').find(x => /Day 18 of Spells/.test(x.title));
  check('the morning spell carries no target, so a tap just opens the app', morning && morning.target === undefined, morning);
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Nina', [{ id: 'Nina:x', to: 'Kellye', body: 'x', opensDay: 25, writtenAt: '2026-10-19T05:00:00Z' }]);
  await runSettled('2026-10-19T05:05:00Z');
  const landed = sentTo('Kellye').find(x => / wrote you something/.test(x.title));
  check('a "letter landed" push says it is about letters', landed && landed.target === 'letters', landed);
}

// ===== letters: the Gemini Moon (Day 29) and Moon in Cancer (Day 30) nights =====
{
  const O29 = '2026-10-30T03:30:00Z'; // 8:30pm Pacific, Oct 29 (Day 29)
  const O30 = '2026-10-31T03:30:00Z'; // 8:30pm Pacific, Oct 30 (Day 30)
  const nudgeTo = (who) => sentTo(who).filter(x => x.title === 'Break the seal ✦');
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:29', to: 'Nina', body: 'x', opensDay: 29, writtenAt: '2026-10-28T20:00:00Z' }]);
  await runAt(O29);
  check('Day 29 nudge names the Gemini Moon', nudgeTo('Nina').length === 1 && nudgeTo('Nina')[0].body === 'Kellye\'s letter is ready and so, we suspect, are you. Gemini Moon. Break the seal.', nudgeTo('Nina'));
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:30', to: 'Nina', body: 'x', opensDay: 30, writtenAt: '2026-10-28T20:00:00Z' }]);
  await runAt(O29);
  check('Day 30 letter is not nudged the night before it opens', nudgeTo('Nina').length === 0, pushes);
  await runAt(O30);
  check('Day 30 nudge names the Moon in Cancer', nudgeTo('Nina').length === 1 && nudgeTo('Nina')[0].body === 'Kellye\'s letter is ready and so, we suspect, are you. Moon in Cancer. Break the seal.', nudgeTo('Nina'));
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  put('r2:recal-letters:Lauren', [{ id: 'Lauren:30', to: 'Nina', body: 'x', opensDay: 30, writtenAt: plus('2026-10-28T20:05:00Z', 0) }]);
  await runAt('2026-10-28T20:06:00Z');
  const ping30 = sentTo('Nina').find(x => / wrote you something/.test(x.title));
  check('a Day 30 letter ping carries the Cancer date label', ping30 && ping30.body === 'Lauren sealed a letter with your name on it. It opens Oct 30, Moon in Cancer. You\'re the main event, apparently.', ping30);
}

// ===== three moves in a week =====
{
  const NOW = '2026-10-05T22:31:00Z'; // just after D5
  const fresh = '2026-10-05T21:00:00Z'; // 2pm Pacific, same day
  const old = '2026-10-02T21:00:00Z';
  const wk = (...ts) => ({ 1: { sessions: [0, 1, 2].map(i => ts[i] ? { done: true, timestamp: ts[i] } : { done: false, timestamp: null }) } });
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  putPerson('Nina', person({}, wk(old, old)));
  await runAt(NOW);
  check('two moves send nothing', pushes.length === 0, pushes);
  putPerson('Nina', person({}, wk(old, old, fresh)));
  await runAt(plus(NOW, 60));
  const OTHERS = [
    ['Nina is making the rest of us look bad ✦', 'Three moves this week. Go see for yourself and give her the applause she’s earned.'],
    ['Somebody is glowing ✦', 'It’s Nina. Three moves this week. Open the app and tell her how loud we’re allowed to be about it.'],
    ['Nina just hit three moves ✦', 'The receipts are in The Tea. Go look, then say something nice before it goes to her head.']
  ];
  const SELF = [
    ['Go off, queen ✦', 'Three moves this week. The glow is showing, and we’re taking full credit.'],
    ['Okay, we see you ✦', 'Three moves this week. Open the app and see who has already left you applause.'],
    ['You, but make it iconic ✦', 'Three moves this week and the whole coven knows it. Go see what they’re saying.']
  ];
  const isOne = (m, set) => set.some(([t, b]) => m.title === t && m.body === b);
  check('third move: others each get one push, one of the three approved versions', ['Kellye', 'Lauren', 'Carolina'].every(p => sentTo(p).length === 1 && isOne(sentTo(p)[0], OTHERS)), pushes);
  check('third move: all three others get the same version', new Set(['Kellye', 'Lauren', 'Carolina'].map(p => sentTo(p)[0].title)).size === 1, pushes);
  check('third move: she gets her own, one of the three approved versions', sentTo('Nina').length === 1 && isOne(sentTo('Nina')[0], SELF), sentTo('Nina'));
  check('third move: nobody gets the retired wording', !pushes.some(x => /showing off/.test(x.title)), pushes);
  await runAt(plus(NOW, 300));
  await runAt(plus(NOW, 600));
  check('third move: once only, not every run', pushes.length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  putPerson('Kellye', person({}, wk(old, old, old)));
  await runAt(NOW);
  check('a third move logged days ago is never news', pushes.length === 0, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('recal-notif-prefs:Lauren', { activity: false });
  await baseline();
  putPerson('Carolina', person({}, wk(old, old, fresh)));
  await runAt(NOW);
  check('the activity switch is respected', sentTo('Lauren').length === 0 && sentTo('Nina').length === 1 && sentTo('Kellye').length === 1, pushes);

  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  putPerson('Nina', person({}, wk(old, old, fresh)));
  await runAt(NOW);
  check('three moves does not replace or double any other push', pushes.length === 4, pushes);
}


// ---------- three moves: the wording rotates, and is stable for the same event ----------
{
  const movesMessage = W.movesMessage;
  const seenO = new Set(), seenS = new Set();
  for (const a of ['Nina', 'Kellye', 'Lauren', 'Carolina']) for (let wk = 0; wk < 6; wk++) {
    seenO.add(movesMessage({ type: 'moves3', actor: a, week: wk }).title.replace(a, '{who}'));
    seenS.add(movesMessage({ type: 'moves3self', actor: a, week: wk }).title);
  }
  check('moves wording: all three versions come up across people and weeks', seenO.size === 3 && seenS.size === 3, [...seenO, ...seenS]);
  check('moves wording: the same event always reads the same', JSON.stringify(movesMessage({ type: 'moves3', actor: 'Lauren', week: 3 })) === JSON.stringify(movesMessage({ type: 'moves3', actor: 'Lauren', week: 3 })));
  check('moves wording: no em dashes anywhere', ![...Array.from({ length: 12 }, (_, i) => movesMessage({ type: i % 2 ? 'moves3' : 'moves3self', actor: 'Nina', week: i }))].some(m => /\u2014/.test(m.title + m.body)));
}

// ---------- one-time letter-nights push ----------
{
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  const D28_8AM = '2026-10-28T15:05:00Z'; // 8:05am Pacific
  const D28_9AM = '2026-10-28T16:05:00Z'; // 9:05am Pacific
  await runSettled(D28_8AM);
  check('letter nights: nothing before 9am on Oct 28', !pushes.some(x => x.title === 'Gemini Moon is Thursday ✦'), pushes);
  await runSettled(D28_9AM);
  check('letter nights: all four get it, exact copy', PEOPLE.every(p => sentTo(p).filter(x => x.title === 'Gemini Moon is Thursday ✦' && x.body === 'Two new letter nights this week, and Gemini goes first. Write yours before the Moon moves on.').length === 1), pushes);
  await runSettled(plus(D28_9AM, 600));
  const again = pushes.filter(x => x.title === 'Gemini Moon is Thursday ✦').length;
  await runSettled(plus(D28_9AM, 3600));
  check('letter nights: once only', again === 0 && pushes.filter(x => x.title === 'Gemini Moon is Thursday ✦').length === 0, pushes);
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  await runSettled('2026-10-29T16:05:00Z');
  check('letter nights: not sent on any other day', !pushes.some(x => x.title === 'Gemini Moon is Thursday ✦'), pushes);
}

// ---------- last call to write a letter (8pm Pacific, the evening before a letter night closes) ----------
{
  const CANCER = 'Homework due tonight, sorry \u2726', HALLOWEEN = 'Last call, then go be weird \u2726';
  const CANCER_BODY = 'The only assignment: one letter for Moon in Cancer. It closes tonight. Gold stars for feelings.';
  const HALLOWEEN_BODY = 'Halloween letters close tonight. Seal one before the party starts.';
  const has = (title) => pushes.filter(x => x.title === title);
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('r2:recal-letters:Kellye', [{ id: 'Kellye:9', to: 'Nina', body: 'wrote it', opensDay: 30, writtenAt: '2026-10-28T12:00:00Z' }]);
  put('r2:recal-letters:Lauren', [{ id: 'Lauren:9', to: 'Lauren', body: 'to me', opensDay: 30, writtenAt: '2026-10-28T12:00:00Z' }]);
  put('r2:recal-letters:Carolina', [{ id: 'Carolina:9', to: 'all', body: 'wrong night', opensDay: 25, writtenAt: '2026-10-20T12:00:00Z' }]);
  await baseline();
  await runSettled('2026-10-30T02:50:00Z'); // 7:50pm Pacific, Oct 29
  check('last call: nothing before 8pm', !has(CANCER).length, pushes);
  await runSettled('2026-10-30T03:05:00Z'); // 8:05pm Pacific
  const got = has(CANCER);
  check('last call: only people who have not written for that night', got.length === 2 && ['Nina', 'Carolina'].every(p => got.some(x => x.to === p)), got);
  check('last call: exact copy', got.every(x => x.body === CANCER_BODY), got);
  check('last call: no target, so a tap just opens the app', got.every(x => !x.target), got);
  await runSettled('2026-10-30T04:30:00Z'); // 9:30pm
  check('last call: once only', has(CANCER).length === 0 || has(CANCER).length === got.length, pushes);
  // Oct 30: Halloween. Nina wrote for night 31 on Oct 29, so she is skipped.
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('r2:recal-letters:Nina', [{ id: 'Nina:9', to: 'all', body: 'boo', opensDay: 31, writtenAt: '2026-10-29T12:00:00Z' }]);
  await baseline();
  await runSettled('2026-10-31T03:05:00Z'); // 8:05pm Pacific, Oct 30
  const h = has(HALLOWEEN);
  check('last call (Halloween): the other three get it, Nina already wrote', h.length === 3 && !h.some(x => x.to === 'Nina') && h.every(x => x.body === HALLOWEEN_BODY), h);
  // No last call on days with no letter night the next day, or after Halloween.
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  await baseline();
  await runSettled('2026-10-28T02:35:00Z'); // Oct 27, next day is not a letter night
  await runSettled('2026-10-31T16:00:00Z');
  check('last call: not sent on other days', !has(CANCER).length && !has(HALLOWEEN).length, pushes);
  // Switched off with the Coven activity switch.
  resetWorld();
  for (const p of PEOPLE) putPerson(p, person({}));
  put('recal-notif-prefs:Nina', { activity: false });
  await baseline();
  await runSettled('2026-10-30T03:05:00Z');
  check('last call: respects the Coven activity switch', !has(CANCER).some(x => x.to === 'Nina') && has(CANCER).length === 3, has(CANCER));
  check('last call: no em dashes in the copy', !/\u2014/.test(CANCER + CANCER_BODY + HALLOWEEN + HALLOWEEN_BODY));
}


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

  // Budget: a Monday 8am run with everything on (Round 2 run first, then the habit jobs) stays under the limit
  resetWorld();
  W.H3_JOBS_ON.result = true;
  for (const p of PEOPLE) { put('h3-habits-' + p, { r1: habit({ id: 'r1' }), j: habit({ id: 'j', name: 'Journal', preset: 'journal' }) }); put('h3-vote-' + p, { '2026-11-09': 'walk' }); }
  pushes = [];
  await W.run(env, at(MORN.Mon)); await W.habitsRun(env, at(MORN.Mon));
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
  await W.run(env, at(MORN.Mon)); await W.habitsRun(env, at(MORN.Mon)); await W.h3CommentsRun(env, at(MORN.Mon));
  W.H3_JOBS_ON.result = false;
  check('h3 comments: Monday 8am with every job plus comments stays under the 50 call limit', W.callsUsed() < 50, W.callsUsed());
  const firstMin = pushes.filter(x => /opinions/.test(x.title)).length;
  const next = new Date(new Date(MORN.Mon).getTime() + 60000).toISOString();
  await W.run(env, at(next)); await W.habitsRun(env, at(next)); await W.h3CommentsRun(env, at(next));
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


// --- one-time push to Lauren for her birth details (Nov 13, 2026) ---
{
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  const isIt = x => x.title === W.ONE_OFF_LAUREN.msg.title;
  resetWorld();
  await runH('2026-11-13T15:20:00Z'); // 7:20am Pacific
  check('one-off Lauren: nothing before 7:30am', !pushes.some(isIt), pushes);
  await runH('2026-11-13T15:31:00Z'); // 7:31am Pacific
  check('one-off Lauren: goes to Lauren only, once, at 7:30', pushes.filter(isIt).length === 1 && pushes.find(isIt).to === 'Lauren', pushes);
  check('one-off Lauren: no em dashes', !/[–—]/.test(W.ONE_OFF_LAUREN.msg.title + W.ONE_OFF_LAUREN.msg.body));
  await runH('2026-11-13T15:36:00Z');
  check('one-off Lauren: never repeats', !pushes.some(isIt), pushes);
  resetWorld(); await runH('2026-11-14T15:31:00Z');
  check('one-off Lauren: other days, nothing', !pushes.some(isIt), pushes);
  resetWorld(); put('recal-notif-prefs:Lauren', { activity: false }); await runH('2026-11-13T15:31:00Z');
  check('one-off Lauren: respects her Coven activity switch', !pushes.some(isIt), pushes);
  check('one-off Lauren: stays under the call budget', W.callsUsed() < 46, W.callsUsed());
}
// ===== send log (Dec 2026): the last send result per person is saved in h3-push-state, so a rejected push is visible =====
{
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  resetWorld();
  await runH('2026-11-13T15:31:00Z');
  let sl = (JSON.parse(store['h3-push-state'] || '{}')).sendLog || {};
  check('send log: a delivered push is recorded as ok with a time', sl.Lauren && sl.Lauren.ok === true && !!sl.Lauren.at, sl);
  resetWorld();
  const realFetch = globalThis.fetch;
  globalThis.fetch = async (url, opts) => String(url).includes('fcm.googleapis.com') ? new Response('{"error":"UNREGISTERED"}', { status: 404 }) : realFetch(url, opts);
  await runH('2026-11-13T15:31:00Z');
  globalThis.fetch = realFetch;
  sl = (JSON.parse(store['h3-push-state'] || '{}')).sendLog || {};
  check('send log: a rejected push is recorded as not ok with the reason', sl.Lauren && sl.Lauren.ok === false && /fcm 404/.test(sl.Lauren.err || ''), sl);
  check('send log: stays under the call budget', W.callsUsed() < 46, W.callsUsed());
}
// ===== one-time test push to Nina (Dec 2026) =====
{
  const runH = async (iso) => { pushes = []; return W.habitsRun(env, at(iso), { fresh: true }); };
  const isIt = x => x.title === W.ONE_OFF_NINA_TEST.msg.title;
  resetWorld(); freshTestPush();
  await runH('2026-12-02T03:10:00Z');
  check('test push: first run sends it to Nina only', pushes.filter(isIt).length === 1 && pushes.find(isIt).to === 'Nina', pushes);
  const sl = (JSON.parse(store['h3-push-state'] || '{}')).sendLog || {};
  check('test push: the result is recorded in the send log', sl.Nina && sl.Nina.job === 'oneOffNinaTest' && sl.Nina.ok === true, sl);
  await runH('2026-12-02T03:15:00Z');
  check('test push: never repeats', !pushes.some(isIt), pushes);
  resetWorld(); freshTestPush(); put('recal-notif-prefs:Nina', { activity: false }); await runH('2026-12-02T03:10:00Z');
  check('test push: respects her Coven activity switch', !pushes.some(isIt), pushes);
  resetWorld(); freshTestPush(); delete store['recal-fcm-token:Nina']; await runH('2026-12-02T03:10:00Z');
  check('test push: no address saved, nothing sent', !pushes.some(isIt), pushes);
  resetWorld(); freshTestPush(); await runH('2026-12-02T03:10:00Z');
  check('test push: stays under the call budget', W.callsUsed() < 46, W.callsUsed());
  check('test push: no em dashes', !/[–—]/.test(W.ONE_OFF_NINA_TEST.msg.title + W.ONE_OFF_NINA_TEST.msg.body));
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
    put('h3-push-state', { oneOff: { ninaTest: 'sent' }, queue: [{ person: 'Q1', job: 'h3morning', msg: { title: 'Old ✦', body: 'old' }, at: Date.parse('2026-11-09T02:00:00Z') - 3 * 3600000 }] });
    store['recal-fcm-token:Q1'] = 'token-Q1';
    pushes = [];
    await W.habitsRun(env, at('2026-11-09T02:00:00Z'), { fresh: true }); // Sunday 6pm, no morning job
    check('queue: a push queued more than 2 hours ago is dropped', !pushes.some(x => x.title === 'Old ✦') && !(JSON.parse(store['h3-push-state']).queue || []).length, pushes);
    // A queued push is sent once even if the save after sending fails
    resetWorld();
    put('h3-push-state', { oneOff: { ninaTest: 'sent' }, queue: [{ person: 'Q2', job: 'h3morning', msg: { title: 'Queued ✦', body: 'q' }, at: Date.parse(MON) }] });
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
console.log('\n' + results.length + ' checks, ' + results.filter(x => !x).length + ' failed');
process.exit(results.every(Boolean) ? 0 : 1);
