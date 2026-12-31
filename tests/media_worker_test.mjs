// Tests the media search Worker (workers/media) with fake Spotify, TMDb and Google Books services.
// Run:  node tests/media_worker_test.mjs
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SRC = process.env.SPELLCHECK_MEDIA_WORKER || path.join(HERE, '..', 'workers', 'media', 'spellcheck-media-worker.js');
const code = fs.readFileSync(SRC, 'utf8');
let n = 0;
// Each copy is a fresh module, so its memory (Spotify token, cache, limit counts) starts empty.
const freshWorker = async () => {
  const tmp = path.join(os.tmpdir(), `spellcheck-media-under-test-${process.pid}-${n++}.mjs`);
  fs.writeFileSync(tmp, code);
  return (await import(pathToFileURL(tmp).href)).default;
};

const APP = 'https://ninaprojects.github.io';
const env = { SPOTIFY_CLIENT_ID: 'id', SPOTIFY_CLIENT_SECRET: 'secret', TMDB_API_KEY: 'tmdbkey', GOOGLE_BOOKS_API_KEY: 'gbkey' };
const results = [];
function check(name, ok, detail) { results.push(!!ok); console.log((ok ? 'PASS ' : 'FAIL ') + name + (!ok && detail !== undefined ? '  [' + JSON.stringify(detail) + ']' : '')); }

// ---- fake outside world ----
let seen = [];
let failService = null;
const tmdbResults = [
  { media_type: 'person', name: 'Legends Person', id: 1 },
  { media_type: 'movie', id: 11, title: 'Legends', release_date: '2014-09-11', poster_path: '/m.jpg' },
  { media_type: 'tv', id: 22, name: 'Legends', first_air_date: '2026-05-07', poster_path: '/t.jpg' },
  { media_type: 'tv', id: 33, name: 'Legends', first_air_date: '2014-08-13', poster_path: null },
  { media_type: 'movie', id: 44, title: 'Legends of the Fall', release_date: '1994-12-23', poster_path: '/f.jpg' },
  { media_type: 'tv', id: 55, name: 'Legends of Tomorrow', first_air_date: '2016-01-21', poster_path: '/l.jpg' },
  { media_type: 'movie', id: 66, title: 'Legends Seven', release_date: '2001-01-01', poster_path: '/s.jpg' },
];
const bookItems = Array.from({ length: 7 }, (_, i) => ({
  id: 'b' + i,
  volumeInfo: { title: 'Book ' + i, authors: ['Author ' + i], publishedDate: (2000 + i) + '-05-01', infoLink: 'http://books.example/' + i, imageLinks: { thumbnail: 'http://img.example/' + i + '.jpg' } },
}));
const trackItems = Array.from({ length: 7 }, (_, i) => ({
  name: 'Song ' + i, artists: [{ name: 'Artist ' + i }, { name: 'Guest' }],
  external_urls: { spotify: 'https://open.spotify.com/track/' + i }, album: { images: [{ url: 'https://i.scdn.co/' + i }] },
}));
globalThis.fetch = async (url) => {
  url = String(url); seen.push(url);
  const json = (o, status = 200) => new Response(JSON.stringify(o), { status });
  if (url.startsWith('https://accounts.spotify.com/api/token')) return failService === 'spotify-token' ? json({}, 400) : json({ access_token: 'tok', expires_in: 3600 });
  if (url.startsWith('https://api.spotify.com/v1/search')) {
    if (failService === 'spotify') return json({}, 500);
    const limit = Number(new URL(url).searchParams.get('limit'));
    return json({ tracks: { items: url.includes('nomatch') ? [] : trackItems.slice(0, limit) } });
  }
  if (url.startsWith('https://api.themoviedb.org/3/search/multi')) {
    if (failService === 'tmdb') return json({}, 429);
    return json({ results: url.includes('nomatch') ? [] : tmdbResults });
  }
  if (url.startsWith('https://www.googleapis.com/books/v1/volumes')) {
    if (failService === 'books') return json({}, 429);
    const max = Number(new URL(url).searchParams.get('maxResults'));
    return json({ items: url.includes('nomatch') ? undefined : bookItems.slice(0, max) });
  }
  return json({}, 404);
};
let ipN = 0;
const send = async (W, pathAndQuery, { origin = APP, ip, method = 'GET' } = {}) => {
  seen = [];
  const headers = { 'CF-Connecting-IP': ip || ('10.0.0.' + (++ipN % 250)) };
  if (origin) headers.Origin = origin;
  const r = await W.fetch(new Request('https://spellcheck.example' + pathAndQuery, { method, headers }), env, { waitUntil() {} });
  const text = await r.text();
  let body = null; try { body = JSON.parse(text); } catch {}
  return { status: r.status, body, text, calls: seen.length, cors: r.headers.get('Access-Control-Allow-Origin') };
};

// ---- who may use it ----
{
  const W = await freshWorker();
  const ok = await send(W, '/tmdb?q=Legends');
  check('the app can search, and CORS names the app, not *', ok.status === 200 && ok.cors === APP && ok.body.result, ok);
  for (const [label, origin] of [['no Origin (a script or a typed address)', null], ['another website', 'https://evil.example'], ['a look-alike address', 'https://ninaprojects.github.io.evil.example'], ['http, not https', 'http://ninaprojects.github.io']]) {
    const r = await send(W, '/tmdb?q=Legends', { origin });
    check('refused: ' + label, r.status === 403 && r.calls === 0 && !r.cors, r);
  }
  const phone = await send(W, '/googlebooks?q=harbor&list=1', { origin: 'app://com.ninaprojects.spellcheck' });
  check('the iPhone app is answered', phone.status === 200 && phone.body.results.length === 5, phone);
  for (const bad of ['app://com.ninaprojects.spellcheck.evil', 'com.ninaprojects.spellcheck']) check('refused: ' + bad, (await send(W, '/googlebooks?q=harbor&list=1', { origin: bad })).status === 403);
  const pre = await W.fetch(new Request('https://spellcheck.example/tmdb?q=x', { method: 'OPTIONS', headers: { Origin: APP } }), env);
  check('CORS preflight from the app is answered', pre.status === 200 && pre.headers.get('Access-Control-Allow-Origin') === APP);
  const preBad = await W.fetch(new Request('https://spellcheck.example/tmdb?q=x', { method: 'OPTIONS', headers: { Origin: 'https://evil.example' } }), env);
  check('CORS preflight from elsewhere is refused', preBad.status === 403 && !preBad.headers.get('Access-Control-Allow-Origin'));
  const post = await send(W, '/tmdb?q=x', { method: 'POST' });
  check('only GET searches', post.status === 405, post);
}

// ---- the original single-match answers are unchanged (older copies of the app rely on them) ----
{
  const W = await freshWorker();
  const t = await send(W, '/tmdb?q=Legends');
  check('single tmdb: first movie or show, people skipped', t.status === 200 && t.body.result && t.body.result.title === 'Legends (2014)' && t.body.result.subtitle === 'Movie' && t.body.result.url === 'https://www.themoviedb.org/movie/11' && t.body.result.image === 'https://image.tmdb.org/t/p/w200/m.jpg' && !('results' in t.body), t.body);
  const b = await send(W, '/googlebooks?q=Book');
  check('single books: shape and subtitle unchanged (no year), https thumbnail', b.body.result && b.body.result.title === 'Book 0' && b.body.result.subtitle === 'Author 0' && b.body.result.image === 'https://img.example/0.jpg' && b.body.result.url === 'http://books.example/0' && /maxResults=1(&|$)/.test(seen.join(' ')), b.body);
  const s = await send(W, '/spotify?q=Song');
  check('single spotify: shape unchanged, asks for 1 track', s.body.result && s.body.result.title === 'Song 0' && s.body.result.subtitle === 'Artist 0, Guest' && /limit=1(&|$)/.test(seen.join(' ')), s.body);
  for (const k of ['tmdb', 'googlebooks', 'spotify']) {
    const x = await send(W, '/' + k + '?q=nomatch');
    check('single ' + k + ': no match is { result: null }', x.status === 200 && x.body.result === null, x.body);
  }
}

// ---- list mode (the Currently picker) ----
{
  const W = await freshWorker();
  const t = await send(W, '/tmdb?q=Legends&list=1');
  const r = t.body.results || [];
  check('list tmdb: up to 5, movies and shows only', t.status === 200 && r.length === 5 && r.every(x => x.subtitle === 'Movie' || x.subtitle === 'TV Show'), t.body);
  check('list tmdb: the 2026 show is offered, with its year', r.some(x => x.title === 'Legends (2026)' && x.subtitle === 'TV Show' && x.url === 'https://www.themoviedb.org/tv/22'), r.map(x => x.title));
  check('list tmdb: no poster becomes null', r.find(x => x.title === 'Legends (2014)' && x.subtitle === 'TV Show').image === null, r);
  check('list tmdb: one outside call', t.calls === 1, t.calls);
  const b = await send(W, '/googlebooks?q=Book&list=1');
  check('list books: 5 results, year added', b.body.results.length === 5 && b.body.results[2].subtitle === 'Author 2, 2002' && /maxResults=5(&|$)/.test(seen.join(' ')), b.body);
  const s = await send(W, '/spotify?q=Song&list=1');
  check('list spotify: 5 tracks, artists joined', s.body.results.length === 5 && s.body.results[0].subtitle === 'Artist 0, Guest', s.body);
  for (const k of ['tmdb', 'googlebooks', 'spotify']) {
    const x = await send(W, '/' + k + '?q=nomatch&list=1');
    check('list ' + k + ': no match is an empty list', x.status === 200 && Array.isArray(x.body.results) && x.body.results.length === 0, x.body);
  }
  const odd = await send(W, '/tmdb?q=Legends&list=0');
  check('list=0 behaves like no list', odd.body.result && !('results' in odd.body));
}

// ---- cache: a repeat search never reaches the services twice ----
{
  const W = await freshWorker();
  const a = await send(W, '/tmdb?q=Legends&list=1');
  const b = await send(W, '/tmdb?q=%20legends%20&list=1');
  check('repeat search (any case, extra spaces) is answered from the cache', a.calls === 1 && b.calls === 0 && b.text === a.text, [a.calls, b.calls]);
  const c = await send(W, '/tmdb?q=Legends');
  check('single and list answers are cached separately', c.calls === 1 && c.body.result && !c.body.results, c);
  const d = await send(W, '/spotify?q=Legends&list=1');
  check('each service has its own cache', d.calls >= 1 && d.body.results[0].title === 'Song 0', d.calls);
  failService = 'tmdb';
  const e1 = await send(W, '/tmdb?q=Broken&list=1');
  failService = null;
  const e2 = await send(W, '/tmdb?q=Broken&list=1');
  check('a failed search is not cached, the next try reaches the service', e1.status === 500 && e2.status === 200 && e2.calls === 1, [e1.status, e2.status]);
}

// ---- limit per address ----
{
  const W = await freshWorker();
  let last;
  for (let i = 1; i <= 30; i++) last = await send(W, '/tmdb?q=Legends' + i, { ip: '1.2.3.4' });
  check('30 different searches in a minute are fine', last.status === 200, last.status);
  const over = await send(W, '/tmdb?q=Legends31', { ip: '1.2.3.4' });
  check('the 31st in that minute is refused before any outside call', over.status === 429 && over.calls === 0 && over.cors === APP && typeof over.body.error === 'string', over);
  const other = await send(W, '/tmdb?q=Legends31', { ip: '5.6.7.8' });
  check('another address is not affected', other.status === 200, other.status);
  const cached = await send(W, '/tmdb?q=Legends5', { ip: '1.2.3.4' });
  check('a cached search still answers when over the limit', cached.status === 200 && cached.calls === 0, cached);
}

// ---- errors and odd input ----
{
  const W = await freshWorker();
  for (const [k, svc] of [['tmdb', 'tmdb'], ['googlebooks', 'books'], ['spotify', 'spotify']]) {
    failService = svc;
    const e = await send(W, '/' + k + '?q=x' + svc + '&list=1');
    check('list ' + k + ': an outside failure is a clean 500 with CORS', e.status === 500 && typeof e.body.error === 'string' && e.cors === APP, e);
  }
  failService = 'spotify-token';
  const W2 = await freshWorker();
  check('spotify token failure is a clean 500', (await send(W2, '/spotify?q=x&list=1')).status === 500);
  failService = null;
  check('missing q is a 400', (await send(W, '/tmdb')).status === 400);
  check('blank q is a 400', (await send(W, '/tmdb?q=%20%20&list=1')).status === 400);
  const long = await send(W, '/tmdb?q=' + 'a'.repeat(101));
  check('a search over 100 characters is refused before any outside call', long.status === 400 && long.calls === 0, long);
  check('a 100 character search is fine', (await send(W, '/tmdb?q=' + 'a'.repeat(100))).status === 200);
  check('unknown path is a 404', (await send(W, '/nope?q=x')).status === 404);
  const q = await send(W, '/tmdb?q=' + encodeURIComponent('Legends & "Heroes"') + '&list=1');
  check('odd characters in the search are passed through safely', q.status === 200 && seen[0].includes(encodeURIComponent('Legends & "Heroes"')), seen[0]);
  const W3 = await freshWorker();
  seen = []; await send(W3, '/spotify?q=a&list=1'); await send(W3, '/spotify?q=b&list=1');
  check('spotify token is reused between searches', seen.filter(u => u.includes('accounts.spotify.com')).length === 0, seen);
}

console.log('\n' + results.length + ' checks, ' + results.filter(x => !x).length + ' failed');
process.exit(results.every(Boolean) ? 0 : 1);
