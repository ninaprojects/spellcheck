// Stored script injection (Dec 16, 2026): runs the real index.html script in Node with stand-in browser parts, fills the
// database cache with hostile values (habit fields, logged amounts, ids, names, a profile photo address, odd links) and
// checks every screen draws them as plain text. Nothing here needs an install or touches the real database.
// Run:  node tests/escape_test.mjs
import fs from 'fs';
import vm from 'vm';
import path from 'path';
import { fileURLToPath } from 'url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const html = fs.readFileSync(process.env.SPELLCHECK_APP || path.join(HERE, '..', 'index.html'), 'utf8');
const src = html.match(/<script(?![^>]*src)[^>]*>([\s\S]*?)<\/script>/)[1];

const P = '<img id=pwn src=x onerror=alert(1)>';
const F = 'Ky<img id=pwn src=x onerror=alert(1)>';
function stub(name) {
  const f = function () { return stub(name + '()'); };
  return new Proxy(f, {
    get(t, k) {
      if (k === Symbol.toPrimitive) return () => '';
      if (k === 'then') return undefined;
      if (k === 'fonts') return undefined; // the invite page waits on document.fonts.ready, and there are no fonts here
      if (k === 'length') return 0;
      if (k === 'matches') return false;
      return stub(name + '.' + String(k));
    },
    set() { return true; }, apply() { return stub(name + '()'); }, construct() { return stub('new ' + name); },
  });
}
const store = {};
const ls = { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; }, key: () => null, length: 0 };
const sb = {
  console: { log() {}, warn() {}, error() {}, info() {} }, localStorage: ls, sessionStorage: ls,
  setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, requestAnimationFrame: () => 0,
  URL, URLSearchParams, Date, Math, JSON, Promise, Intl, TextEncoder, TextDecoder, structuredClone,
  matchMedia: () => ({ matches: false, addEventListener() {}, addListener() {} }), fetch: () => new Promise(() => {}),
  location: { hash: '', search: '', href: 'https://x/', pathname: '/', replace() {}, reload() {} }, history: { replaceState() {}, pushState() {} },
  navigator: { userAgent: 'node', standalone: false }, document: stub('document'), firebase: undefined,
  Notification: { permission: 'default', requestPermission: () => Promise.resolve('default') },
  addEventListener() {}, removeEventListener() {}, Image: function () {}, getComputedStyle: () => stub('cs'),
  innerWidth: 390, innerHeight: 844, devicePixelRatio: 2, screen: { width: 390, height: 844 }, performance: { now: () => 0 },
  scrollTo() {}, scrollY: 0, visualViewport: null,
};
sb.window = sb; sb.self = sb; sb.globalThis = sb;
vm.createContext(sb);
vm.runInContext(src + `
;globalThis.__T={cleanName,avatarInner,habitTile,habitCardRow,feedItem,D,setPeople,set me(v){me=v},todayK,
  V:{viewToday,viewDetail,viewEdit,viewHabits,viewCharms,viewStandings,viewGate,viewCoven,viewMe,viewPerson,viewSky}};`, sb, { timeout: 20000 });
const T = sb.__T;

let n = 0, fails = 0;
function check(name, ok, detail = '') { n++; if (ok) console.log('PASS ' + name); else { fails++; console.log('FAIL ' + name + (detail ? ' ' + String(detail).slice(0, 240) : '')); } }
const bad = h => /<img id=pwn/i.test(h);
const near = h => { const i = h.search(/<img id=pwn/i); return i < 0 ? '' : h.slice(Math.max(0, i - 160), i + 40); };

T.me = 'Nina';
const t = T.todayK();
const weekly = { id: 'a"' + P, name: 'Walk', type: 'yesno', days: [1, 1, 1, 1, 1, 1, 1], shared: true, created: 1, createdDay: '2026-11-01', perWeek: P };
const num = { id: 'w' + P, name: 'Water', type: 'number', target: P, step: P, unit: 'oz', days: [1, 1, 1, 1, 1, 1, 1], shared: true, created: 2, createdDay: '2026-11-01' };
T.D.habits.Nina = { [weekly.id]: weekly, [num.id]: num };
T.D.log.Nina = { [t]: { [num.id]: P } };

for (const [nm, fn] of [['card, times a week', () => T.habitTile(weekly, 0)], ['card, number', () => T.habitTile(num, 0)],
  ['group card', () => T.habitTile(weekly, 0, true)], ['group card, number', () => T.habitTile(num, 0, true)],
  ['habit row', () => T.habitCardRow(weekly)], ['habit row, number', () => T.habitCardRow(num)]]) {
  const h = fn();
  check(nm + ' draws hostile values as text', !bad(h) && h.includes('&lt;img id=pwn'), near(h));
}
check('Tea Join button escapes the habit id', !bad(T.feedItem({ text: '\u0001 started a habit.', who: 'Nina', id: 'q', at: t, join: { id: P, groupOwner: 'Lauren', groupId: 'g' } })));
check('names lose < > " and control characters', T.cleanName(' <b>Ky"la</b>\u0007 ') === 'bKyla/b', T.cleanName(' <b>Ky"la</b>\u0007 '));
check('names keep apostrophes', T.cleanName("D'Angelo") === "D'Angelo");
T.D.photo.Nina = { d: 'https://example.com/t.gif' };
check('a profile photo must be an image file, not an outside address', !/<img/.test(T.avatarInner('Nina')), T.avatarInner('Nina'));
T.D.photo.Nina = { d: 'data:image/jpeg;base64,AAAA' };
check('a real profile photo still shows', /<img src="data:image\/jpeg/.test(T.avatarInner('Nina')));
T.D.photo.Nina = {};

// whole screens, with friends' hostile habits and a friend whose name carries markup
T.setPeople(['Nina', 'Lauren', F]);
T.D.habits.Lauren = {
  g1: { id: 'g1' + P, name: 'Group walk', type: 'yesno', days: [1, 1, 1, 1, 1, 1, 1], shared: true, created: 3, createdDay: '2026-11-01', groupId: 'g1' + P, groupOwner: 'Lauren' },
  w2: { id: 'w2' + P, name: 'Stretch', type: 'yesno', days: [1, 1, 1, 1, 1, 1, 1], shared: true, created: 5, createdDay: '2026-11-01', perWeek: P },
};
T.D.log.Lauren = { [t]: { ['w2' + P]: 1, ['g1' + P]: 1 } };
T.D.habits[F] = { z: { id: 'z', name: 'Read', type: 'yesno', days: [1, 1, 1, 1, 1, 1, 1], shared: true, created: 4, createdDay: '2026-11-01' } };
T.D.log[F] = { [t]: { z: 1 } };
const V = T.V;
for (const [nm, fn] of [['Today', () => V.viewToday()], ['habit page', () => V.viewDetail(weekly.id)], ['habit page, number', () => V.viewDetail(num.id)],
  ['Edit', () => V.viewEdit(weekly.id)], ['Edit, number', () => V.viewEdit(num.id)], ['Habits tab', () => V.viewHabits()],
  ['Charms', () => V.viewCharms(weekly.id)], ['Standings', () => V.viewStandings()], ['who are you', () => V.viewGate()],
  ['The Tea', () => V.viewCoven()], ['Me', () => V.viewMe()], ['a profile', () => V.viewPerson('Lauren')], ['Read your sky', () => V.viewSky()],
  ['Edit, odd link', () => V.viewEdit(P)], ['habit page, odd link', () => V.viewDetail(P)], ['Charms, odd link', () => V.viewCharms(P)],
  ['profile, odd link', () => V.viewPerson(P)], ['profile, odd name', () => V.viewPerson(F)]]) {
  let h; try { h = fn(); } catch (e) { check(nm + ' renders', false, e.message); continue; }
  check(nm + ' has no injected tag', !bad(h), near(h));
}
console.log(`${n} checks, ${fails} failed`);
process.exit(fails ? 1 : 0);
