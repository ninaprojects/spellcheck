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
let PEOPLE = ['Nina', 'Kellye', 'Lauren', 'Carolina'];
// Tests only: run the Worker with more people (two groups of up to 8) to check the call budget.
export function setPeopleForTests(list) { PEOPLE = list; }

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
const CALL_LIMIT = 46;
const CALL_HARD = 49;
const SEND_RESERVE = 2; // calls kept back from sending for the state save at the end of the run
const QUEUE_MAX = 100; // most pushes a busy minute can hold over
const QUEUE_TTL = 2 * 60 * 60 * 1000; // a queued push older than 2 hours is dropped, not sent late
let _calls = 0;
let _readCache = new Map();
let _rawCache = new Map();
let _tokenP = null;
function resetRun() { _calls = 0; _readCache = new Map(); _rawCache = new Map(); _tokenP = null; _copyP = null; }
export function callsUsed() { return _calls; }
function bfetch(url, opts, reserved) {
  if (_calls >= (reserved ? CALL_HARD : CALL_LIMIT)) throw new Error('subrequest budget reached (' + _calls + ' calls)');
  _calls++;
  return fetch(url, opts);
}
async function readKey(key) {
  if (_readCache.has(key)) return _readCache.get(key);
  const r = await bfetch(DB + key + '.json');
  if (!r.ok) throw new Error('read ' + key + ' ' + r.status);
  const v = await r.json();
  let out = null;
  if (typeof v === 'string') { try { out = JSON.parse(v); } catch (e) { out = null; } }
  _readCache.set(key, out);
  return out;
}
async function writeKey(key, obj, reserved) {
  const r = await bfetch(DB + key + '.json', { method: 'PUT', body: JSON.stringify(JSON.stringify(obj)) }, reserved);
  if (!r.ok) throw new Error('write ' + key + ' ' + r.status);
  _readCache.delete(key);
}
async function readRaw(key) {
  if (_rawCache.has(key)) return _rawCache.get(key);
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

function pacificMinute(now) {
  return Number(new Intl.DateTimeFormat('en-US', { timeZone: 'America/Los_Angeles', minute: 'numeric' }).format(now));
}
function pacificHour(now) {
  return Number(new Intl.DateTimeFormat('en-US', { timeZone: 'America/Los_Angeles', hour: 'numeric', hourCycle: 'h23' }).format(now));
}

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
function validZone(z) { if (typeof z !== 'string' || !z || z.length > 64) return null; try { new Intl.DateTimeFormat('en-US', { timeZone: z }); return z; } catch (e) { return null; } }
function zoneDate(now, tz) { return new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(now); }
function zoneHour(now, tz) { return Number(new Intl.DateTimeFormat('en-US', { timeZone: tz, hour: 'numeric', hourCycle: 'h23' }).format(now)); }
function zoneDow(now, tz) { return new Intl.DateTimeFormat('en-US', { timeZone: tz, weekday: 'short' }).format(now); }
function h3Date(now) { return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Los_Angeles', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now); }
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
function h3CovenHabit(votesBy, wk) {
  for (let w = wk, g = 0; g < 60; g++, w = h3Add(w, -7)) {
    const v = {}; for (const p of PEOPLE) { const x = (votesBy[p] || {})[w]; if (x) v[p] = x; }
    const win = h3Winner(v, w); if (win) return win;
    if (w <= h3Add(SEASON_START, -h3Wd(SEASON_START))) break;
  }
  return 'phone';
}
// What a person finished today that the coven can see: a shared habit, the coven habit or the moon spell. Private habits never count.
export function h3Showed(habits, log, k, votesBy) {
  const l = log[k] || {};
  for (const h of habits) if (h.shared && !h.archived && h3Done(h, log, k)) return h.name;
  for (const id of Object.keys(l)) {
    if (!l[id]) continue;
    if (id.startsWith('_coven_')) return H3_VOTE_NAMES[h3CovenHabit(votesBy, id.slice(7))] || 'the coven habit';
    if (id.startsWith('_spell_')) return 'the moon spell';
  }
  return null;
}
function anyDone(log, k) { const l = log[k] || {}; return Object.keys(l).some(id => !!l[id]); }

// Sunday recap numbers for the week ending on date (Monday to Sunday): days all four showed up (shared habits, the
// coven habit or the moon spell, never private habits), brew answers, and reactions on that week's posts (reactions
// carry no time, so they are counted by the date of the post they are on).
export async function h3RecapStats(date) {
  const ws = h3Add(date, -h3Wd(date));
  const days7 = [0, 1, 2, 3, 4, 5, 6].map(i => h3Add(ws, i));
  const habitsBy = {}, logBy = {}, votesBy = {}, qaBy = {}, rxBy = {};
  for (const p of PEOPLE) {
    habitsBy[p] = Object.values((await readKey('h3-habits-' + p)) || {}).filter(h => h && !h.archived);
    logBy[p] = (await readKey('h3-log-' + p)) || {};
    votesBy[p] = (await readKey('h3-vote-' + p)) || {};
    qaBy[p] = (await readKey('h3-qa-' + p)) || {};
    rxBy[p] = (await readKey('h3-rx-' + p)) || {};
  }
  const days = days7.filter(k => PEOPLE.every(p => h3Showed(habitsBy[p], logBy[p], k, votesBy))).length;
  const brews = PEOPLE.reduce((n, p) => n + days7.filter(k => qaBy[p][k]).length, 0);
  const inWeek = id => {
    const s = String(id), parts = s.split(':');
    let k = '';
    if (parts[0] === 'f') k = parts[3] || '';
    else if (parts[0] === 'qa') k = parts[1] || '';
    else if (parts[0] === 'sp') k = s.slice(-10);
    else if (parts[0] === 'cur') k = h3Date(new Date(parts.slice(2).join(':')));
    return k >= days7[0] && k <= days7[6];
  };
  let rx = 0;
  for (const p of PEOPLE) for (const [post, ks] of Object.entries(rxBy[p] || {})) if (inWeek(post)) for (const [k, on] of Object.entries(ks || {})) if (on && RX_GLYPH[k]) rx++;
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


// One-time push (Nina, Nov 13, 2026): ask Lauren for her birth details so Read your sky can use her chart.
// Goes out once, from 7:30am to 11:59am Pacific on that date only, under her Coven activity switch.
export const ONE_OFF_LAUREN = {
  date: '2026-11-13', person: 'Lauren',
  msg: { title: 'The universe filed a missing person report ✦', body: 'Your chart is the only one we can\u2019t find. Add your birth date and city in Spell Check and we\u2019ll call off the search party.' }
};

// One-time push (Nina, Dec 15, 2026): Kellye has not opened Spell Check since about Dec 9, so she has not seen the
// Claim your name card. Goes out once, from 10am to 11:59am Pacific on that date only, under her Coven activity switch.
// No target, so a tap opens the app on Today, where the card is. Line approved by Nina (Dec 15, option 3).
export const ONE_OFF_KELLYE = {
  date: '2026-12-15', person: 'Kellye',
  msg: { title: 'We\u2019re not moving without you \u2726', body: 'The coven packed everything but you. Claim your name, Kellye. Two minutes, and we promise to be gentle.' }
};

// One-time push (Nina, Dec 21, 2026): the winter solstice. Goes out once per person at 5pm on Dec 21 at her own local time
// (from 5pm to 9:59pm, so a late Worker run still catches it), under her Coven activity switch. No target, so a tap opens
// Today, where the Solstice spell card is. Line approved by Nina in chat (option 3).
export const ONE_OFF_SOLSTICE = {
  date: '2026-12-21', from: 17, to: 22,
  msg: { title: 'Lights out, candles on \u2726', body: 'The darkest night of the year is the turning point. Light a candle, wish big, and let the sun do the rest.' }
};

// One-time test push (Nina, Dec 1, 2026): proves her new phone address works. Plain on purpose, it is a test.
// Goes out once, on the first Worker run after this version is deployed, to Nina only, under her Coven activity switch.
export const ONE_OFF_NINA_TEST = {
  person: 'Nina',
  msg: { title: 'Test push from Spell Check', body: 'If you can read this, this phone is connected.' }
};

export async function habitsRun(env, now, opts = {}) {
  if (opts.fresh) resetRun(); // tests only. In production scheduled() resets the counter once per run.
  const date = h3Date(now);
  const ptHour = pacificHour(now);
  const sent = [];
  const fetched = await prefetchH3();
  let st;
  try { st = (await readKey(H3_STATE_KEY)) || {}; } catch (e) { console.error('h3 state read failed, sending nothing:', e && e.message); return { sent }; }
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
      const { person, msg, tok, job } = list[i];
      if (_calls + (token ? 1 : 2) > CALL_LIMIT - SEND_RESERVE) { queueLater(list.slice(i)); break; }
      try {
        if (!token) token = await getAccessToken(env);
        await sendPush(env, token, tok, { ...msg, k: msg.k || job });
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
  const saveState = async () => { await writeKey(H3_STATE_KEY, st, true); changed = false; };
  const setLastOf = p => { st.setLast = st.setLast || {}; return st.setLast[p] = st.setLast[p] || {}; };

  // Pushes queued by a busy run go first. Too old (QUEUE_TTL) and they are dropped, not sent hours late.
  // The queue is cleared and saved BEFORE sending, so a crash can never send them twice.
  if (Array.isArray(st.queue) && st.queue.length) await guard('h3queue', async () => {
    const q = st.queue;
    const list = [];
    for (const x of q) {
      if (!x || now.getTime() - (+x.at || 0) > QUEUE_TTL) continue;
      const tok = await readRaw('recal-fcm-token:' + x.person);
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
  const local = {};
  for (const p of PEOPLE) { const z = await zoneOf(p); local[p] = { tz: z, date: zoneDate(now, z), hour: zoneHour(now, z), dow: zoneDow(now, z) }; }
  {
    const O = ONE_OFF_SOLSTICE;
    const solDone = ((st.oneOff || {}).solstice) || {};
    const solDue = PEOPLE.filter(p => !solDone[p] && local[p].date === O.date && local[p].hour >= O.from && local[p].hour < O.to);
    if (solDue.length) await guard('oneOffSolstice', async () => {
      st.oneOff = st.oneOff || {};
      const done = st.oneOff.solstice = st.oneOff.solstice || {};
      const outbox = [];
      for (const who of solDue) {
        if (done[who]) continue;
        if (!(await prefsOf(who)).activity) { console.log(who, 'has Coven activity off, solstice push skipped.'); done[who] = 'off'; changed = true; continue; }
        const tok = await readRaw('recal-fcm-token:' + who);
        if (!tok) { console.log('No device token for', who, ', solstice push skipped.'); done[who] = 'no-token'; changed = true; continue; }
        done[who] = 'sent';
        outbox.push({ person: who, msg: { ...O.msg, k: 'solstice' }, tok, job: 'oneOffSolstice' });
      }
      if (!outbox.length) return;
      try { await saveState(); } catch (e) { for (const o of outbox) delete done[o.person]; console.error('oneOffSolstice could not save state, not sending:', e && e.message); return; }
      await send(outbox);
    });
  }
  const WINDOWS = [
    ['h3sky', 8, 12], ['h3morning', 8, 12], ['h3brew', 12, 22], ['h3nudge', 19, 22],
    ['h3vote', 18, 22, 'Sun', H3_JOBS_ON.vote], ['h3result', 8, 12, 'Mon', H3_JOBS_ON.result], ['h3recap', 17, 22, 'Sun'],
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
        let winner = null, recap = null, brewQ = null;
        if (job === 'h3result') {
          if (!(date in winners)) {
            const votes = {};
            for (const p of PEOPLE) { const v = (await readKey('h3-vote-' + p)) || {}; if (v[date]) votes[p] = v[date]; }
            winners[date] = h3Winner(votes, date);
          }
          winner = winners[date];
          if (!winner) { console.log('Nobody voted for the week of', date, ', no result push.'); finish(); continue; }
        }
        if (job === 'h3recap') { if (!(date in recaps)) recaps[date] = await h3RecapStats(date); recap = recaps[date]; }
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
          msg = h3Fill(line, { name: person, sky: trunc(sky.h, 128) }, date + person);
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
            msg = h3Fill(line, { name: person }, date + person);
          } else {
            const anyOpen = habits.some(h => h3Due(h, log, date));
            const kind = morningKind(date, person, habits.some(isJournal));
            if (kind !== 'C' && !anyOpen) { finish(); continue; } // A and J lines need something still open
            const pool = copy[kind];
            const line = kind === 'C' ? pickRitual(pool, mem[kind], date + person + kind, habitTags(habits)) : pickFresh(pool, mem[kind], date + person + kind, setLastOf(person), date);
            take(kind, line);
            msg = h3Fill(line, { name: person }, date + person);
          }
        } else if (job === 'h3brew') {
          const qa = (await readKey('h3-qa-' + person)) || {};
          if (qa[date]) { finish(); continue; }
          msg = h3Fill(copy.BT[h3Hash(date) % copy.BT.length], { name: person, q: brewQ }, date + person);
        } else if (job === 'h3nudge') {
          const open = habits.filter(h => h3Due(h, log, date));
          if (!open.length) { finish(); continue; }
          const n = Math.max(0, ...open.filter(h => !h.perWeek).map(h => h3StreakAt(h, log, h3Add(date, -1))));
          st.eve = st.eve || {};
          if (n >= 3) {
            const line = pickFresh(copy.ST, mem.ST, date + person + 'ST');
            take('ST', line);
            msg = h3Fill(line, { name: person, n, n1: n + 1 }, date + person);
          } else {
            const recent = st.eve[person] || [];
            const line = pickFresh(copy.E, recent, date + person, setLastOf(person), date);
            st.eve[person] = recent.concat(line.id).slice(-40);
            if (line.set) setLastOf(person)[line.set] = date;
            changed = true;
            msg = h3Fill(line, { name: person }, date + person);
          }
        } else if (job === 'h3recap') {
          const kind = recap.days === 7 ? 'perfect' : recap.days < 2 ? 'quiet' : 'regular';
          const pool = copy.RC.filter(l => (l.tags || []).includes(kind));
          const line = pickFresh(pool.length ? pool : copy.RC, mem.RC, date + 'RC');
          take('RC', line);
          msg = h3Fill(line, { name: person, days: recap.days, brews: recap.brews, rx: recap.rx }, date);
        } else if (job === 'h3vote') {
          const nextWeek = h3Add(date, 7 - h3Wd(date));
          const v = (await readKey('h3-vote-' + person)) || {};
          if (v[nextWeek]) { finish(); continue; }
          const line = pickFresh(copy.V, mem.V, date + person + 'V');
          take('V', line);
          msg = h3Fill(line, { name: person }, date + person);
        } else {
          const line = pickFresh(copy.R, mem.R, date + 'R');
          take('R', line);
          msg = h3Fill(line, { name: person, habit: H3_VOTE_NAMES[winner] || winner }, date);
        }
        const tok = await readRaw('recal-fcm-token:' + person);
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

  const oneOffWindow = (ptHour === 7 && pacificMinute(now) >= 30) || (ptHour >= 8 && ptHour < 12);
  if (date === ONE_OFF_LAUREN.date && oneOffWindow) await guard('oneOffLauren', async () => {
    st.oneOff = st.oneOff || {};
    if (st.oneOff.laurenBirth) return;
    const who = ONE_OFF_LAUREN.person;
    if (!(await prefsOf(who)).activity) { console.log(who, 'has Coven activity off, one-time push skipped.'); st.oneOff.laurenBirth = 'off'; changed = true; return; }
    const tok = await readRaw('recal-fcm-token:' + who);
    if (!tok) { console.log('No device token for', who, ', one-time push skipped.'); st.oneOff.laurenBirth = 'no-token'; changed = true; return; }
    st.oneOff.laurenBirth = 'sent';
    try { await saveState(); } catch (e) { delete st.oneOff.laurenBirth; console.error('oneOffLauren could not save state, not sending:', e && e.message); return; }
    await send([{ person: who, msg: { ...ONE_OFF_LAUREN.msg }, tok, job: 'oneOffLauren' }]);
  });

  if (date === ONE_OFF_KELLYE.date && ptHour >= 10 && ptHour < 12) await guard('oneOffKellye', async () => {
    st.oneOff = st.oneOff || {};
    if (st.oneOff.kellyeClaim) return;
    const who = ONE_OFF_KELLYE.person;
    if (!(await prefsOf(who)).activity) { console.log(who, 'has Coven activity off, one-time push skipped.'); st.oneOff.kellyeClaim = 'off'; changed = true; return; }
    const tok = await readRaw('recal-fcm-token:' + who);
    if (!tok) { console.log('No device token for', who, ', one-time push skipped.'); st.oneOff.kellyeClaim = 'no-token'; changed = true; return; }
    st.oneOff.kellyeClaim = 'sent';
    try { await saveState(); } catch (e) { delete st.oneOff.kellyeClaim; console.error('oneOffKellye could not save state, not sending:', e && e.message); return; }
    await send([{ person: who, msg: { ...ONE_OFF_KELLYE.msg }, tok, job: 'oneOffKellye' }]);
  });

  await guard('oneOffNinaTest', async () => {
    st.oneOff = st.oneOff || {};
    if (st.oneOff.ninaTest) return;
    const who = ONE_OFF_NINA_TEST.person;
    if (!(await prefsOf(who)).activity) { console.log(who, 'has Coven activity off, test push skipped.'); st.oneOff.ninaTest = 'off'; changed = true; return; }
    const tok = await readRaw('recal-fcm-token:' + who);
    if (!tok) { console.log('No device token for', who, ', test push skipped.'); st.oneOff.ninaTest = 'no-token'; changed = true; return; }
    st.oneOff.ninaTest = 'sent';
    try { await saveState(); } catch (e) { delete st.oneOff.ninaTest; console.error('oneOffNinaTest could not save state, not sending:', e && e.message); return; }
    await send([{ person: who, msg: { ...ONE_OFF_NINA_TEST.msg }, tok, job: 'oneOffNinaTest' }]);
  });

  if (fetched) await guard('h3social', async () => {
    const r = await socialEvents(st, date, now, prefsOf);
    if (r.changedOnly) { changed = true; return; }
    if (!r.outbox.length) { if (r.changed) changed = true; return; }
    try { await saveState(); } catch (e) { console.error('social could not save state, not sending:', e && e.message); r.rollback(); return; }
    await send(r.outbox);
  });

  if (changed) { try { await saveState(); } catch (e) { console.error('h3 state save failed', e && e.message); } }
  return { sent };
}

// Finds what happened since the last run and builds the pushes. State lives in st.soc. The very first run only
// records what already exists, so nobody gets a flood of old news.
async function socialEvents(st, date, now, prefsOf) {
  const copy = await loadCopy();
  const habitsBy = {}, logBy = {}, votesBy = {}, rxBy = {}, qaBy = {}, curBy = {}, shrBy = {}, picBy = {}, vibeBy = {};
  for (const p of PEOPLE) {
    habitsBy[p] = (await readKey('h3-habits-' + p)) || {};
    logBy[p] = (await readKey('h3-log-' + p)) || {};
    votesBy[p] = (await readKey('h3-vote-' + p)) || {};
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
  // Live reactions as reactor|post|kind.
  const liveRx = new Set();
  for (const r of PEOPLE) for (const [post, ks] of Object.entries(rxBy[r] || {})) for (const [k, on] of Object.entries(ks || {})) if (on && RX_GLYPH[k]) liveRx.add(r + '|' + post + '|' + k);
  const latestAt = arr => arr.reduce((m, x) => (x && x.at && String(x.at) > m ? String(x.at) : m), '');
  const groupIds = () => { const s = []; for (const p of PEOPLE) for (const h of list(p)) if (h.shared && h.groupOwner === p && h.groupId === h.id) s.push(h.id); return s; };
  if (first) {
    soc.init = true;
    soc.rxSeen = Array.from(liveRx);
    soc.rxPend = {};
    soc.qa = { date, done: PEOPLE.filter(p => qaBy[p][date]) };
    soc.day = { date, in: PEOPLE.filter(p => h3Showed(list(p), logBy[p], date, votesBy)), all: PEOPLE.every(p => h3Showed(list(p), logBy[p], date, votesBy)) };
    soc.mile = { date, done: [] };
    for (const p of PEOPLE) for (const h of list(p)) if (!h.perWeek && h3Done(h, logBy[p], date)) soc.mile.done.push(p + '|' + h.id);
    soc.curAt = {}; soc.shrAt = {};
    for (const p of PEOPLE) { soc.curAt[p] = latestAt(curBy[p].hist || []); soc.shrAt[p] = latestAt(shrBy[p]); }
    soc.grp = groupIds();
    console.log('h3 social: first run, marked what exists as seen.');
    return { outbox: [], changedOnly: true };
  }
  const events = []; // {to: [people], msg, key}
  const others = p => PEOPLE.filter(x => x !== p && active(x));
  const mem = st.socMem = st.socMem || {};
  const pickG = (g, seed, filter) => { const pool = filter ? copy[g].filter(filter) : copy[g]; const line = pickFresh(pool.length ? pool : copy[g], mem[g], seed); mem[g] = (mem[g] || []).concat(line.id).slice(-40); return line; };

  // Matching vibes: titles and bodies rotate separately, and each is used up before it comes round again.
  const pickPair = (g, seed) => {
    const one = (field, k) => {
      const pool = [...new Set(copy[g].map(l => l[field]))].map(x => ({ id: x }));
      const got = pickFresh(pool, mem[k], seed + k).id;
      mem[k] = (mem[k] || []).concat(got).slice(-pool.length);
      return got;
    };
    return { title: one('title', g + 't'), body: one('body', g + 'b') };
  };

  // Day rollover for the per-day records.
  if (!soc.day || soc.day.date !== date) soc.day = { date, in: [], all: false };
  if (!soc.qa || soc.qa.date !== date) soc.qa = { date, done: [] };
  if (!soc.mile || soc.mile.date !== date) soc.mile = { date, done: [] };

  // Friend showed up, and all four showed up.
  const showedNow = {};
  for (const p of PEOPLE) showedNow[p] = h3Showed(list(p), logBy[p], date, votesBy);
  const allNow = PEOPLE.every(p => showedNow[p]);
  if (allNow && !soc.day.all) {
    soc.day.all = true;
    const line = pickG('ALL', date + 'ALL');
    events.push({ to: PEOPLE.filter(active), msg: h3Fill(line, {}, date), job: 'all' });
  }
  for (const p of PEOPLE) {
    if (!showedNow[p] || soc.day.in.includes(p)) continue;
    soc.day.in.push(p);
    if (allNow && events.some(e => e.job === 'all')) continue; // the all-four push covers the last one in
    const line = pickG('IN', date + p + 'IN');
    events.push({ to: others(p), msg: h3Fill(line, { who: p, habit: showedNow[p] }, date + p), job: 'in', activity: true });
  }

  // Milestones: private to her for any daily habit, plus the coven for shared ones (same line as the Tea post).
  for (const p of PEOPLE) for (const h of list(p)) {
    if (h.perWeek || !h3Done(h, logBy[p], date)) continue;
    const key = p + '|' + h.id;
    if (soc.mile.done.includes(key)) continue;
    soc.mile.done.push(key);
    const n = h3StreakAt(h, logBy[p], date);
    if (![7, 14, 30].includes(n)) continue;
    const mp = pickG('MP', date + key, l => (l.tags || []).includes('d' + n));
    events.push({ to: [p], msg: h3Fill(mp, { name: p, habit: h.name, n }, date + key), job: 'mile' });
    if (h.shared) {
      const cm = copy.CM.filter(l => (l.tags || []).includes('d' + n));
      const line = h3Pick(cm, p + h.id + n); // same pick as the app's feed
      events.push({ to: others(p), msg: h3Fill(line, { who: p, habit: h.name, n }, date + key), job: 'covenmile', activity: true, target: 'post:' + safeKey('f:' + p + ':' + h.id + ':' + date) });
    }
  }

  // Brew answers: to everyone who answered earlier today.
  for (const p of PEOPLE) {
    const a = qaBy[p][date];
    if (!a || soc.qa.done.includes(p)) continue;
    const earlier = soc.qa.done.filter(x => x !== p && active(x));
    soc.qa.done.push(p);
    if (!earlier.length) continue;
    const line = pickG('QA', date + p + 'QA');
    events.push({ to: earlier, msg: h3Fill(line, { who: p, answer: trunc(a.t, 120) }, date + p), job: 'brewanswer', activity: true, who: p });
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
      const line = pickG('SR', p + s.id);
      events.push({ to: others(p), msg: h3Fill(line, { who: p, label }, p + s.id), job: 'share', activity: true, target: 'post:' + safeKey('sh:' + p + ':' + s.id), shid: p + '|' + s.id });
    }
    const hist = (curBy[p].hist || []).filter(h => h && h.at && String(h.at) > (soc.curAt[p] || ''));
    if (hist.length) {
      soc.curAt[p] = latestAt(hist.concat([{ at: soc.curAt[p] }]));
      const h = hist.sort((a, b) => String(a.at).localeCompare(String(b.at)))[hist.length - 1];
      const pool = copy.CU.filter(l => (l.tags || []).includes(h.f));
      if (pool.length && h.t) {
        const id = 'cur:' + p + ':' + h.at;
        const line = h3Pick(pool, id); // same pick as the app's feed
        events.push({ to: others(p), msg: h3Fill(line, { who: p, value: trunc(h.t, 120) }, id), job: 'currently', activity: true, target: 'post:' + safeKey(id) });
      }
    }
  }

  // Tags (Dec 9, 2026): a photo, brew answer or shared read with tg:[names] pushes each tagged person once, under her
  // (a photo's ta is when its tags were last edited, so a tag added days later still counts as fresh)
  // Reactions and comments switch. Keys are kind|author|item|person, so a name added later pushes only her. The first run
  // after this shipped only records what exists. A tagged friend gets the tag push in place of the plain answer or read push.
  // Comment tags go out with the comments job.
  const liveTg = new Map();
  for (const p of PEOPLE) {
    for (const [id, m] of Object.entries(picBy[p] || {})) if (m && m.sh && Array.isArray(m.tg)) for (const x of m.tg) liveTg.set('pic|' + p + '|' + id + '|' + x, { p, x, at: Math.max(+m.at || 0, +m.ta || 0), where: 'a photo', target: 'post:' + safeKey('pic:' + p + ':' + id) });
    for (const [k, a] of Object.entries(qaBy[p] || {})) if (a && Array.isArray(a.tg)) for (const x of a.tg) liveTg.set('qa|' + p + '|' + k + '|' + x, { p, x, at: +a.at || 0, where: 'her brew answer', target: 'post:' + safeKey('qa:' + k), qa: k });
    for (const s of shrBy[p]) if (s && s.id && Array.isArray(s.tg)) for (const x of s.tg) liveTg.set('sh|' + p + '|' + s.id + '|' + x, { p, x, at: Date.parse(s.at) || 0, where: 'a read', target: 'post:' + safeKey('sh:' + p + ':' + s.id), shid: p + '|' + s.id });
  }
  if (!soc.tgInit) { soc.tgInit = true; soc.tgSeen = Array.from(liveTg.keys()); }
  else {
    const tseen = new Set(soc.tgSeen || []);
    for (const [key, t] of liveTg) {
      if (tseen.has(key)) continue;
      tseen.add(key);
      if (!PEOPLE.includes(t.x) || t.x === t.p || now.getTime() - t.at > 6 * 3600 * 1000) continue;
      const line = pickG('TG', key);
      events.push({ to: [t.x], msg: h3Fill(line, { who: t.p, where: t.where }, key), job: 'tag', pref: 'reactions', target: t.target });
      for (const e of events) {
        if (t.qa && e.job === 'brewanswer' && e.who === t.p && t.qa === date) e.to = e.to.filter(x => x !== t.x);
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
  const vibeKeys = [];
  for (const p of PEOPLE) for (const e of vibeBy[p]) { vibeKeys.push(p + '|' + e.id); if (e.tw) vibeKeys.push(p + '|' + e.id + '|' + e.tw); }
  if (!soc.vbInit) { soc.vbInit = true; soc.vbSeen = vibeKeys; }
  else {
    const vseen = new Set(soc.vbSeen || []);
    const same = t => String(t || '').trim().toLowerCase().replace(/[\s.!?…]+$/, '').replace(/\s+/g, ' ');
    for (const p of PEOPLE) {
      const e = vibeBy[p][vibeBy[p].length - 1];
      if (!e || e.x || now.getTime() - (+e.at || 0) < VIBE_HOLD) continue;
      const key = p + '|' + e.id, twKey = e.tw ? key + '|' + e.tw : null;
      const twin = twKey && !vseen.has(twKey) && PEOPLE.includes(e.tw) && e.tw !== p;
      if (!twin && vseen.has(key)) continue;
      vseen.add(key); if (twKey) vseen.add(twKey);
      if (now.getTime() - (+e.at || 0) > 6 * 3600 * 1000) continue;
      const vibe = trunc(String(e.t), 60).replace(/[.\s]+$/, ''), target = 'post:' + safeKey('vb:' + p + ':' + e.id);
      if (twin) {
        const matching = PEOPLE.filter(x => { const v = vibeBy[x][vibeBy[x].length - 1]; return v && !v.x && +v.at <= +e.at && now.getTime() - (+v.at || 0) < 86400000 && same(v.t) === same(e.t); }).length; // counted as of this post, so two quick matches do not both announce three
        const n = Math.max(2, matching), vars = { who: p, twin: e.tw, n: NUM_WORD[n] || n };
        const send = (g, to) => events.push({ to, msg: h3Fill(pickPair(g, key), vars, key), job: 'twin', pref: 'vibe', target });
        if (n === 2) { send('VY', [e.tw]); send('VA', others(p).filter(x => x !== e.tw)); }
        else send(n === 3 ? 'V3' : n === 4 ? 'V4' : 'V5', others(p));
      } else {
        const line = pickG('VB', key);
        events.push({ to: others(p), msg: h3Fill(line, { who: p, vibe }, key), job: 'vibe', pref: 'vibe', target });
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
    events.push({ to: others(p), msg: h3Fill(line, { who: p, habit: h.name }, h.id), job: 'group', activity: true });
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
    if (!info || info.owner === reactor || !active(info.owner)) continue;
    (byOwner[info.owner] = byOwner[info.owner] || []).push({ reactor, post, k, noun: info.noun });
  }
  soc.rxSeen = Array.from(seen).filter(id => liveRx.has(id));
  for (const [owner, items] of Object.entries(byOwner)) {
    const posts = uniq(items.map(i => i.post));
    const target = posts.length === 1 ? 'post:' + safeKey(posts[0]) : 'tea';
    let msg;
    if (items.length === 1) {
      const it = items[0];
      const line = pickG('RX', date + owner + it.post + it.k, l => (l.tags || []).includes(it.k));
      msg = h3Fill(line, { who: it.reactor, post: it.noun }, it.post + it.k);
    } else { // wording for several at once
      const what = posts.length === 1 ? 'your ' + items[0].noun : `${posts.length} of your posts`;
      msg = { title: `${joinNames(uniq(items.map(i => i.reactor)))} reacted ${uniq(items.map(i => RX_GLYPH[i.k])).join(' ')}`, body: `On ${what}. The coven sees you, and it’s being weird about how good you are.` };
    }
    events.push({ to: [owner], msg, job: 'reaction', pref: 'reactions', target });
  }

  // Build the outbox: one push per person per event, respecting her switches (Coven activity, or Reactions and comments for reactions) and the call budget.
  const outbox = [];
  for (const e of events) for (const person of uniq(e.to)) {
    if (!active(person)) continue;
    if (e.activity && !(await prefsOf(person)).activity) continue;
    if (e.pref && (await prefsOf(person))[e.pref] === false) continue; // reactions use the Reactions and comments switch, like comments
    const tok = await readRaw('recal-fcm-token:' + person);
    if (!tok) continue;
    outbox.push({ person, tok, job: 'h3' + e.job, msg: e.target ? { ...e.msg, target: e.target } : e.msg });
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
    const st = (await readKey(H3C_STATE_KEY)) || {};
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
      await writeKey(H3C_STATE_KEY, { init: true, seen: Array.from(live.keys()) }, true);
      console.log('h3 comments baseline: marked', live.size, 'existing comments as seen.');
      return;
    }
    const seen = new Set(st.seen || []);
    const before = seen.size;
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
      for (const r of recipients) (byPerson[r] = byPerson[r] || []).push({ uid, author: c.author, eventKey: c.eventKey, t: c.t, owner, noun: h3Noun(c.eventKey), role: c.tg.includes(r) ? 'tag' : r === owner ? 'owner' : 'also' });
    }
    const kept = Array.from(seen).filter(u => live.has(u));
    const changed = seen.size !== before || kept.length !== seen.size;
    const outbox = [];
    for (const [person, items] of Object.entries(byPerson)) {
      const prefs = Object.assign({ reactions: true }, (await readKey('recal-notif-prefs:' + person)) || {});
      if (!prefs.reactions) continue;
      const tok = await readRaw('recal-fcm-token:' + person);
      if (!tok) continue;
      const tagged = items.find(i => i.role === 'tag');
      if (tagged) { // being tagged wins: the tag push, about that comment's post
        const copy = await loadCopy();
        outbox.push({ person, tok, msg: { ...h3Fill(h3Pick(copy.TG, tagged.uid + person), { who: tagged.author, where: 'a comment' }, tagged.uid + person), target: 'post:' + tagged.eventKey, k: 'tag' } });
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
    if (changed) await writeKey(H3C_STATE_KEY, { init: true, seen: kept, ...(tally.sent ? { sent: tally.sent } : {}) }, true); // claim before sending
    if (!outbox.length) return;
    const token = await getAccessToken(env);
    for (const { person, tok, msg } of outbox) {
      try { await sendPush(env, token, tok, msg); sent.push({ owner: person, job: 'h3comments', ...msg }); }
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
  if (!_tokenP) _tokenP = fetchAccessToken(env).catch(e => { _tokenP = null; throw e; });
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
    // Database scopes too (two groups, Dec 2026): the same token will read the signed-in-only paths once the coven
    // moves there (step 6). Nothing uses them yet, and it costs no extra call.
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
async function sendPush(env, accessToken, deviceToken, msg) {
  const sa = JSON.parse(env.FIREBASE_SERVICE_ACCOUNT);
  const r = await bfetch(`https://fcm.googleapis.com/v1/projects/${sa.project_id}/messages:send`, {
    method: 'POST',
    headers: { 'authorization': 'Bearer ' + accessToken, 'content-type': 'application/json' },
    body: JSON.stringify({ message: { token: deviceToken, data: { title: msg.title, body: msg.body, ...(msg.target ? { target: String(msg.target) } : {}), ...(msg.k ? { k: pushKind(msg.k) } : {}) } } })
  });
  if (!r.ok) throw new Error('fcm ' + r.status + ' ' + (await r.text()).slice(0, 200));
}
