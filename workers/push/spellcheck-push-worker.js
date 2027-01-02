// Spell Check push Worker. Sends every push for the habit tracker (index.html): the morning line, the brew,
// the evening nudge, the coven habit vote and result, the Sunday recap, and the social pushes (reactions,
// comments, tags, showed up, milestones). All wording lives in push-copy.json, fetched from GitHub Pages.
// The Round 2 jobs (Oct 1 to 31, 2026) were removed in Dec 2026; git history has them.
// A separate Worker from the media-search one. It has no public endpoints that do anything,
// so nobody can trigger pushes from outside.
//
// Needs ONE secret (Settings > Variables and Secrets):
//   FIREBASE_SERVICE_ACCOUNT  = the full JSON of a Firebase service-account key
// Needs ONE Cron Trigger (Settings > Triggers):  */1 * * * *  (every minute, so reaction and comment
// pushes are not late)

const DB = 'https://cast-and-check-default-rtdb.firebaseio.com/recalData/';
const ROOT = 'https://cast-and-check-default-rtdb.firebaseio.com/';
const COVEN = ['Nina', 'Kellye', 'Lauren', 'Carolina'];
// Everyone, by permanent key. A key never changes and is what every saved record, post id and tag uses: the four coven
// accounts keep their first names, everyone else's key is their account id. What people see is nm(key).
let PEOPLE = COVEN.slice();
// Tests only: run the Worker with more people (two groups of up to 8) to check the call budget.
let TEST_PEOPLE = null;
export function setPeopleForTests(list) { TEST_PEOPLE = PEOPLE = list; GROUPS = [{ id: 'coven', people: PEOPLE }]; }

// ---------- where the data comes from (roadmap step 6, Dec 23, 2026) ----------
// config/pushSource in the database, set by hand in the Firebase console, decides:
//   'new'            the signed-in paths, read with this Worker's own token. The people come from the groups, news goes only
//                    to people who share a group, and the iPhone app gets pushes.
//   anything else    the old public copies in recalData, for the coven's four, as before. Once an hour the two are compared
//                    and the number of differences is saved at worker/compare (nobody but this Worker and the console can read it).
// config/oldData = 'closed' tells the Worker to stop looking in recalData for push addresses and switches.
let MODE = 'old';
let CONFIG = null; // the last config that was read, so one failed read never flips the source
let GROUPS = [{ id: 'coven', people: PEOPLE }];
let UID = {}; // key -> account id
let NAMES = {}; // key -> the name people see
let DEVICES = {}; // key -> { web: {t}, ios: {t, can} }
const isNew = () => MODE === 'new';
const nm = p => NAMES[p] || p;
const groupsOf = p => GROUPS.filter(g => g.people.includes(p));
// Every group has its own weekly vote and shared habit (Nina, Jan 1, 2027): one tap counts in every group someone is in, each group
// counts only its own people. A group of one has nobody to vote with.
const hasVote = g => g.id === 'coven' || g.people.length > 1;
const homeOf = p => groupsOf(p)[0] || { id: '', people: [p] }; // the coven, else the first group someone joined: the recap
// Everyone's votes in one group, as {person: {week: pick}}. The old source only knows the coven's.
async function votesIn(g) {
  const out = {};
  for (const p of g.people) out[p] = (await readKey('h3-vote-' + p + (isNew() ? '@' + g.id : ''))) || {};
  return out;
}
const matesOf = p => uniq(groupsOf(p).flatMap(g => g.people)).filter(x => x !== p);
const mates = (a, b) => a === b || groupsOf(a).some(g => g.people.includes(b));
// A line written for four, said for a group of another size ("All four of us" becomes "All five of us", or "Both of us").
export function sized(line, n) {
  if (n === 4) return line;
  const w = { 3: 'three', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight' }[n] || String(n);
  const f = t => t.replace(/All four/g, n === 2 ? 'Both' : 'All ' + w).replace(/\bfour\b/g, n === 2 ? 'two' : w);
  return { ...line, title: f(line.title), body: f(line.body), ...(line.titles ? { titles: line.titles.map(f) } : {}) };
}

// Same swap the app uses for feed post ids, so a push can point at the exact post.
const safeKey = (id) => String(id).replace(/[.#$\[\]\/]/g, '_');
function domainOf(u) {
  try { return new URL(/^https?:\/\//i.test(u) ? u : 'https://' + u).hostname.replace(/^www\./, ''); } catch (e) { return ''; }
}
// Every comment push says which post it is about, so a tap can open that post. Several posts means the feed.
export function composeComments(items) {
  const events = uniq(items.map(i => i.eventKey));
  return { ...composeCommentsText(items), target: events.length === 1 ? 'post:' + events[0] : 'tea' };
}
function composeCommentsText(items) {
  const events = uniq(items.map(i => i.eventKey));
  if (items.length === 1) {
    const it = items[0];
    if (it.role === 'owner') return { title: `${it.author} has opinions about your ${it.noun}`, body: trunc(it.t, 90) };
    const whose = it.owner ? `${it.owner}\u2019s` : 'the';
    return { title: `${it.author} couldn\u2019t stay out of it`, body: `On ${whose} ${it.noun}: ${trunc(it.t, 90)}` };
  }
  const where = events.length === 1 && items.every(i => i.role === 'owner') ? `your ${items[0].noun}` : 'the coven feed';
  return { title: 'The comments are getting rowdy', body: `${items.length} new on ${where}. Go see who said what.` };
}
const trunc = (t, n = 90) => { t = String(t || '').trim(); return t.length > n ? t.slice(0, n - 1).trimEnd() + '\u2026' : t; };

// Same lines and same picking as the feed in index.html, so a push and its
// feed post read identically. Keep FEED_LINES and pickLine in sync with it.
export const FEED_LINES = {
  share: ['{who} read this and thought of us', '{who} left something on the altar', '{who} passed on a little magic'],
  reading: ['{who} opened a new chapter', '{who} turned a new page', '{who} is deep in a new one'],
  watching: ['{who} hit play on something new', '{who} is on the couch with a new one', '{who} queued up something new'],
  listening: ['{who}\u2019s soundtrack just changed', '{who} has a new one on repeat', '{who} is setting the mood']
};
export function lineKey(id) { return String(id).split(':').slice(1).join(':'); }
export function pickLine(list, key) {
  let h = 0;
  for (const c of String(key)) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return list[h % list.length];
}
const line = (kind, id, who) => pickLine(FEED_LINES[kind], lineKey(id)).replace('{who}', who);


export default {
  async scheduled(event, env, ctx) {
    resetRun();
    ctx.waitUntil(
      habitsRun(env, new Date())
        .catch(e => console.error('habits run failed', e && e.stack || e))
        .then(() => h3CommentsRun(env, new Date()))
        .catch(e => console.error('h3 comments run failed', e && e.stack || e))
        .then(() => (!isNew() && CONFIG && new Date().getUTCMinutes() === 7 ? compareSources(env, new Date()) : null))
        .catch(e => console.error('compare failed', e && e.message))
    );
  },
  async fetch() {
    return new Response('Spell Check push worker. Nothing to see here.', { status: 200 });
  }
};

// ---------- Firebase REST (values are stored as JSON strings) ----------
// Cloudflare's free plan allows 50 outside calls (subrequests) per run. A run that goes over
// crashes, and a crash before the "already sent" state is saved means the same pushes go out
// again every minute (this happened on Oct 11). Three guards keep that from recurring:
//  1. Every read is cached for the length of one run, so the same key is never fetched twice.
//  2. Every outside call is counted. Normal work stops at CALL_LIMIT, which leaves room to
//     save state; only the state save may use the reserve up to CALL_HARD.
//  3. Scheduled sends are claimed (saved as done) BEFORE they go out. See habitsRun().
let CALL_LIMIT = 46;
let CALL_HARD = 49;
const SEND_RESERVE = 2; // calls kept back from sending for the state save at the end of the run
const QUEUE_MAX = 100; // most pushes a busy minute can hold over
const QUEUE_TTL = 2 * 60 * 60 * 1000; // a queued push older than 2 hours is dropped, not sent late
let _calls = 0;
let _readCache = new Map();
let _rawCache = new Map();
let _tokenP = null;
let _setupP = null;
let _claims = null; // the coven's four claims, once all are known
let _token = null; // { v, exp }: Google's token lasts an hour, so it is kept between runs while this Worker stays warm
let _etags = {};
function resetRun() { _calls = 0; _readCache = new Map(); _rawCache = new Map(); _tokenP = null; _copyP = null; _setupP = null; _etags = {}; }
export function forgetForTests() { resetRun(); _token = null; _claims = null; CONFIG = null; MODE = 'old'; PEOPLE = TEST_PEOPLE || COVEN.slice(); GROUPS = [{ id: 'coven', people: PEOPLE }]; UID = {}; NAMES = {}; DEVICES = {}; }
export function callsUsed() { return _calls; }
function bfetch(url, opts, reserved) {
  if (_calls >= (reserved ? CALL_HARD : CALL_LIMIT)) throw new Error('subrequest budget reached (' + _calls + ' calls)');
  _calls++;
  return fetch(url, opts);
}
async function readKey(key) {
  if (_readCache.has(key)) return _readCache.get(key);
  if (isNew()) return null; // everything was read at the start of the run; the old copies are never a fallback
  const r = await bfetch(DB + key + '.json');
  if (!r.ok) throw new Error('read ' + key + ' ' + r.status);
  const v = await r.json();
  let out = null;
  if (typeof v === 'string') { try { out = JSON.parse(v); } catch (e) { out = null; } }
  _readCache.set(key, out);
  return out;
}
const parseText = v => { if (typeof v !== 'string') return v && typeof v === 'object' ? v : null; try { return JSON.parse(v); } catch (e) { return null; } };
// The signed-in paths, read and written with this Worker's own token (it is allowed past the rules).
async function authed(env, path, opts = {}, reserved) {
  const token = await getAccessToken(env);
  return bfetch(ROOT + path, { ...opts, headers: { ...(opts.headers || {}), authorization: 'Bearer ' + token } }, reserved);
}
async function readNew(env, path) {
  const r = await authed(env, path);
  if (!r.ok) throw new Error('read ' + path.replace(/[A-Za-z0-9]{20,}/g, '<uid>') + ' ' + r.status);
  return r.json();
}

// What has already been sent. It lives in recalData while the source is 'old' and at worker/<name> (closed to everyone) while it is
// 'new'. Each copy carries src, the source it was last used with. When the switch moves, in either direction, the first run
// takes over the other copy, so nothing is ever sent twice and nothing is lost.
// Every save checks that nobody else saved in between (etag): two runs that overlap can never both claim the same push.
async function stateFetch(env, name, where, opts, reserved) {
  return where === 'new' ? authed(env, 'worker/' + name + '.json', opts, reserved) : bfetch(DB + name + '.json', opts, reserved);
}
async function stateRead(env, name, where) {
  const r = await stateFetch(env, name, where, { headers: { 'X-Firebase-ETag': 'true' } });
  if (!r.ok) throw new Error('read ' + name + ' ' + r.status);
  _etags[where + name] = r.headers.get('etag');
  return parseText(await r.json());
}
async function stateWrite(env, name, where, obj, reserved) {
  const tag = _etags[where + name];
  const r = await stateFetch(env, name, where, { method: 'PUT', body: JSON.stringify(JSON.stringify(obj)), headers: { 'X-Firebase-ETag': 'true', ...(tag ? { 'if-match': tag } : {}) } }, reserved);
  if (r.status === 412) throw new Error(name + ' was saved by another run, this one stops');
  if (!r.ok) throw new Error('write ' + name + ' ' + r.status);
  _etags[where + name] = r.headers.get('etag');
}
async function loadState(env, name) {
  const here = MODE, there = here === 'new' ? 'old' : 'new';
  const st = await stateRead(env, name, here);
  if (st && (st.src || 'old') === here) return st;
  if (!st && here === 'old') return {}; // a brand new database
  const other = (await stateRead(env, name, there)) || {};
  const now = { ...other, src: here };
  await stateWrite(env, name, there, now, true); // marked first, so flipping back takes over from here again
  await stateWrite(env, name, here, now, true);
  console.log(name, 'taken over from the', there, 'copy');
  return now;
}
const saveStateAt = (env, name, obj) => stateWrite(env, name, MODE, { ...obj, src: MODE }, true);

// Once per run: which source, and who is here. A config that cannot be read keeps the last one known; with none known the
// run sits out, because guessing could send from the wrong place.
function setup(env) {
  if (!_setupP) _setupP = (async () => {
    try {
      const r = await bfetch(ROOT + 'config.json');
      if (!r.ok) throw new Error('config ' + r.status);
      const c = (await r.json()) || {};
      // The paid Cloudflare plan allows far more calls. Set the variable PAID_PLAN to 'yes' in the Worker's settings after upgrading.
      if (env.PAID_PLAN === 'yes') { CALL_LIMIT = 900; CALL_HARD = 950; } else { CALL_LIMIT = 46; CALL_HARD = 49; }
      CONFIG = { pushSource: c.pushSource === 'new' ? 'new' : 'old', oldData: c.oldData === 'closed' ? 'closed' : 'open' };
    } catch (e) { if (!CONFIG) throw e; console.error('config not read, keeping', CONFIG.pushSource, e && e.message); }
    MODE = CONFIG.pushSource;
    if (isNew()) {
      const w = await loadWorld(env);
      PEOPLE = w.people; GROUPS = w.groups; UID = w.uid; NAMES = w.names; DEVICES = w.devices;
      _readCache = w.cache;
    } else {
      PEOPLE = TEST_PEOPLE || COVEN.slice(); GROUPS = [{ id: 'coven', people: PEOPLE }];
      UID = {}; NAMES = {}; DEVICES = {};
    }
  })();
  return _setupP;
}
const KINDS = ['habits', 'log', 'prof', 'qa', 'rx', 'cur', 'shr', 'vote', 'sched', 'vibe', 'pic', 'cmt'];
// Reads everyone in a group from the signed-in paths and lays it out under the old key names, so the jobs below do not care
// where a record came from. Three reads per person (the profile photo is large and is skipped), plus the groups and the claims.
async function loadWorld(env) {
  const [rawGroups, claims] = await Promise.all([readNew(env, 'groups.json'), _claims || readNew(env, 'claims.json')]);
  if (claims && COVEN.every(n => typeof claims[n] === 'string')) _claims = claims; // a claim never changes hands, so once is enough
  const keyOfUid = {};
  for (const n of COVEN) if (typeof (claims || {})[n] === 'string') keyOfUid[claims[n]] = n;
  const at = {}, groups = [], uids = [];
  for (const [id, g] of Object.entries(rawGroups || {})) {
    const m = (g && g.members) || {};
    const list = Object.keys(m).sort((a, b) => (+(m[a] || {}).seat || 9) - (+(m[b] || {}).seat || 9));
    if (!list.length) continue;
    groups.push({ id, uids: list });
    for (const u of list) { (at[u] = at[u] || {})[id] = +(m[u] || {}).at || 0; if (!uids.includes(u)) uids.push(u); }
  }
  const keyOf = u => keyOfUid[u] || u;
  const cache = new Map(), uid = {}, names = {}, devices = {};
  const range = (a, b) => '.json?orderBy=%22%24key%22' + (a ? '&startAt=' + encodeURIComponent(JSON.stringify(a)) : '') + (b ? '&endAt=' + encodeURIComponent(JSON.stringify(b)) : '');
  await Promise.all(uids.map(async u => {
    const p = keyOf(u), base = 'users/' + u + '/';
    const [s1, s2, priv] = await Promise.all([readNew(env, base + 'shared' + range('', 'photn')), readNew(env, base + 'shared' + range('photoz', '')), readNew(env, base + 'priv.json')]);
    const S = { ...(s1 || {}), ...(s2 || {}) }, Q = priv || {};
    uid[p] = u;
    names[p] = typeof S.name === 'string' && S.name.trim() ? S.name.trim().slice(0, 40) : (COVEN.includes(p) ? p : 'A friend');
    for (const k of KINDS) cache.set('h3-' + k + '-' + p, parseText(S[k]));
    for (const k of ['habits', 'pic']) cache.set('h3-' + k + '-' + p, { ...(parseText(S[k]) || {}), ...(parseText(Q[k]) || {}) });
    const log = {};
    for (const part of [parseText(S.log), parseText(Q.log)]) for (const d in part || {}) log[d] = { ...(log[d] || {}), ...part[d] };
    cache.set('h3-log-' + p, log);
    cache.set('h3-sched-' + p, parseText(Q.sched));
    cache.set('up-' + p, parseText(S.up) || {});
    cache.set('recal-notif-prefs:' + p, parseText(Q.notif));
    const home = at[u].coven !== undefined ? 'coven' : Object.keys(at[u]).sort((a, b) => at[u][a] - at[u][b])[0];
    for (const g in at[u]) cache.set('h3-vote-' + p + '@' + g, parseText((((rawGroups[g] || {}).data || {})[u] || {}).vote));
    cache.set('h3-vote-' + p, parseText((((rawGroups[home] || {}).data || {})[u] || {}).vote));
    const push = Q.push && typeof Q.push === 'object' ? Q.push : {}, d = devices[p] = {};
    for (const k of ['web', 'ios']) { const x = parseText(push[k]); if (x && typeof x.t === 'string' && x.t) d[k] = { t: x.t, can: Array.isArray(x.can) ? x.can : [] }; }
  }));
  const people = uids.map(keyOf);
  if (CONFIG.oldData !== 'closed') { // addresses and switches saved before the app started writing the new places
    const old = people.filter(x => COVEN.includes(x));
    for (const [a, raw] of [['recal-notif-prefs:', false], ['recal-fcm-token:', true]]) {
      if (old.every(p => (raw ? devices[p].web : cache.get(a + p)))) continue; // everyone has saved the new place
      const all = await readRange(a, a + '\uf8ff');
      for (const p of old) {
        const v = all[a + p];
        if (raw) { if (!devices[p].web && typeof v === 'string' && v) devices[p].web = { t: v, can: [] }; }
        else if (!cache.get(a + p)) cache.set(a + p, parseText(v));
      }
    }
  }
  // the coven first, then by when the group started
  const out = groups.map(g => ({ id: g.id, people: g.uids.map(keyOf) }));
  const joined = Object.fromEntries(uids.map(u => [keyOf(u), at[u]]));
  out.sort((a, b) => (b.id === 'coven') - (a.id === 'coven') || Math.min(...a.people.map(p => joined[p][a.id])) - Math.min(...b.people.map(p => joined[p][b.id])));
  return { people, groups: out, uid, names, devices, cache };
}
async function readRange(a, b) {
  const r = await bfetch(DB.replace(/\/$/, '') + '.json?orderBy=%22%24key%22&startAt=' + encodeURIComponent(JSON.stringify(a)) + '&endAt=' + encodeURIComponent(JSON.stringify(b)));
  if (!r.ok) throw new Error('range ' + a + ' ' + r.status);
  return (await r.json()) || {};
}
// Where one push goes. Each goes to one place only: the iPhone app when it says it can open that kind, else the Home Screen
// app. Someone with only the iPhone app does not get a push about something that app cannot show yet.
async function addrFor(p, kind) {
  if (!isNew()) { const t = await readRaw('recal-fcm-token:' + p); return t ? { t, on: 'web' } : null; }
  const d = DEVICES[p] || {};
  if (d.ios && d.ios.can.includes(pushKind(kind))) return { t: d.ios.t, on: 'ios' };
  return d.web ? { t: d.web.t, on: 'web' } : null;
}
// Google says an address no longer exists: forget it. Returns the other app's address, if there is one, so the push still lands.
async function forgetAddress(env, p, addr) {
  if (!isNew() || !UID[p]) return null;
  const d = DEVICES[p] || {};
  if (d[addr.on] && d[addr.on].t === addr.t) delete d[addr.on];
  try {
    const path = 'users/' + UID[p] + '/priv/push/' + addr.on + '.json'; // only if the phone has not saved a new one meanwhile
    const r = await authed(env, path, { headers: { 'X-Firebase-ETag': 'true' } }), saved = parseText(await r.json());
    if (saved && saved.t === addr.t) await authed(env, path, { method: 'DELETE', headers: { 'if-match': r.headers.get('etag') } });
    console.log('forgot a dead', addr.on, 'address for', p);
  } catch (e) { console.error('could not forget a dead address', e && e.message); }
  return addr.on === 'ios' && d.web ? { t: d.web.t, on: 'web' } : null;
}
async function sendTo(env, token, p, addr, msg) {
  try { await sendPush(env, token, addr, msg); } catch (e) {
    if (!/UNREGISTERED|fcm 404/.test(String(e && e.message))) throw e;
    const next = await forgetAddress(env, p, addr);
    if (!next) throw e;
    await sendPush(env, token, next, msg);
  }
}

// The hourly comparison while the source is still 'old': how many entries each person has in one place and not the other.
// Counts and a few record ids only, saved at worker/compare. "lost" is what the new source would be missing.
export async function compareSources(env, now) {
  const w = await loadWorld(env);
  const out = { at: now.toISOString(), people: w.people.length, lost: 0, extra: 0, by: {} };
  const flat = (kind, v) => {
    const m = new Map();
    if (kind === 'log') { for (const d in v || {}) for (const h in v[d] || {}) if (v[d][h]) m.set(d + '|' + h, JSON.stringify(v[d][h])); }
    else if (Array.isArray(v)) v.forEach(x => m.set(String((x && x.id) || JSON.stringify(x)), JSON.stringify(x)));
    else for (const k in v || {}) m.set(k, JSON.stringify(v[k]));
    return m;
  };
  for (const p of COVEN) for (const kind of ['habits', 'log', 'qa', 'rx', 'cur', 'shr', 'vote', 'vibe', 'cmt', 'pic', 'sched']) {
    const a = flat(kind, await readKey('h3-' + kind + '-' + p)), b = flat(kind, w.cache.get('h3-' + kind + '-' + p));
    const lost = [...a].filter(([k, v]) => b.get(k) !== v).map(x => x[0]), extra = [...b].filter(([k]) => !a.has(k)).map(x => x[0]);
    if (!lost.length && !extra.length) continue;
    out.lost += lost.length; out.extra += extra.length;
    out.by[p + ' ' + kind] = { lost: lost.length, extra: extra.length, ids: lost.concat(extra).slice(0, 6) };
  }
  out.devices = Object.fromEntries(Object.entries(w.devices).map(([p, d]) => [p, Object.keys(d).join(' ') || 'none']));
  await authed(env, 'worker/compare.json', { method: 'PUT', body: JSON.stringify(out) }, true);
  console.log('compare: lost', out.lost, 'extra', out.extra);
  return out;
}
async function readRaw(key) {
  if (_rawCache.has(key)) return _rawCache.get(key);
  if (isNew()) return null;
  const r = await bfetch(DB + key + '.json');
  let out = null;
  if (r.ok) { const v = await r.json(); out = typeof v === 'string' ? v : null; }
  _rawCache.set(key, out);
  return out;
}

function joinNames(a) {
  if (a.length <= 1) return a.join('');
  return a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
}
function uniq(a) { return Array.from(new Set(a)); }


// Runs one part of the Worker so a failure in it is logged and skipped instead of taking down the
// whole run (and with it the state save).
async function guard(name, fn) {
  try { await fn(); } catch (e) { console.error(name + ' failed', e && e.message); }
}

// ---------- new habit tracker pushes (index.html, data under recalData/h3-*) ----------
// Own state key (h3-push-state). Scheduled sends are claimed (saved as done) BEFORE they go out.
// Every scheduled push goes at HER local time (the time zone her phone saves in h3-sched-<Person>, Pacific until then),
// on her local date (Nina, Dec 12, 2026). Done records: st.dn[job][person] = her date.
//   h3sky     8am to 11:59am on her sky days (New and Full Moons, the app's SKY_DAYS, every Wednesday).
//   h3morning 8am to 11:59am (9am on her sky days, so the two never land together): one approved line
//             per person (see weekPlan). A and J lines only when a habit is open today. After two days with nothing
//             done, the comeback line goes out instead.
//   h3brew    noon to 9:59pm: today's brew question, skipped once she has answered.
//   h3nudge   7pm to 9:59pm: a habit due today is not done. When one of those habits has a streak of 3 or
//             more, the streak line goes out instead of the nudge.
//   h3vote    Sunday 6pm to 9:59pm: next week's coven habit vote is still open for her.
//   h3result  Monday 8am to 11:59am: the coven habit for this week, if anyone voted.
//   h3recap   Sunday 5pm to 9:59pm: the week's recap for the coven (regular, perfect or quiet week).
//   social    every run: friend showed up, all four showed up, milestones, reactions, brew answers, shared reads,
//             Currently, new group habits.
// All wording lives in push-copy.json. The brew question and the sky headline come from the app itself
// (h3-sched-<Person>, written by index.html), so the Worker never holds its own copy of them.
const H3_STATE_KEY = 'h3-push-state';
const IN_HOLD = 60 * 60000; // how long "is in" pushes are held and joined for someone with more than three friends
export const H3_JOBS_ON = { vote: true, result: true };
export const H3_VOTE_NAMES = { phone: 'Phone-free hour', walk: '10 minute walk outside', tidy: 'Tidy 10 minutes', water: 'Drink a full glass first thing' };
export const SEASON_START = '2026-11-05'; // must match index.html
// ---------- push copy lives in the repo (push-copy.json), not in this file ----------
// Approved wording is fetched from GitHub Pages once per run, so a wording change is a pull request and
// never a Cloudflare paste. It counts as one outside call. If the fetch fails or a line is invalid, the
// small built-in set below is used so a push is never lost. The database is not used for copy because
// its rules allow public writes.
export const COPY_URL = 'https://ninaprojects.github.io/spellcheck/push-copy.json';
export const H3_FALLBACK = {
  A: [{ id: 'A1', title: 'Rise and tap ✦', body: 'Today’s habits. The effort? Tiny. The cheering section? ENORMOUS.' }, { id: 'A2', title: 'Good morning, {name} ✦', body: 'Today’s habits are ready when you are.' }],
  J: [{ id: 'J5', title: 'A way with words ✦', body: 'Putting what you feel into sentences is a real skill, and we love watching you use it, {name}.' }],
  C: [{ id: 'C6', title: 'Daily highlight ✦', body: 'Choose one moment to look forward to and say it out loud. A reason to smile, already booked.' }],
  E: [{ id: 'E2', title: 'Tap before the credits ✦', body: 'Whatever is still open from today is waiting, and the day deserves a proper finale, {name}.' }],
  BT: [{ id: 'BT1', title: 'The coven wants to know ✦', body: '{q}' }],
  V: [{ id: 'V1', title: 'Last call to vote ✦', body: 'Next week\'s coven habit is still open. Pick one before the night is over, or we run it back.' }],
  R: [{ id: 'R1', title: 'The people have spoken ✦', body: '{habit} it is. Everyone is in, whether they know it yet or not.' }],
  B: [{ id: 'B14', title: 'Psst, gossip for you ✦', body: '{sky}' }],
  IN: [{ id: 'IN8', title: '{who} is in ✦', body: '{who} did {habit}. Girl get yours.' }],
  INP: [{ id: 'INP8', title: '{who} is in ✦', body: '{who} got it done behind closed doors. We\'re not asking. We\'re clapping.' }],
  INM: [{ id: 'INM1', title: 'It\'s getting crowded ✦', body: '{list} showed up. There\'s a spot right in the middle for you.' }],
  SP: [{ id: 'SP6', title: 'Witching hour, but cute ✦', body: '{event} today. One small spell, zero chanting required.' }],
  ALL: [{ id: 'ALL1', title: 'All four showed up ✦', body: 'Everyone did something today. The coven is undefeated.' }],
  RX: [{ id: 'RXh1', title: '{who}\'s heart is swelling ♡', body: 'On your {post}. We\'d ask you to stay humble, but we\'ve met you.', tags: ['heart'] },
    { id: 'RXs1', title: '{who} is spellbound ✦', body: 'On your {post}. A bow is customary. Several bows are encouraged.', tags: ['spell'] },
    { id: 'RXm1', title: '{who} sent you calm tides ☾', body: 'On your {post}. Unclench your shoulders, the coven\'s got this.', tags: ['moon'] }],
  QA: [{ id: 'QA1', title: '{who} spilled ✦', body: '{answer}' }],
  SR: [{ id: 'SR1', title: '{who} read this and thought of us ✦', body: '{label}' }],
  CU: [{ id: 'CUr1', title: '{who} opened a new chapter ✦', body: '{value}', tags: ['reading'] }, { id: 'CUw1', title: '{who} hit play on something new ✦', body: '{value}', tags: ['watching'] }, { id: 'CUl1', title: '{who}\'s soundtrack just changed ✦', body: '{value}', tags: ['listening'] }],
  GH: [{ id: 'GH1', title: 'New club just dropped ✦', body: '{who} started {habit}. Peer pressure, but make it healthy.' }],
  CM: [{ id: 'CM7_1', title: 'Milestone alert ✦', body: '{who} hit 7 days on {habit}. Nobody panic.', tags: ['d7'] }, { id: 'CM14_1', title: 'Milestone alert ✦', body: 'Two weeks of {habit} for {who}. The rest of us are taking notes.', tags: ['d14'] }, { id: 'CM30_1', title: 'Milestone alert ✦', body: '{who} just hit 30 days on {habit}. We are not worthy.', tags: ['d30'] }],
  MP: [{ id: 'MP7a', title: 'Seven days of {habit} ✦', body: 'A whole week. The coven is losing it.', tags: ['d7'] }, { id: 'MP14a', title: 'Two weeks of {habit} ✦', body: 'Fourteen days straight. Honestly, ENERGY.', tags: ['d14'] }, { id: 'MP30a', title: 'Thirty days of {habit} ✦', body: 'A full month. Iconic behavior, truly.', tags: ['d30'] }],
  ST: [{ id: 'ST1', title: 'Your streak is glowing ✦', body: '{n} days and counting. One small thing makes it {n1}.' }],
  RC: [{ id: 'RCa1', title: 'The week, in receipts ✦', body: 'All four of us showed up {days} days this week. {brews} brew answers and {rx} reactions later, we are thriving.', tags: ['regular'] },
    { id: 'RCb1', title: 'A perfect week ✦', body: 'All four of us showed up all seven days. Come admire us, we\'ll wait.', tags: ['perfect'] },
    { id: 'RCc2', title: 'Rest era ✦', body: 'We took it easy this week, and that counts. New week tomorrow, same coven.', tags: ['quiet'] }],
  CB: [{ id: 'CB1', title: 'Welcome back ✦', body: 'The coven kept your seat warm. One small thing and you are back.' }],
  TG: [{ id: 'TG2', title: 'You\'ve been summoned ✦', body: '{who} tagged you in {where}. Go see for yourself.' }],
  VB: [{ id: 'VB1', title: 'Fresh tea on {who} ✦', body: 'She is {vibe}. Go be nosy.' }, { id: 'VB2', title: '{who}\'s aura just shifted ✦', body: 'She is now {vibe}. We felt it.' }, { id: 'VB3', title: 'Check on your girl ✦', body: '{who} is {vibe}.' }, { id: 'VB4', title: '{who} is… ✦', body: '…{vibe}.' }, { id: 'VB5', title: '{who} couldn\'t keep it in ✦', body: 'She is {vibe}.' }, { id: 'VB6', title: 'The coven has been informed ✦', body: '{who} is {vibe}.' }],
  VY: [{ id: 'VY-1', title: 'You and {who} are twinning ✦', body: 'Same brain, two hotties.' }, { id: 'VY-2', title: '{who} stole your vibe ✦', body: 'Not one original thought between you.' }],
  VA: [{ id: 'VA-1', title: '{who} and {twin} are twinning ✦', body: 'Same brain, two hotties.' }, { id: 'VA-2', title: '{who} and {twin} share a brain ✦', body: 'Not one original thought between them.' }],
  V3: [{ id: 'V3-1', title: 'Three\'s company ✦', body: '{who} pulled up a chair.' }, { id: 'V3-2', title: 'Table for three ✦', body: '{who} heard there was a thing and let herself in.' }],
  V4: [{ id: 'V4-1', title: 'Four\'s a coven ✦', body: '{who} completed the square.' }, { id: 'V4-2', title: 'Table for four ✦', body: '{who} pulled up a fourth chair.' }],
  V5: [{ id: 'V5-1', title: 'Welcome to the hive mind ✦', body: '{who} pulled up a chair.' }, { id: 'V5-2', title: '{who} makes {n} ✦', body: '{who} heard there was a thing and let herself in.' }]
};
// Groups where a line must match its own tag (a reaction, a field, a milestone). If the copy file loses every line
// for one tag, the built-in lines for that tag fill in.
const TAGGED = { RC: ['regular', 'perfect', 'quiet'], RX: ['heart', 'spell', 'moon'], CU: ['reading', 'watching', 'listening'], CM: ['d7', 'd14', 'd30'], MP: ['d7', 'd14', 'd30'] };
const okTitle = t => typeof t === 'string' && t.length > 0 && t.length <= 40 && /[✦♡☾]$/.test(t);
// Keeps only well-formed lines: a short id, titles ending in the star (or a reaction symbol), bodies under 130
// characters, no links, no em or en dashes. Anything else is dropped. A group left empty falls back to the built-in lines.
export function cleanCopy(raw, fallback = H3_FALLBACK) {
  const out = {};
  for (const g of Object.keys(fallback)) {
    const list = raw && Array.isArray(raw[g]) ? raw[g] : [];
    const ok = list.filter(l => {
      if (!l || typeof l.id !== 'string' || !/^[A-Za-z0-9_-]{1,16}$/.test(l.id)) return false;
      const titles = Array.isArray(l.titles) && l.titles.length ? l.titles : [l.title];
      if (!titles.every(okTitle)) return false;
      if (typeof l.body !== 'string' || !l.body.length || l.body.length > 130) return false;
      const all = titles.join(' ') + ' ' + l.body;
      return !/https?:|www\./i.test(all) && !/[–—]/.test(all);
    });
    const seen = new Set();
    out[g] = ok.filter(l => !seen.has(l.id) && seen.add(l.id)).map(l => {
      const o = { id: l.id, titles: Array.isArray(l.titles) && l.titles.length ? l.titles.slice() : [l.title], title: Array.isArray(l.titles) && l.titles.length ? l.titles[0] : l.title, body: l.body };
      if (Array.isArray(l.tags)) o.tags = l.tags.filter(t => typeof t === 'string' && /^[a-z0-9]{1,16}$/.test(t)).slice(0, 4);
      if (typeof l.set === 'string' && /^[a-z0-9]{1,16}$/.test(l.set)) o.set = l.set;
      if (Number.isInteger(l.rare) && l.rare >= 2 && l.rare <= 50) o.rare = l.rare;
      if (typeof l.only === 'string' && /^[a-z]{2,16}$/.test(l.only)) o.only = l.only;
      return o;
    });
    if (!out[g].length) out[g] = cleanCopy.norm(fallback[g]);
    for (const tag of (TAGGED[g] || [])) if (!out[g].some(l => (l.tags || []).includes(tag))) out[g] = out[g].concat(cleanCopy.norm(fallback[g].filter(l => (l.tags || []).includes(tag))));
  }
  return out;
}
// Lines that say she, her or girl about the friend were written for the coven. About anyone else, only the neutral ones are used.
const neutral = pool => { const ok = pool.filter(l => !/\b(she|her|hers|herself|girl)\b/i.test((l.titles || [l.title]).join(' ') + ' ' + (l.body || l.id))); return ok.length ? ok : pool; };
const about = (p, pool) => (COVEN.includes(p) ? pool : neutral(pool));
cleanCopy.norm = list => list.map(l => ({ ...l, titles: l.titles || [l.title] }));
let _copyP = null;
async function loadCopy() {
  if (!_copyP) _copyP = (async () => {
    try {
      const r = await bfetch(COPY_URL, { cf: { cacheTtl: 300 } });
      if (!r.ok) throw new Error('copy ' + r.status);
      return cleanCopy(await r.json());
    } catch (e) { console.error('push copy not loaded, using the built-in lines:', e && e.message); return cleanCopy({}); }
  })();
  return _copyP;
}
// Picks a line that was not used among the last (pool size minus 1) sends to this person, so a line only comes back
// after the whole pool has been used. Stable for the same person, day and group. Lines that share a set with a line
// sent in the last 28 days are passed over while anything else is available (best effort when the pool is small).
// A line marked rare: N is only picked about 1 in N times.
export function pickFresh(pool, recent, seed, setLast, date) {
  const rareRoll = h3Hash(seed + 'r');
  let base = pool.filter(l => !l.rare || rareRoll % l.rare === 0);
  if (pool.some(l => l.rare) && base.some(l => l.rare)) base = base.filter(l => l.rare); // the rare one won the roll
  if (!base.length) base = pool;
  const skip = new Set((recent || []).slice(-(base.length - 1)));
  let list = base.filter(l => !skip.has(l.id));
  if (!list.length) list = base;
  if (setLast && date) {
    const clear = list.filter(l => !l.set || !setLast[l.set] || h3DaysBetween(setLast[l.set], date) >= 28);
    if (clear.length) list = clear;
    else { const age = l => (l.set && setLast[l.set]) ? h3DaysBetween(setLast[l.set], date) : 999; const best = Math.max(...list.map(age)); list = list.filter(l => age(l) === best); }
  }
  return list[h3Hash(seed) % list.length];
}
export function h3Fill(line, vars, seed) {
  const titles = line.titles || [line.title];
  const t = titles[h3Hash((seed || '') + 't') % titles.length];
  const f = s => s.replace(/\{(\w+)\}/g, (m, k) => vars[k] != null ? String(vars[k]) : m);
  return { title: f(t), body: f(line.body) };
}
// Morning pushes: a shuffled mix, different for each person. Each week (Monday to Sunday) every person gets 2 ritual days (C),
// plus 2 journaling days (J) if she tracks the Journal habit. The days are picked by a seeded shuffle, so they are stable for a person
// and a week but differ between people, and the same kind never lands on back-to-back days (a ritual next to a journaling day can happen for people who journal). Every other day
// is a habits line (A). A and J lines are skipped when nothing is open today.
// A stronger string hash than h3Hash (which must match the app), so shuffles do not follow the last character.
function h3Mix(str) { let h = 2166136261; for (const c of String(str)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13; h = Math.imul(h, 3266489909); h ^= h >>> 16; return h >>> 0; }
export function weekPlan(weekStart, person, hasJournal) {
  const kinds = hasJournal ? ['C', 'J', 'C', 'J'] : ['C', 'C'];
  let best = null, bestScore = Infinity;
  for (let attempt = 0; attempt < 40; attempt++) {
    const days = [0, 1, 2, 3, 4, 5, 6].map(d => [h3Mix(d + ':' + attempt + weekStart + person), d]).sort((x, y) => x[0] - y[0]).slice(0, kinds.length).map(x => x[1]).sort((x, y) => x - y);
    const ks = kinds.map((k, i) => [h3Mix(i + 'k' + attempt + weekStart + person), k]).sort((x, y) => x[0] - y[0]).map(x => x[1]);
    let score = 0; // same kind on back-to-back days is worst, any special days back to back is next
    for (let i = 1; i < days.length; i++) if (days[i] - days[i - 1] === 1) score += ks[i] === ks[i - 1] ? 10 : 1;
    if (score < bestScore) { bestScore = score; best = { days, ks }; }
    if (score === 0) break;
  }
  const plan = {};
  best.days.forEach((d, i) => { plan[d] = best.ks[i]; });
  return plan;
}
export function morningKind(date, person, hasJournal) {
  const wd = h3Wd(date);
  return weekPlan(h3Add(date, -wd), person, hasJournal)[wd] || 'A';
}
const isJournal = h => !!h && (h.preset === 'journal' || /journal/i.test(String(h.name || '')));
// Habit tags used by the ritual lines. A habit counts by its preset id, or by its name for custom habits.
const H3_TAG_RE = { move: /move|workout|exercise|run|walk|gym|yoga|lift/i, stretch: /stretch|mobility/i, outside: /outside|outdoor|sun|nature|walk/i,
  call: /call|phone a|friend/i, ootd: /ootd|outfit/i, cook: /cook|meal prep/i, tidy: /tidy|clean|declutter/i, meditate: /meditat|breath/i,
  journal: /journal/i, sleep: /sleep|bed\b|bedtime/i, noscroll: /scroll|phone/i, show: /morning show/i };
export function habitTags(habits) {
  const t = new Set();
  for (const h of habits) {
    if (h.preset && H3_TAG_RE[h.preset]) t.add(h.preset);
    for (const k of Object.keys(H3_TAG_RE)) if (H3_TAG_RE[k].test(String(h.name || ''))) t.add(k);
  }
  return t;
}
// About 2 of every 3 ritual lines match a habit she tracks (when she has a match). No line repeats within her last 8 rituals
// (about 4 weeks), unless the pool runs out. A line marked only: <tag> goes only to people who track that habit.
export function pickRitual(pool, recent, seed, tags) {
  pool = pool.filter(l => !l.only || tags.has(l.only));
  const skip = new Set((recent || []).slice(-Math.min(8, pool.length - 1)));
  const fresh = pool.filter(l => !skip.has(l.id));
  const base = fresh.length ? fresh : pool;
  const match = base.filter(l => (l.tags || []).some(t => tags.has(t)));
  const other = base.filter(l => !match.includes(l));
  const wantMatch = h3Hash(seed + 't') % 3 !== 0;
  const list = wantMatch && match.length ? match : (other.length ? other : base);
  return list[h3Hash(seed) % list.length];
}
const PT = 'America/Los_Angeles';
// A time zone saved by a phone, if it is one Intl knows (anything else falls back to Pacific).
function validZone(z) { if (typeof z !== 'string' || !z || z.length > 64) return null; try { zoneClock(z); return z; } catch (e) { return null; } }
// Making a formatter is slow, so there is one per time zone, kept between runs while this Worker stays warm.
const _clocks = new Map();
function zoneClock(tz) {
  if (!_clocks.has(tz)) _clocks.set(tz, new Intl.DateTimeFormat('en-US', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', hourCycle: 'h23', weekday: 'short' }));
  return _clocks.get(tz);
}
export function zoneNow(now, tz) {
  const x = Object.fromEntries(zoneClock(tz).formatToParts(now).map(p => [p.type, p.value]));
  return { tz, date: x.year + '-' + x.month + '-' + x.day, hour: Number(x.hour), dow: x.weekday };
}
function h3Date(now) { return zoneNow(now, PT).date; }
function h3Add(k, n) { const d = new Date(k + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }
function h3Wd(k) { return (new Date(k + 'T12:00:00Z').getUTCDay() + 6) % 7; } // Monday is 0
function h3DaysBetween(a, b) { return Math.round((Date.parse(b + 'T12:00:00Z') - Date.parse(a + 'T12:00:00Z')) / 86400000); }
function h3Hash(s) { let h = 0; for (const c of String(s)) { h = (h * 31 + c.charCodeAt(0)) | 0; } return Math.abs(h); } // same as the app
function h3Pick(arr, seed) { return arr[h3Hash(seed) % arr.length]; } // same as the app's pick()
function h3Val(log, k, id) { return (log[k] && log[k][id]) || 0; }
function h3Done(h, log, k) { const v = h3Val(log, k, h.id); return h.type === 'number' ? v >= (h.target || 1) : v >= 1; }
const h3Counts = (h, k) => !!(h.days && h.days[h3Wd(k)]);
export function h3Due(h, log, date) {
  if (!h || h.archived) return false;
  if (h.paused && h.pausedAt && date >= h.pausedAt) return false;
  if (h3Done(h, log, date)) return false;
  const wd = h3Wd(date);
  if (h.perWeek) {
    const ws = h3Add(date, -wd);
    let c = 0;
    for (let i = 0; i <= wd; i++) if (h3Done(h, log, h3Add(ws, i))) c++;
    if (c >= h.perWeek) return false;
    return (h.perWeek - c) >= (7 - wd); // only nag when every remaining day is needed
  }
  return !!(h.days && h.days[wd]);
}
// Daily streak ending on day k, the same count as the app's streakAt() for daily habits.
export function h3StreakAt(h, log, k) {
  let n = 0, x = k, g = 0;
  while (g++ < 800) {
    if (h.createdDay && x < h.createdDay) break;
    if (!h3Counts(h, x)) { x = h3Add(x, -1); continue; }
    if (h3Done(h, log, x)) n++; else break;
    x = h3Add(x, -1);
  }
  return n;
}
export function h3Winner(votes, weekKey) {
  const t = {};
  for (const v of Object.values(votes)) t[v] = (t[v] || 0) + 1;
  const ids = Object.keys(t);
  if (!ids.length) return null;
  const max = Math.max(...ids.map(i => t[i]));
  const tied = ids.filter(i => t[i] === max).sort();
  return tied[h3Hash(weekKey) % tied.length];
}
// The coven habit running in a week: last week's winner, else the one before, else the first option (same as the app).
function h3CovenHabit(votesBy, wk, people = PEOPLE) {
  for (let w = wk, g = 0; g < 60; g++, w = h3Add(w, -7)) {
    const v = {}; for (const p of people) { const x = (votesBy[p] || {})[w]; if (x) v[p] = x; }
    const win = h3Winner(v, w); if (win) return win;
    if (w <= h3Add(SEASON_START, -h3Wd(SEASON_START))) break;
  }
  return 'phone';
}
// What a person finished today that the coven can see: a shared habit, the coven habit or the moon spell. Private habits never count.
export function h3Showed(habits, log, k, votesBy, people = PEOPLE) { const s = h3First(habits, log, k, votesBy, people); return s && s.name; }
function h3First(habits, log, k, votesBy, people = PEOPLE) {
  const l = log[k] || {};
  for (const h of habits) if (h.shared && !h.archived && h3Done(h, log, k)) return { name: h.name, hid: h.id };
  let out = null;
  for (const id of Object.keys(l)) {
    if (!l[id]) continue;
    if (id.startsWith('_coven_')) { // _coven_<week>, or _coven_<week>:<group> for any other group
      const [wk, gid = 'coven'] = id.slice(7).split(':'), g = GROUPS.find(x => x.id === gid);
      const votes = (votesBy['@'] || {})[gid] || votesBy, name = H3_VOTE_NAMES[h3CovenHabit(votes, wk, g ? g.people : people)] || 'the coven habit';
      if (!out) out = { name, coven: {} };
      out.coven[gid] = name; // who may hear it: only the people of that group
      continue;
    }
    if (out) continue;
    if (id.startsWith('_spell_')) return { name: 'the moon spell', spell: true };
  }
  return out;
}
// Any tick counts as showing up, a private one too (Nina, Dec 18, 2026; on with the new source). Friends learn that something was
// done, never what. all is every habit, archived ones included, because a tick made before archiving still counts.
export function h3Any(all, log, k) {
  const l = log[k] || {};
  return Object.keys(l).some(id => { if (!l[id]) return false; if (id.startsWith('_')) return true; const h = all.find(x => x && x.id === id); return !!h && h3Done(h, log, k); });
}
// Friends cannot read private ticks, so this Worker keeps users/<uid>/shared/up: the last two weeks' days with any tick, as
// {day: 1}. The apps draw the gold ring from it. Written only when it changes.
async function writeShowedUp(env, local) {
  for (const p of PEOPLE) {
    const log = (await readKey('h3-log-' + p)) || {}, all = Object.values((await readKey('h3-habits-' + p)) || {}), up = {};
    const from = h3Add(local[p].date, -13);
    for (const k of Object.keys(log).sort()) if (k >= from && h3Any(all, log, k)) up[k] = 1;
    if (JSON.stringify(up) === JSON.stringify((await readKey('up-' + p)) || {})) continue;
    if (_calls + 2 > CALL_LIMIT) return; // the next minute has room
    await authed(env, 'users/' + UID[p] + '/shared/up.json', { method: 'PUT', body: JSON.stringify(JSON.stringify(up)) });
  }
}
function anyDone(log, k) { const l = log[k] || {}; return Object.keys(l).some(id => !!l[id]); }

// Sunday recap numbers for the week ending on date (Monday to Sunday): days all four showed up (shared habits, the
// coven habit or the moon spell, never private habits), brew answers, and reactions on that week's posts (reactions
// carry no time, so they are counted by the date of the post they are on).
export async function h3RecapStats(date, people = PEOPLE) {
  const ws = h3Add(date, -h3Wd(date));
  const days7 = [0, 1, 2, 3, 4, 5, 6].map(i => h3Add(ws, i));
  const habitsAll = {}, habitsBy = {}, logBy = {}, votesBy = {}, qaBy = {}, rxBy = {};
  for (const p of people) {
    habitsAll[p] = Object.values((await readKey('h3-habits-' + p)) || {}).filter(Boolean);
    habitsBy[p] = habitsAll[p].filter(h => !h.archived);
    logBy[p] = (await readKey('h3-log-' + p)) || {};
    votesBy[p] = (await readKey('h3-vote-' + p)) || {};
    qaBy[p] = (await readKey('h3-qa-' + p)) || {};
    rxBy[p] = (await readKey('h3-rx-' + p)) || {};
  }
  const days = days7.filter(k => people.every(p => h3Showed(habitsBy[p], logBy[p], k, votesBy, people) || (isNew() && h3Any(habitsAll[p], logBy[p], k)))).length;
  const brews = people.reduce((n, p) => n + days7.filter(k => qaBy[p][k]).length, 0);
  const inWeek = id => {
    const s = String(id), parts = s.split(':');
    if (['f', 'cur'].includes(parts[0]) && !people.includes(parts[1])) return false; // a post from another group
    let k = '';
    if (parts[0] === 'f') k = parts[3] || '';
    else if (parts[0] === 'qa') k = parts[1] || '';
    else if (parts[0] === 'sp') { if (!people.some(p => s.startsWith('sp:' + p))) return false; k = s.slice(-10); }
    else if (parts[0] === 'cur') k = h3Date(new Date(parts.slice(2).join(':')));
    return k >= days7[0] && k <= days7[6];
  };
  let rx = 0;
  for (const p of people) for (const [post, ks] of Object.entries(rxBy[p] || {})) if (inWeek(post)) for (const [k, on] of Object.entries(ks || {})) if (on && RX_GLYPH[k]) rx++;
  return { days, brews, rx };
}

// Reads every h3 record in two calls (the photos and avatars are skipped: they are big and never needed here) and
// fills the per-run cache, so the jobs below never read inside a per-person loop. Returns false if it failed, and the
// social job then sits the run out rather than spending the call budget on single reads.
async function prefetchH3() {
  try {
    for (const [a, b] of [['h3-', 'h3-pha'], ['h3-pr', 'h3-~']]) {
      const url = DB.replace(/\/$/, '') + '.json?orderBy=%22%24key%22&startAt=' + encodeURIComponent(JSON.stringify(a)) + '&endAt=' + encodeURIComponent(JSON.stringify(b));
      const r = await bfetch(url);
      if (!r.ok) throw new Error('prefetch ' + r.status);
      const all = (await r.json()) || {};
      for (const [k, v] of Object.entries(all)) {
        let out = null;
        if (typeof v === 'string') { try { out = JSON.parse(v); } catch (e) { out = null; } }
        _readCache.set(k, out);
      }
    }
    // Two shared keys that are read per person: notification switches (JSON) and phone addresses (plain strings).
    // One range read each, whatever the number of people (two groups, Dec 2026).
    for (const [a, raw] of [['recal-notif-prefs:', false], ['recal-fcm-token:', true]]) {
      const url = DB.replace(/\/$/, '') + '.json?orderBy=%22%24key%22&startAt=' + encodeURIComponent(JSON.stringify(a)) + '&endAt=' + encodeURIComponent(JSON.stringify(a + '\uf8ff'));
      const r = await bfetch(url);
      if (!r.ok) throw new Error('prefetch ' + a + ' ' + r.status);
      const all = (await r.json()) || {};
      for (const p of PEOPLE) {
        const v = all[a + p];
        if (raw) _rawCache.set(a + p, typeof v === 'string' ? v : null);
        else { let out = null; if (typeof v === 'string') { try { out = JSON.parse(v); } catch (e) { out = null; } } _readCache.set(a + p, out); }
      }
    }
    for (const p of PEOPLE) for (const kind of ['habits', 'log', 'prof', 'qa', 'rx', 'cur', 'shr', 'vote', 'sched', 'vibe']) if (!_readCache.has('h3-' + kind + '-' + p)) _readCache.set('h3-' + kind + '-' + p, null);
    return true;
  } catch (e) { console.error('h3 prefetch failed', e && e.message); return false; }
}

// Who a Tea post belongs to, and what to call it in a reaction push. Ids are the app's feed ids (buildFeed).
export function h3PostInfo(id, habitsBy) {
  const s = String(id), parts = s.split(':');
  const own = p => PEOPLE.includes(p) ? p : null;
  if (parts[0] === 'f') { const p = own(parts[1]); const h = p && (habitsBy[p] || {})[parts[2]]; return p ? { owner: p, noun: h && h.name ? h.name : 'habit' } : null; }
  if (parts[0] === 'sh') return own(parts[1]) ? { owner: parts[1], noun: 'shared read' } : null;
  if (parts[0] === 'pic') return own(parts[1]) ? { owner: parts[1], noun: 'photo' } : null;
  if (parts[0] === 'cur') return own(parts[1]) ? { owner: parts[1], noun: 'Currently update' } : null;
  if (parts[0] === 'vb') return own(parts[1]) ? { owner: parts[1], noun: 'vibe' } : null;
  if (parts[0] === 'sp') { const p = PEOPLE.find(x => s.startsWith('sp:' + x)); return p ? { owner: p, noun: 'moon spell' } : null; }
  return null; // the brew, the vote and group habits have no single owner
}
const VIBE_HOLD = 2 * 60 * 1000;
const NUM_WORD = { 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight' };
const RX_GLYPH = { heart: '♡', spell: '✦', moon: '☾' };


export async function habitsRun(env, now, opts = {}) {
  if (opts.fresh) resetRun(); // tests only. In production scheduled() resets the counter once per run.
  const date = h3Date(now);
  const sent = [];
  try { await setup(env); } catch (e) { console.error('setup failed, sending nothing:', e && e.message); return { sent }; }
  const fetched = isNew() || await prefetchH3();
  let st;
  try { st = await loadState(env, H3_STATE_KEY); } catch (e) { console.error('h3 state read failed, sending nothing:', e && e.message); return { sent }; }
  st.sched = st.sched || {};
  let changed = false;
  let token = null;
  const prefsOf = async p => Object.assign({ activity: true, nudge: true, morning: true }, (await readKey('recal-notif-prefs:' + p)) || {});
  const habitsOf = async p => Object.values((await readKey('h3-habits-' + p)) || {}).filter(h => h && !h.archived);
  const logOf = async p => (await readKey('h3-log-' + p)) || {};
  const schedOf = async p => (await readKey('h3-sched-' + p)) || {};
  // A push that does not fit in this run's call budget waits for the next run instead of being dropped
  // (two groups, Dec 2026). Queued pushes were already claimed, so they are sent once, a minute or so late.
  const queueLater = (items) => {
    st.queue = (Array.isArray(st.queue) ? st.queue : []).concat(items.map(({ person, msg, job }) => ({ person, msg, job, at: now.getTime() }))).slice(-QUEUE_MAX);
    changed = true;
    console.log('h3: busy minute, queued', items.length, 'pushes for the next run');
  };
  const send = async (list) => { // list of {person, msg, tok}
    for (let i = 0; i < list.length; i++) {
      const { person, msg, job } = list[i];
      const tok = list[i].tok;
      if (_calls + (token ? 1 : 2) > CALL_LIMIT - SEND_RESERVE) { queueLater(list.slice(i)); break; }
      try {
        if (!token) token = await getAccessToken(env);
        await sendTo(env, token, person, tok, { ...msg, k: msg.k || job });
        sent.push({ owner: person, job, ...msg });
        logSend(person, job, true);
        tallySent(st, date, person, msg.k || job);
      } catch (e) { console.error(job, 'send failed for', person, e && e.message); logSend(person, job, false, e && e.message); }
    }
  };
  // Last send result per person, kept in the state this run already saves (no extra calls). A failed FCM send used to
  // leave only a Cloudflare log line. Read it at h3-push-state > sendLog.
  const logSend = (person, job, ok, err) => {
    st.sendLog = st.sendLog || {};
    st.sendLog[person] = Object.assign({ at: new Date().toISOString(), job, ok }, ok ? {} : { err: String(err || '').slice(0, 160) });
    changed = true;
  };
  const saveState = async () => { await saveStateAt(env, H3_STATE_KEY, st); changed = false; };
  const setLastOf = p => { st.setLast = st.setLast || {}; return st.setLast[p] = st.setLast[p] || {}; };

  // Pushes queued by a busy run go first. Too old (QUEUE_TTL) and they are dropped, not sent hours late.
  // The queue is cleared and saved BEFORE sending, so a crash can never send them twice.
  if (Array.isArray(st.queue) && st.queue.length) await guard('h3queue', async () => {
    const q = st.queue;
    const list = [];
    for (const x of q) {
      if (!x || now.getTime() - (+x.at || 0) > QUEUE_TTL) continue;
      const tok = await addrFor(x.person, (x.msg && x.msg.k) || x.job);
      if (tok) list.push({ person: x.person, msg: x.msg, job: x.job, tok });
    }
    st.queue = [];
    try { await saveState(); } catch (e) { st.queue = q; console.error('h3 queue could not save state, not sending:', e && e.message); return; }
    await send(list);
  });

  // Each person's own clock (Nina, Dec 12, 2026): the app saves her time zone in h3-sched-<Person> (tz), and every
  // scheduled push goes at her local hour on her local date. Until her phone has saved one, Pacific is used.
  // Shared things still key off her own day: the brew question for her date, the recap and vote for her Sunday.
  const zoneOf = async p => { const s = await schedOf(p); return validZone(s && s.tz) || PT; };
  const local = {}, zones = {};
  for (const p of PEOPLE) { const z = await zoneOf(p); local[p] = zones[z] = zones[z] || zoneNow(now, z); }
  const WINDOWS = [
    ['h3sky', 8, 12], ['h3morning', 8, 12], ['h3brew', 12, 22], ['h3nudge', 19, 22],
    ['h3spell', 17, 22, null, isNew()], ['h3vote', 18, 22, 'Sun', H3_JOBS_ON.vote], ['h3result', 8, 12, 'Mon', H3_JOBS_ON.result], ['h3recap', 17, 22, 'Sun'],
  ];
  st.dn = st.dn || {};
  // Done for that job on her local date. The old Pacific record (st.sched) still counts on the day this version
  // ships, so nobody gets the same push twice when it goes live.
  const isDone = (job, p, d) => (st.dn[job] || {})[p] === d || !!(st.sched[job] && st.sched[job].date === d && (st.sched[job].done || []).includes(p));
  const markDone = (job, p, d) => { (st.dn[job] = st.dn[job] || {})[p] = d; changed = true; };
  const unmark = (job, p) => { if (st.dn[job]) delete st.dn[job][p]; };
  const winners = {}, recaps = {}, brews = {};
  for (const [job, from, to, day, on] of WINDOWS) {
    if (on === false) continue;
    const due = PEOPLE.filter(p => { const L = local[p]; return L.hour >= from && L.hour < to && (!day || L.dow === day) && !isDone(job, p, L.date); });
    if (!due.length) continue;
    await guard(job, async () => {
      const outbox = [];
      for (const person of due) {
        const L = local[person];
        const date = L.date;
        const finish = () => markDone(job, person, date);
        const home = homeOf(person), wk = date + home.id;
        let winner = null, recap = null, brewQ = null, spell = null;
        const voting = job === 'h3vote' || job === 'h3result' ? groupsOf(person).filter(hasVote) : null;
        if (voting && !voting.length) { finish(); continue; }
        if (job === 'h3result') {
          // one push, whatever the number of groups: the groups that agree say it once, two that split are both named
          for (const g of voting) if (!((date + g.id) in winners)) {
            const all = await votesIn(g);
            winners[date + g.id] = h3Winner(Object.fromEntries(g.people.filter(p => all[p][date]).map(p => [p, all[p][date]])), date);
          }
          winner = uniq(voting.map(g => winners[date + g.id]).filter(Boolean));
          if (!winner.length) { console.log('Nobody voted for the week of', date, ', no result push.'); finish(); continue; }
        }
        if (job === 'h3recap') { if (home.people.length < 2) { finish(); continue; } if (!(wk in recaps)) recaps[wk] = await h3RecapStats(date, home.people); recap = recaps[wk]; }
        if (job === 'h3spell') { // the day the Moon turns, at 5pm, for anyone who has not done this week's spell (Nina, Dec 23, 2026)
          for (const p of uniq([person].concat(PEOPLE))) { const s = await schedOf(p); if (s.spell && s.spell[date]) { spell = s.spell[date]; break; } }
          if (!spell) continue;
        }
        if (job === 'h3brew') {
          if (!(date in brews)) { brews[date] = null; for (const p of PEOPLE) { const s = await schedOf(p); if (s.brew && s.brew[date]) { brews[date] = s.brew[date]; break; } } }
          brewQ = brews[date];
          if (!brewQ) { console.log('No brew question known for', date, ', no brew push.'); continue; }
        }
        const prefs = await prefsOf(person);
        const prefOn = job === 'h3nudge' ? prefs.nudge : (job === 'h3morning' || job === 'h3brew' || job === 'h3sky') ? prefs.morning : prefs.activity;
        if (!prefOn) { finish(); continue; }
        const habits = await habitsOf(person);
        if (!habits.length) { finish(); continue; } // not using the new app
        const log = await logOf(person);
        const copy = await loadCopy();
        st.morn = st.morn || {};
        const mem = st.morn[person] = st.morn[person] || {};
        const take = (g, line) => { mem[g] = (mem[g] || []).concat(line.id).slice(-40); if (line.set) setLastOf(person)[line.set] = date; changed = true; };
        const skyOn = async () => { const s = await schedOf(person); return s.sky && s.sky[date] ? s.sky[date] : null; };
        let msg;
        if (job === 'h3sky') {
          const sky = await skyOn();
          if (!sky || !sky.h) { finish(); continue; }
          const line = pickFresh(copy.B, mem.B, date + person + 'B', setLastOf(person), date);
          take('B', line);
          msg = { ...h3Fill(line, { name: nm(person), sky: trunc(sky.h, 128) }, date + person), target: 'sky' };
        } else if (job === 'h3morning') {
          if (L.hour < 9 && await skyOn()) continue; // her sky push goes at 8, this one waits until 9
          // Comeback: nothing done yesterday or the day before, she has done something before, and no comeback since.
          const y1 = h3Add(date, -1), y2 = h3Add(date, -2);
          const lastDone = Object.keys(log).filter(k => k < date && anyDone(log, k)).sort().pop();
          st.come = st.come || {};
          if (lastDone && lastDone < y2 && !anyDone(log, y1) && !anyDone(log, y2) && !anyDone(log, date) && !(st.come[person] && st.come[person] > lastDone)) {
            const line = pickFresh(copy.CB, mem.CB, date + person + 'CB');
            take('CB', line);
            st.come[person] = date;
            msg = { ...h3Fill(line, { name: nm(person) }, date + person), target: 'today:habits' };
          } else {
            const anyOpen = habits.some(h => h3Due(h, log, date));
            const kind = morningKind(date, person, habits.some(isJournal));
            if (kind !== 'C' && !anyOpen) { finish(); continue; } // A and J lines need something still open
            const pool = copy[kind];
            const line = kind === 'C' ? pickRitual(pool, mem[kind], date + person + kind, habitTags(habits)) : pickFresh(pool, mem[kind], date + person + kind, setLastOf(person), date);
            take(kind, line);
            msg = { ...h3Fill(line, { name: nm(person) }, date + person), ...(kind === 'C' ? {} : { target: 'today:habits' }) };
          }
        } else if (job === 'h3brew') {
          const qa = (await readKey('h3-qa-' + person)) || {};
          if (qa[date]) { finish(); continue; }
          msg = { ...h3Fill(copy.BT[h3Hash(date) % copy.BT.length], { name: nm(person), q: brewQ }, date + person), target: 'today:brew' };
        } else if (job === 'h3spell') {
          const ws = h3Add(date, -h3Wd(date));
          let cast = false;
          for (let k = ws; k <= date; k = h3Add(k, 1)) if (Object.keys(log[k] || {}).some(id => id.startsWith('_spell_') && log[k][id])) cast = true;
          if (cast) { finish(); continue; }
          const line = pickFresh(copy.SP, mem.SP, date + person + 'SP');
          take('SP', line);
          msg = { ...h3Fill(line, { name: nm(person), event: spell }, date + person), target: 'today:spell' };
        } else if (job === 'h3nudge') {
          const open = habits.filter(h => h3Due(h, log, date));
          if (!open.length) { finish(); continue; }
          const n = Math.max(0, ...open.filter(h => !h.perWeek).map(h => h3StreakAt(h, log, h3Add(date, -1))));
          st.eve = st.eve || {};
          if (n >= 3) {
            const line = pickFresh(copy.ST, mem.ST, date + person + 'ST');
            take('ST', line);
            msg = { ...h3Fill(line, { name: nm(person), n, n1: n + 1 }, date + person), target: 'today:habits' };
          } else {
            const recent = st.eve[person] || [];
            const line = pickFresh(copy.E, recent, date + person, setLastOf(person), date);
            st.eve[person] = recent.concat(line.id).slice(-40);
            if (line.set) setLastOf(person)[line.set] = date;
            changed = true;
            msg = { ...h3Fill(line, { name: nm(person) }, date + person), target: 'today:habits' };
          }
        } else if (job === 'h3recap') {
          const kind = recap.days === 7 ? 'perfect' : recap.days < 2 ? 'quiet' : 'regular';
          const pool = copy.RC.filter(l => (l.tags || []).includes(kind));
          const line = pickFresh(pool.length ? pool : copy.RC, mem.RC, date + 'RC');
          take('RC', line);
          msg = { ...h3Fill(sized(line, home.people.length), { name: nm(person), days: recap.days, brews: recap.brews, rx: recap.rx }, date), target: 'standings' };
        } else if (job === 'h3vote') {
          const nextWeek = h3Add(date, 7 - h3Wd(date));
          let voted = false; // one tap counts in every group, so one vote anywhere is enough
          for (const g of voting) if ((await votesIn(g))[person][nextWeek]) voted = true;
          if (voted) { finish(); continue; }
          const line = pickFresh(copy.V, mem.V, date + person + 'V');
          take('V', line);
          msg = { ...h3Fill(line, { name: nm(person) }, date + person), target: 'vote' };
        } else {
          const two = winner.length > 1 ? copy.R.filter(l => l.body.startsWith('{habit} won')) : []; // the line that reads right for two
          const line = pickFresh(two.length ? two : copy.R, mem.R, date + 'R');
          take('R', line);
          msg = { ...h3Fill(line, { name: nm(person), habit: joinNames(winner.map(x => H3_VOTE_NAMES[x] || x)) }, date), target: 'today:coven' };
        }
        const tok = await addrFor(person, job);
        if (!tok) { finish(); continue; }
        finish();
        outbox.push({ person, msg, tok, job });
      }
      if (!outbox.length) return;
      try { await saveState(); } catch (e) {
        for (const o of outbox) unmark(job, o.person);
        console.error(job, 'could not save state, not sending:', e && e.message);
        return;
      }
      await send(outbox);
    });
  }

  if (fetched) await guard('h3social', async () => {
    const r = await socialEvents(st, date, now, prefsOf, local);
    if (r.changedOnly) { changed = true; return; }
    if (!r.outbox.length) { if (r.changed) changed = true; return; }
    try { await saveState(); } catch (e) { console.error('social could not save state, not sending:', e && e.message); r.rollback(); return; }
    await send(r.outbox);
  });

  if (changed) { try { await saveState(); } catch (e) { console.error('h3 state save failed', e && e.message); } }
  if (isNew()) await guard('showed up', () => writeShowedUp(env, local));
  return { sent };
}

// Finds what happened since the last run and builds the pushes. State lives in st.soc. The very first run only
// records what already exists, so nobody gets a flood of old news.
//
// The wording file is large and checking it is most of the work of a quiet minute, so it is only loaded when there is
// something to say: the first look runs without it, and if a line is needed everything is put back and it runs again with it.
const NEEDS_COPY = new Error('needs the wording');
const NO_COPY = new Proxy({}, { get() { throw NEEDS_COPY; } });
async function socialEvents(st, ...rest) {
  if (_copyP) return socialLook(await loadCopy(), st, ...rest);
  const soc = JSON.stringify(st.soc), mem = JSON.stringify(st.socMem);
  try { return await socialLook(NO_COPY, st, ...rest); } catch (e) { if (e !== NEEDS_COPY) throw e; }
  st.soc = soc && JSON.parse(soc); st.socMem = mem && JSON.parse(mem);
  return socialLook(await loadCopy(), st, ...rest);
}
async function socialLook(copy, st, date, now, prefsOf, local) {
  const habitsBy = {}, logBy = {}, rxBy = {}, qaBy = {}, curBy = {}, shrBy = {}, picBy = {}, vibeBy = {};
  for (const p of PEOPLE) {
    habitsBy[p] = (await readKey('h3-habits-' + p)) || {};
    logBy[p] = (await readKey('h3-log-' + p)) || {};
    rxBy[p] = (await readKey('h3-rx-' + p)) || {};
    qaBy[p] = (await readKey('h3-qa-' + p)) || {};
    curBy[p] = (await readKey('h3-cur-' + p)) || {};
    shrBy[p] = (await readKey('h3-shr-' + p));
    if (!Array.isArray(shrBy[p])) shrBy[p] = [];
    picBy[p] = (await readKey('h3-pic-' + p)) || {};
    const vb = await readKey('h3-vibe-' + p);
    vibeBy[p] = vb && Array.isArray(vb.l) ? vb.l.filter(e => e && e.id && e.t) : [];
  }
  const active = p => Object.values(habitsBy[p]).some(h => h && !h.archived);
  const list = p => Object.values(habitsBy[p]).filter(h => h && !h.archived);
  const before = JSON.stringify(st.soc || null);
  const soc = st.soc = st.soc || {};
  const first = !soc.init;
  const dayOf = p => (isNew() ? local[p].date : date); // her own date; the old source stays on Pacific, as it always was
  const votes = { '@': {} }; // by group
  for (const g of GROUPS) votes['@'][g.id] = await votesIn(g);
  const showed = (p, k) => h3First(list(p), logBy[p], k, votes);
  // Whether she showed up on a day: the habit friends may know about, or {} when all of it is private (new source only).
  const upOn = (p, k) => showed(p, k) || (isNew() && h3Any(Object.values(habitsBy[p]).filter(Boolean), logBy[p], k) ? {} : null);
  // Per person records of what went out: the last date for "is in" (din), brew answers (dqa) and milestones (dmile, by
  // person|habit), and per group for "everyone showed up" (dall). Made once from the older one-date-for-all records.
  if (!soc.din) {
    const d = soc.day || {}, q = soc.qa || {}, m = soc.mile || {};
    soc.din = Object.fromEntries((d.in || []).map(p => [p, d.date]));
    soc.dall = d.all ? { [GROUPS[0].id]: d.date } : {};
    soc.dqa = Object.fromEntries((q.done || []).map(p => [p, q.date]));
    soc.dmile = Object.fromEntries((m.done || []).map(k => [k, m.date]));
  }
  // Live reactions as reactor|post|kind.
  const liveRx = new Set();
  for (const r of PEOPLE) for (const [post, ks] of Object.entries(rxBy[r] || {})) for (const [k, on] of Object.entries(ks || {})) if (on && RX_GLYPH[k]) liveRx.add(r + '|' + post + '|' + k);
  const latestAt = arr => arr.reduce((m, x) => (x && x.at && String(x.at) > m ? String(x.at) : m), '');
  const groupIds = () => { const s = []; for (const p of PEOPLE) for (const h of list(p)) if (h.shared && h.groupOwner === p && h.groupId === h.id) s.push(h.id); return s; };
  const tagsLive = () => {
    const liveTg = new Map();
    for (const p of PEOPLE) {
      for (const [id, m] of Object.entries(picBy[p] || {})) if (m && m.sh && Array.isArray(m.tg)) for (const x of m.tg) liveTg.set('pic|' + p + '|' + id + '|' + x, { p, x, at: Math.max(+m.at || 0, +m.ta || 0), where: 'a photo', target: 'post:' + safeKey('pic:' + p + ':' + id) });
      for (const [k, a] of Object.entries(qaBy[p] || {})) if (a && Array.isArray(a.tg)) for (const x of a.tg) liveTg.set('qa|' + p + '|' + k + '|' + x, { p, x, at: +a.at || 0, where: COVEN.includes(p) ? 'her brew answer' : 'a brew answer', target: 'post:' + safeKey('qa:' + k), qa: k });
      for (const s of shrBy[p]) if (s && s.id && Array.isArray(s.tg)) for (const x of s.tg) liveTg.set('sh|' + p + '|' + s.id + '|' + x, { p, x, at: Date.parse(s.at) || 0, where: 'a read', target: 'post:' + safeKey('sh:' + p + ':' + s.id), shid: p + '|' + s.id });
    }
    return liveTg;
  };
  // Someone new to this Worker: everything they already have counts as seen, so joining never sets off a pile of old news.
  const markSeen = p => {
    const k = dayOf(p);
    if (upOn(p, k)) soc.din[p] = k;
    if (qaBy[p][k]) soc.dqa[p] = k;
    for (const h of list(p)) if (!h.perWeek && h3Done(h, logBy[p], k)) soc.dmile[p + '|' + h.id] = k;
    soc.curAt = soc.curAt || {}; soc.shrAt = soc.shrAt || {};
    soc.curAt[p] = latestAt(curBy[p].hist || []); soc.shrAt[p] = latestAt(shrBy[p]);
    soc.rxSeen = uniq((soc.rxSeen || []).concat(Array.from(liveRx).filter(id => id.startsWith(p + '|'))));
    if (soc.tgInit) soc.tgSeen = uniq((soc.tgSeen || []).concat(Array.from(tagsLive().keys()).filter(x => x.split('|')[1] === p)));
    if (soc.vbInit) soc.vbSeen = uniq((soc.vbSeen || []).concat(vibeKeysOf(p)));
    soc.grp = uniq((soc.grp || []).concat(groupIds()));
  };
  const vibeKeysOf = p => vibeBy[p].flatMap(e => [p + '|' + e.id].concat(e.tw ? [p + '|' + e.id + '|' + e.tw] : []));
  const allOn = (g, k) => g.people.length > 1 && g.people.every(p => upOn(p, k));
  if (first) {
    soc.init = true;
    soc.rxPend = {};
    for (const p of PEOPLE) markSeen(p);
    for (const g of GROUPS) for (const p of g.people) if (allOn(g, dayOf(p))) soc.dall[g.id] = dayOf(p);
    soc.known = PEOPLE.slice();
    console.log('h3 social: first run, marked what exists as seen.');
    return { outbox: [], changedOnly: true };
  }
  for (const p of PEOPLE) if (!(soc.known || COVEN).includes(p)) markSeen(p);
  soc.known = PEOPLE.slice();
  const events = []; // {to: [people], msg, key}
  const others = p => matesOf(p).filter(active);
  const mem = st.socMem = st.socMem || {};
  const pickG = (g, seed, filter, who) => { const pool = about(who || 'Nina', filter ? copy[g].filter(filter) : copy[g]); const line = pickFresh(pool.length ? pool : copy[g], mem[g], seed); mem[g] = (mem[g] || []).concat(line.id).slice(-40); return line; };

  // Matching vibes: titles and bodies rotate separately, and each is used up before it comes round again.
  const pickPair = (g, seed, who) => {
    const one = (field, k) => {
      const pool = about(who, [...new Set(copy[g].map(l => l[field]))].map(x => ({ id: x, title: x })));
      const got = pickFresh(pool, mem[k], seed + k).id;
      mem[k] = (mem[k] || []).concat(got).slice(-pool.length);
      return got;
    };
    return { title: one('title', g + 't'), body: one('body', g + 'b') };
  };

  // Friend showed up, and everyone in a group showed up.
  const allIn = []; // the groups whose "everyone is in" goes out in this run
  for (const g of GROUPS) for (const k of uniq(g.people.map(dayOf)).sort()) {
    if (soc.dall[g.id] >= k || !allOn(g, k)) continue;
    soc.dall[g.id] = k;
    allIn.push(g);
    const line = sized(pickG('ALL', k + 'ALL' + (g.id === GROUPS[0].id ? '' : g.id)), g.people.length);
    events.push({ to: g.people.filter(active), msg: h3Fill(line, {}, k), job: 'all', target: 'tea' });
  }
  // Someone with more than three friends gets the first "is in" right away, and the ones in the next hour together as one push
  // (Nina, Dec 18, 2026). soc.inb[person] = { at: when the last one went, held: [{p, k}] }.
  soc.inb = soc.inb || {};
  const covered = (to, p) => allIn.some(g => g.people.includes(to) && g.people.includes(p)); // "everyone is in" already says it
  const sendIn = async (to, p, k, hide, as) => {
    const s = hide ? null : showed(p, k);
    if (s && s.coven && !as) { // a group's habit is named only to that group; other friends hear that someone is in, like a private tick
      const heard = new Map(), out = [];
      for (const x of to) {
        const g = GROUPS.find(g => s.coven[g.id] && g.people.includes(x) && g.people.includes(p));
        if (!g) out.push(x); else heard.set(s.coven[g.id], (heard.get(s.coven[g.id]) || []).concat(x));
      }
      if (out.length && (await prefsOf(p)).quiet !== false) await sendIn(out, p, k, true);
      for (const [name, who] of heard) await sendIn(who, p, k, false, name);
      return;
    }
    const what = as || (s && s.name);
    const seed = k + p + 'IN' + (hide ? 'P' : '');
    const memKey = sendIn.lines = sendIn.lines || {};
    const line = memKey[seed] = memKey[seed] || pickG(what ? 'IN' : 'INP', seed, null, p); // everyone hears the same line
    const post = s && (s.hid ? 'f:' + p + ':' + s.hid + ':' + k : s.spell ? 'sp:' + p + k : '');
    events.push({ to, msg: h3Fill(line, { who: nm(p), habit: what }, k + p), job: 'in', activity: true, target: post ? 'post:' + safeKey(post) : 'person:' + p });
  };
  for (const p of PEOPLE) {
    const k = dayOf(p);
    if (soc.din[p] === k) continue;
    if (!upOn(p, k)) continue;
    // All of it private and "Tell friends I'm in" is off: the gold ring still shows, no push. A shared tick later today still counts.
    if (!showed(p, k) && (await prefsOf(p)).quiet === false) continue;
    soc.din[p] = k;
    const now1 = [];
    for (const to of others(p)) {
      if (covered(to, p)) continue;
      const b = soc.inb[to];
      if (matesOf(to).length > 3 && b && (b.held.length || now.getTime() - b.at < IN_HOLD)) { b.held.push({ p, k }); continue; }
      if (matesOf(to).length > 3) soc.inb[to] = { at: now.getTime(), held: [] };
      now1.push(to);
    }
    if (now1.length) await sendIn(now1, p, k);
  }
  for (const [to, b] of Object.entries(soc.inb)) {
    if (!PEOPLE.includes(to)) { delete soc.inb[to]; continue; }
    b.held = b.held.filter(x => PEOPLE.includes(x.p) && mates(to, x.p) && x.k >= dayOf(to) && !covered(to, x.p)); // yesterday's news is dropped
    if (!b.held.length || now.getTime() - b.at < IN_HOLD) continue;
    const held = b.held;
    soc.inb[to] = { at: now.getTime(), held: [] };
    if (held.length === 1) { await sendIn([to], held[0].p, held[0].k); continue; }
    const line = pickG('INM', dayOf(to) + to + 'INM');
    events.push({ to: [to], msg: h3Fill(line, { list: joinNames(held.map(x => nm(x.p))), all: held.length === 2 ? 'both' : 'all' }, dayOf(to) + to), job: 'in', activity: true, target: 'tea' });
  }

  // Milestones: private to her for any daily habit, plus the coven for shared ones (same line as the Tea post).
  for (const p of PEOPLE) for (const h of list(p)) {
    const date = dayOf(p);
    if (h.perWeek || !h3Done(h, logBy[p], date)) continue;
    const key = p + '|' + h.id;
    if (soc.dmile[key] === date) continue;
    soc.dmile[key] = date;
    const n = h3StreakAt(h, logBy[p], date);
    if (![7, 14, 30].includes(n)) continue;
    const mp = pickG('MP', date + key, l => (l.tags || []).includes('d' + n));
    events.push({ to: [p], msg: h3Fill(mp, { name: nm(p), habit: h.name, n }, date + key), job: 'mile', target: 'today:habits' });
    if (h.shared) {
      const cm = copy.CM.filter(l => (l.tags || []).includes('d' + n));
      const line = h3Pick(cm, p + h.id + n); // same pick as the app's feed
      events.push({ to: others(p), msg: h3Fill(line, { who: nm(p), habit: h.name, n }, date + key), job: 'covenmile', activity: true, target: 'post:' + safeKey('f:' + p + ':' + h.id + ':' + date) });
    }
  }

  for (const key of Object.keys(soc.dmile)) if (soc.dmile[key] < h3Add(date, -2)) delete soc.dmile[key];

  // Brew answers: to every friend who answered earlier today.
  for (const p of PEOPLE) {
    const k = dayOf(p), a = qaBy[p][k];
    if (!a || soc.dqa[p] === k) continue;
    const earlier = others(p).filter(x => soc.dqa[x] >= k && qaBy[x][k]);
    soc.dqa[p] = k;
    if (!earlier.length) continue;
    const line = pickG('QA', k + p + 'QA', null, p);
    events.push({ to: earlier, msg: h3Fill(line, { who: nm(p), answer: trunc(a.t, 120) }, k + p), job: 'brewanswer', activity: true, who: p, day: k, target: 'post:' + safeKey('qa:' + k) });
  }

  // Shared reads and Currently.
  soc.shrAt = soc.shrAt || {}; soc.curAt = soc.curAt || {};
  for (const p of PEOPLE) {
    const fresh = shrBy[p].filter(s => s && s.at && String(s.at) > (soc.shrAt[p] || ''));
    if (fresh.length) {
      soc.shrAt[p] = latestAt(fresh.concat([{ at: soc.shrAt[p] }]));
      const s = fresh.sort((a, b) => String(a.at).localeCompare(String(b.at)))[fresh.length - 1];
      const site = domainOf(String(s.u || ''));
      const label = trunc(s.l, 120) || (site ? `From ${site}.` : 'Come take a look.');
      const line = pickG('SR', p + s.id, null, p);
      events.push({ to: others(p), msg: h3Fill(line, { who: nm(p), label }, p + s.id), job: 'share', activity: true, target: 'post:' + safeKey('sh:' + p + ':' + s.id), shid: p + '|' + s.id });
    }
    const hist = (curBy[p].hist || []).filter(h => h && h.at && String(h.at) > (soc.curAt[p] || ''));
    if (hist.length) {
      soc.curAt[p] = latestAt(hist.concat([{ at: soc.curAt[p] }]));
      const h = hist.sort((a, b) => String(a.at).localeCompare(String(b.at)))[hist.length - 1];
      const pool = copy.CU.filter(l => (l.tags || []).includes(h.f));
      if (pool.length && h.t) {
        const id = 'cur:' + p + ':' + h.at;
        const line = h3Pick(pool, id); // same pick as the app's feed
        events.push({ to: others(p), msg: h3Fill(line, { who: nm(p), value: trunc(h.t, 120) }, id), job: 'currently', activity: true, target: 'post:' + safeKey(id) });
      }
    }
  }

  // Tags (Dec 9, 2026): a photo, brew answer or shared read with tg:[names] pushes each tagged person once, under her
  // (a photo's ta is when its tags were last edited, so a tag added days later still counts as fresh)
  // Reactions and comments switch. Keys are kind|author|item|person, so a name added later pushes only her. The first run
  // after this shipped only records what exists. A tagged friend gets the tag push in place of the plain answer or read push.
  // Comment tags go out with the comments job.
  const liveTg = tagsLive();
  if (!soc.tgInit) { soc.tgInit = true; soc.tgSeen = Array.from(liveTg.keys()); }
  else {
    const tseen = new Set(soc.tgSeen || []);
    for (const [key, t] of liveTg) {
      if (tseen.has(key)) continue;
      tseen.add(key);
      if (!PEOPLE.includes(t.x) || t.x === t.p || !mates(t.x, t.p) || now.getTime() - t.at > 6 * 3600 * 1000) continue;
      const line = pickG('TG', key, null, t.p);
      events.push({ to: [t.x], msg: h3Fill(line, { who: nm(t.p), where: t.where }, key), job: 'tag', pref: 'reactions', target: t.target });
      for (const e of events) {
        if (t.qa && e.job === 'brewanswer' && e.who === t.p && t.qa === e.day) e.to = e.to.filter(x => x !== t.x);
        if (t.shid && e.job === 'share' && e.shid === t.shid) e.to = e.to.filter(x => x !== t.x);
      }
    }
    soc.tgSeen = Array.from(tseen).filter(k => liveTg.has(k));
  }

  // Vibe checks (Dec 12, 2026). Only her current vibe is ever announced, once, after it has sat for 2 minutes (so an
  // Undo or a quick rewrite sends nothing). A quiet edit keeps its id, so it is not sent again. A twin (tw) replaces the
  // usual push for everyone: with two matching, the friend she twinned and the rest hear different lines (VY, VA); with
  // three or more, everyone else gets the line for that size (V3, V4, V5).
  // The first run only records what exists. All of these follow the Vibe checks switch.
  const vibeKeys = PEOPLE.flatMap(vibeKeysOf);
  if (!soc.vbInit) { soc.vbInit = true; soc.vbSeen = vibeKeys; }
  else {
    const vseen = new Set(soc.vbSeen || []);
    const same = t => String(t || '').trim().toLowerCase().replace(/[\s.!?…]+$/, '').replace(/\s+/g, ' ');
    for (const p of PEOPLE) {
      const e = vibeBy[p][vibeBy[p].length - 1];
      if (!e || e.x || now.getTime() - (+e.at || 0) < VIBE_HOLD) continue;
      const key = p + '|' + e.id, twKey = e.tw ? key + '|' + e.tw : null;
      const twin = twKey && !vseen.has(twKey) && PEOPLE.includes(e.tw) && e.tw !== p && mates(e.tw, p);
      if (!twin && vseen.has(key)) continue;
      vseen.add(key); if (twKey) vseen.add(twKey);
      if (now.getTime() - (+e.at || 0) > 6 * 3600 * 1000) continue;
      const vibe = trunc(String(e.t), 60).replace(/[.\s]+$/, ''), target = 'post:' + safeKey('vb:' + p + ':' + e.id);
      if (twin) {
        const matching = [p].concat(matesOf(p)).filter(x => { const v = vibeBy[x][vibeBy[x].length - 1]; return v && !v.x && +v.at <= +e.at && now.getTime() - (+v.at || 0) < 86400000 && same(v.t) === same(e.t); }).length; // counted as of this post, so two quick matches do not both announce three
        const n = Math.max(2, matching), vars = { who: nm(p), twin: nm(e.tw), n: NUM_WORD[n] || n };
        const send = (g, to) => events.push({ to, msg: h3Fill(pickPair(g, key, p), vars, key), job: 'twin', pref: 'vibe', target });
        if (n === 2) { send('VY', [e.tw]); send('VA', others(p).filter(x => x !== e.tw)); }
        else send(n === 3 ? 'V3' : n === 4 ? 'V4' : 'V5', others(p));
      } else {
        const line = pickG('VB', key, null, p);
        events.push({ to: others(p), msg: h3Fill(line, { who: nm(p), vibe }, key), job: 'vibe', pref: 'vibe', target });
      }
    }
    soc.vbSeen = vibeKeys.filter(k => vseen.has(k));
  }

  // New group habits.
  soc.grp = soc.grp || [];
  for (const p of PEOPLE) for (const h of list(p)) {
    if (!(h.shared && h.groupOwner === p && h.groupId === h.id) || soc.grp.includes(h.id)) continue;
    soc.grp.push(h.id);
    const line = h3Pick(copy.GH, h.id); // same pick as the app's feed
    events.push({ to: others(p), msg: h3Fill(line, { who: nm(p), habit: h.name }, h.id), job: 'group', activity: true, target: 'post:' + safeKey('g:' + h.id) });
  }

  // Reactions: held about a minute (a quick tap and untap never sends), then one push per post owner.
  const seen = new Set(soc.rxSeen || []);
  soc.rxPend = soc.rxPend || {};
  for (const id of Object.keys(soc.rxPend)) if (!liveRx.has(id)) delete soc.rxPend[id];
  const nowMs = now.getTime();
  const ready = [];
  for (const id of liveRx) {
    if (seen.has(id)) continue;
    if (!soc.rxPend[id]) { soc.rxPend[id] = nowMs; continue; }
    if (nowMs - soc.rxPend[id] >= 55000) ready.push(id);
  }
  const byOwner = {};
  for (const id of ready) {
    delete soc.rxPend[id]; seen.add(id);
    const [reactor, post, k] = [id.split('|')[0], id.split('|').slice(1, -1).join('|'), id.split('|').slice(-1)[0]];
    const info = h3PostInfo(post, habitsBy);
    if (!info || info.owner === reactor || !mates(info.owner, reactor) || !active(info.owner)) continue;
    (byOwner[info.owner] = byOwner[info.owner] || []).push({ reactor, post, k, noun: info.noun });
  }
  soc.rxSeen = Array.from(seen).filter(id => liveRx.has(id));
  for (const [owner, items] of Object.entries(byOwner)) {
    const posts = uniq(items.map(i => i.post));
    const target = posts.length === 1 ? 'post:' + safeKey(posts[0]) : 'tea';
    let msg;
    if (items.length === 1) {
      const it = items[0];
      const line = pickG('RX', date + owner + it.post + it.k, l => (l.tags || []).includes(it.k), it.reactor);
      msg = h3Fill(line, { who: nm(it.reactor), post: it.noun }, it.post + it.k);
    } else { // wording for several at once
      const what = posts.length === 1 ? 'your ' + items[0].noun : `${posts.length} of your posts`;
      msg = { title: `${joinNames(uniq(items.map(i => nm(i.reactor))))} reacted ${uniq(items.map(i => RX_GLYPH[i.k])).join(' ')}`, body: `On ${what}. The coven sees you, and it’s being weird about how good you are.` };
    }
    events.push({ to: [owner], msg, job: 'reaction', pref: 'reactions', target });
  }

  // Build the outbox: one push per person per event, respecting her switches (Coven activity, or Reactions and comments for reactions) and the call budget.
  const outbox = [];
  for (const e of events) for (const person of uniq(e.to)) {
    if (!active(person)) continue;
    if (e.activity && !(await prefsOf(person)).activity) continue;
    if (e.pref && (await prefsOf(person))[e.pref] === false) continue; // reactions use the Reactions and comments switch, like comments
    const tok = await addrFor(person, 'h3' + e.job);
    if (!tok) continue;
    outbox.push({ person, tok, job: 'h3' + e.job, msg: e.target ? { ...e.msg, target: e.target } : e.msg });
  }
  // The older one-date-for-all records are kept up while the source is 'old', so going back to the Worker before Dec 23, 2026 repeats nothing.
  if (!isNew()) {
    const on = o => Object.keys(o).filter(k => o[k] === date);
    soc.day = { date, in: on(soc.din), all: soc.dall[GROUPS[0].id] === date };
    soc.qa = { date, done: on(soc.dqa) };
    soc.mile = { date, done: on(soc.dmile) };
  }
  // No cut here any more: send() in habitsRun queues whatever does not fit in this run (Dec 2026).
  const snapshot = before;
  return { outbox, changed: JSON.stringify(st.soc) !== before, rollback: () => { st.soc = snapshot === 'null' ? undefined : JSON.parse(snapshot); } };
}

// ---------- new habit tracker comments (index.html, recalData/h3-cmt-<Person>) ----------
// Each person writes her own record: {feedId: [{id, t, at, o?}]}. at is milliseconds, o is who the post is about.
// A new comment goes to the person the post is about and to anyone who commented on it before. One push per
// person per run (the wording in composeComments). Runs every minute, under the Reactions and comments switch.
// State is claimed (saved) BEFORE sending, so a later crash can never make a comment push repeat.
const H3C_STATE_KEY = 'h3-cmt-push-state';
export function h3Noun(eventKey) {
  const t = String(eventKey).split(':')[0];
  return t === 'pic' ? 'photo' : t === 'f' ? 'check-in' : t === 'sh' ? 'shared read' : t === 'g' ? 'group habit'
    : t === 'qa' ? 'brew answers' : t === 'vb' ? 'vibe' : (t === 'vote' || t === 'novote') ? 'coven vote' : 'post';
}
export function h3Owner(eventKey, o) {
  const parts = String(eventKey).split(':');
  if (['pic', 'f', 'sh', 'vb'].includes(parts[0]) && PEOPLE.includes(parts[1])) return parts[1];
  if (parts[0] === 'sp') return PEOPLE.find(x => String(parts[1] || '').startsWith(x)) || null;
  if (parts[0] === 'qa' || parts[0] === 'vote' || parts[0] === 'novote') return null;
  return PEOPLE.includes(o) ? o : null;
}
export async function h3CommentsRun(env, now, opts = {}) {
  if (opts.fresh) resetRun(); // tests only
  const sent = [];
  await guard('h3 comments', async () => {
    await setup(env);
    const st = await loadState(env, H3C_STATE_KEY);
    const live = new Map();
    for (const author of PEOPLE) {
      const rec = (await readKey('h3-cmt-' + author)) || {};
      if (!rec || typeof rec !== 'object') continue;
      for (const [eventKey, list] of Object.entries(rec)) {
        if (!Array.isArray(list)) continue;
        for (const c of list) {
          if (!c || !c.id || !c.t) continue;
          const atMs = typeof c.at === 'number' ? c.at : (Date.parse(c.at) || 0);
          live.set(author + '|' + eventKey + '|' + c.id, { author, eventKey, t: String(c.t), at: atMs, o: c.o, tg: Array.isArray(c.tg) ? c.tg.filter(x => PEOPLE.includes(x) && x !== author) : [] });
        }
      }
    }
    if (!st.init) {
      await saveStateAt(env, H3C_STATE_KEY, { init: true, seen: Array.from(live.keys()), known: PEOPLE.slice() });
      console.log('h3 comments baseline: marked', live.size, 'existing comments as seen.');
      return;
    }
    const seen = new Set(st.seen || []);
    const before = seen.size;
    const fresh = PEOPLE.filter(p => !(st.known || COVEN).includes(p)); // new here: what they already wrote is not news
    for (const [id, c] of live) if (fresh.includes(c.author)) seen.add(id);
    const byPerson = {};
    for (const [uid, c] of live) {
      if (seen.has(uid)) continue;
      seen.add(uid);
      if (now.getTime() - c.at > 6 * 3600 * 1000) continue; // old news
      const owner = h3Owner(c.eventKey, c.o);
      const recipients = new Set();
      if (owner && owner !== c.author) recipients.add(owner);
      for (const o of live.values()) if (o.eventKey === c.eventKey && o.author !== c.author && o.at < c.at) recipients.add(o.author);
      for (const x of c.tg) recipients.add(x); // tagged in the comment (Dec 9, 2026)
      for (const r of recipients) if (mates(r, c.author)) (byPerson[r] = byPerson[r] || []).push({ uid, author: nm(c.author), eventKey: c.eventKey, t: c.t, owner: owner && nm(owner), noun: h3Noun(c.eventKey), role: c.tg.includes(r) ? 'tag' : r === owner ? 'owner' : 'also' });
    }
    const kept = Array.from(seen).filter(u => live.has(u));
    const changed = seen.size !== before || kept.length !== seen.size || (st.known || COVEN).join() !== PEOPLE.join();
    const outbox = [];
    for (const [person, items] of Object.entries(byPerson)) {
      const prefs = Object.assign({ reactions: true }, (await readKey('recal-notif-prefs:' + person)) || {});
      if (!prefs.reactions) continue;
      const tok = await addrFor(person, items.some(i => i.role === 'tag') ? 'tag' : 'comments');
      if (!tok) continue;
      const tagged = items.find(i => i.role === 'tag');
      if (tagged) { // being tagged wins: the tag push, about that comment's post
        const copy = await loadCopy();
        outbox.push({ person, tok, msg: { ...h3Fill(h3Pick(about(tagged.uid.split('|')[0], copy.TG), tagged.uid + person), { who: tagged.author, where: 'a comment' }, tagged.uid + person), target: 'post:' + safeKey(tagged.eventKey), k: 'tag' } });
      } else outbox.push({ person, tok, msg: { ...composeComments(items), k: 'comments' } });
    }
    // Claiming and sending must fit in this run's call budget, or the claimed pushes would be lost.
    // If they do not fit, claim nothing: the next minute starts with a fresh budget and sends them then.
    const need = 1 + (outbox.length ? 1 + outbox.length : 0);
    if (outbox.length && _calls + need > CALL_LIMIT) { console.log('h3 comments: busy minute, sending', outbox.length, 'next run'); return; }
    // The sent tally (usage counter, Dec 20, 2026) rides along in this same claim write, so it costs no extra call.
    // Here it counts pushes handed to sending, since the claim is saved first.
    const tally = { sent: st.sent };
    for (const { person, msg } of outbox) tallySent(tally, h3Date(now), person, msg.k);
    if (changed) await saveStateAt(env, H3C_STATE_KEY, { init: true, seen: kept, known: PEOPLE.slice(), ...(tally.sent ? { sent: tally.sent } : {}) }); // claim before sending
    if (!outbox.length) return;
    const token = await getAccessToken(env);
    for (const { person, tok, msg } of outbox) {
      try { await sendTo(env, token, person, tok, msg); sent.push({ owner: person, job: 'h3comments', ...msg }); }
      catch (e) { console.error('h3 comment send failed for', person, e && e.message); }
    }
  });
  return { sent };
}

// ---------- Google auth + FCM (data-only, same as the morning push) ----------
function b64url(bytes) {
  let s = typeof bytes === 'string' ? btoa(bytes) : btoa(String.fromCharCode(...new Uint8Array(bytes)));
  return s.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
async function getAccessToken(env) {
  if (_token && _token.exp > Date.now()) return _token.v;
  if (!_tokenP) _tokenP = fetchAccessToken(env).then(v => { _token = { v, exp: Date.now() + 50 * 60000 }; return v; }).catch(e => { _tokenP = null; throw e; });
  return _tokenP;
}
async function fetchAccessToken(env) {
  const sa = JSON.parse(env.FIREBASE_SERVICE_ACCOUNT);
  const pem = sa.private_key.replace(/-----[^-]+-----/g, '').replace(/\s+/g, '');
  const der = Uint8Array.from(atob(pem), c => c.charCodeAt(0));
  const key = await crypto.subtle.importKey('pkcs8', der, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['sign']);
  const iat = Math.floor(Date.now() / 1000);
  const header = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const claims = b64url(JSON.stringify({
    // Database scopes too: the same token reads the signed-in paths (see "where the data comes from" at the top).
    iss: sa.client_email, scope: 'https://www.googleapis.com/auth/firebase.messaging https://www.googleapis.com/auth/firebase.database https://www.googleapis.com/auth/userinfo.email',
    aud: 'https://oauth2.googleapis.com/token', iat, exp: iat + 3600
  }));
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key, new TextEncoder().encode(header + '.' + claims));
  const jwt = header + '.' + claims + '.' + b64url(sig);
  const r = await bfetch('https://oauth2.googleapis.com/token', {
    method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: 'grant_type=' + encodeURIComponent('urn:ietf:params:oauth:grant-type:jwt-bearer') + '&assertion=' + jwt
  });
  if (!r.ok) throw new Error('token ' + r.status + ' ' + (await r.text()).slice(0, 200));
  return (await r.json()).access_token;
}
// The usage counter (roadmap 1c, Nina Dec 18, 2026): every push carries a short kind (k, the job without its h3 prefix),
// which sw.js hands to the app when the push is tapped. Data-only, like the rest; nothing on screen changes.
export function pushKind(job) {
  return String(job || '').replace(/^h3/, '').toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 16) || 'other';
}
// Pushes sent, per day (Pacific), person and kind, so taps can be read as tap rates. Kept in the Worker state that is
// already saved after sending (h3-push-state > sent, and h3-cmt-push-state > sent for comment pushes): no extra calls.
// Only the last 30 days are kept.
export function tallySent(obj, day, person, job) {
  const all = obj.sent = (obj.sent && typeof obj.sent === 'object') ? obj.sent : {};
  const d = all[day] = all[day] || {};
  const p = d[person] = d[person] || {};
  const k = pushKind(job);
  p[k] = (p[k] || 0) + 1;
  const oldest = h3Add(day, -29);
  for (const x of Object.keys(all)) if (x < oldest) delete all[x];
}
// The web app shows its own notification from the data (see sw.js), so it gets data only. The iPhone app gets a normal
// notification, because Apple does not promise to wake an app for a silent one; the data says where a tap lands.
async function sendPush(env, accessToken, addr, msg) {
  const sa = JSON.parse(env.FIREBASE_SERVICE_ACCOUNT);
  const extra = { ...(msg.target ? { target: String(msg.target) } : {}), ...(msg.k ? { k: pushKind(msg.k) } : {}) };
  const message = addr.on === 'ios'
    ? { token: addr.t, notification: { title: msg.title, body: msg.body }, data: extra, apns: { payload: { aps: { sound: 'default' } } } }
    : { token: addr.t, data: { title: msg.title, body: msg.body, ...extra } };
  const r = await bfetch(`https://fcm.googleapis.com/v1/projects/${sa.project_id}/messages:send`, {
    method: 'POST',
    headers: { 'authorization': 'Bearer ' + accessToken, 'content-type': 'application/json' },
    body: JSON.stringify({ message })
  });
  if (!r.ok) throw new Error('fcm ' + r.status + ' ' + (await r.text()).slice(0, 200));
}
