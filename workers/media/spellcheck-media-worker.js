// Spell Check media search proxy.
// Three endpoints, all take a ?q= query string:
//   GET /spotify?q=...      -> best-matching track from Spotify
//   GET /tmdb?q=...         -> best-matching movie or TV show from TMDb
//   GET /googlebooks?q=...  -> best-matching book from Google Books
//
// Add &list=1 to any of them to get up to 5 matches instead of one, as
// { results: [...] }, so the app can show a picker. Without it the answer is
// unchanged: { result: {...} or null }. Older copies of the app rely on that.
//
// Needs four secrets set in the Worker's Settings > Variables and Secrets:
//   SPOTIFY_CLIENT_ID
//   SPOTIFY_CLIENT_SECRET
//   TMDB_API_KEY
//   GOOGLE_BOOKS_API_KEY
//
// Lockdown (Dec 2026): it only answers the web app and the iPhone app, each address on
// the internet gets a limited number of searches a minute, and repeat searches
// are answered from a cache so they never reach Spotify, TMDb or Google twice.
// A script can fake the Origin header, so the Origin check stops other websites,
// and the limit and the cache stop anyone from running the quotas down fast.

// The web app, and the iPhone app, which sends its own name because it has no web address.
const ALLOWED_ORIGINS = ["https://ninaprojects.github.io", "app://com.ninaprojects.spellcheck"];
const MAX_QUERY = 100;            // characters; longer searches are refused
const RATE_LIMIT = 30;            // searches a minute per address, per Cloudflare instance
const RATE_WINDOW_MS = 60 * 1000;
const CACHE_SECONDS = 24 * 60 * 60;
const MEMO_MAX = 500;             // remembered answers per instance

function corsHeaders(origin) {
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Vary": "Origin",
  };
}

function jsonResponse(data, status = 200, origin = ALLOWED_ORIGINS[0]) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...corsHeaders(origin) },
  });
}

// Searches per address in the current minute. Kept in memory, so each Cloudflare
// instance counts on its own: a blunt limit, but it costs nothing and needs no setup.
const hits = new Map();
function overLimit(ip, now = Date.now()) {
  if (hits.size > 5000) hits.clear();
  const h = hits.get(ip);
  if (!h || now - h.start >= RATE_WINDOW_MS) { hits.set(ip, { start: now, n: 1 }); return false; }
  h.n += 1;
  return h.n > RATE_LIMIT;
}

// Answers remembered in memory for a day, plus Cloudflare's cache where it is available.
const memo = new Map();
function memoGet(key, now = Date.now()) {
  const m = memo.get(key);
  if (!m) return null;
  if (now - m.at > CACHE_SECONDS * 1000) { memo.delete(key); return null; }
  return m.body;
}
function memoSet(key, body, now = Date.now()) {
  if (memo.size >= MEMO_MAX) memo.delete(memo.keys().next().value);
  memo.set(key, { at: now, body });
}
const edgeCache = () => (typeof caches !== "undefined" && caches.default) ? caches.default : null;

// Cached in module scope, so it survives across requests on a warm
// isolate and avoids re-authenticating with Spotify every single call.
// Worst case it just re-fetches, no harm done.
let cachedSpotifyToken = null;
let cachedSpotifyTokenExpiry = 0;

async function getSpotifyToken(env) {
  const now = Date.now();
  if (cachedSpotifyToken && now < cachedSpotifyTokenExpiry) {
    return cachedSpotifyToken;
  }
  const creds = btoa(`${env.SPOTIFY_CLIENT_ID}:${env.SPOTIFY_CLIENT_SECRET}`);
  const res = await fetch("https://accounts.spotify.com/api/token", {
    method: "POST",
    headers: {
      "Authorization": `Basic ${creds}`,
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: "grant_type=client_credentials",
  });
  if (!res.ok) throw new Error(`Spotify token request failed: ${res.status}`);
  const data = await res.json();
  cachedSpotifyToken = data.access_token;
  cachedSpotifyTokenExpiry = now + (data.expires_in - 60) * 1000;
  return cachedSpotifyToken;
}

async function searchSpotifyList(query, env, limit) {
  const token = await getSpotifyToken(env);
  const url = `https://api.spotify.com/v1/search?q=${encodeURIComponent(query)}&type=track&limit=${limit}`;
  const res = await fetch(url, { headers: { "Authorization": `Bearer ${token}` } });
  if (!res.ok) throw new Error(`Spotify search failed: ${res.status}`);
  const data = await res.json();
  const tracks = (data.tracks && data.tracks.items) || [];
  return tracks.slice(0, limit).map(track => ({
    title: track.name,
    subtitle: (track.artists || []).map(a => a.name).join(", "),
    url: track.external_urls && track.external_urls.spotify,
    image: (track.album && track.album.images && track.album.images[0]) ? track.album.images[0].url : null,
  }));
}

async function searchGoogleBooksList(query, env, limit) {
  // A key gives you your own quota instead of sharing Cloudflare's pool,
  // which is what was causing the 429 errors. Falls back to unauthenticated
  // if the key's ever missing, just at the old lower, shared rate limit.
  const keyParam = env.GOOGLE_BOOKS_API_KEY ? `&key=${env.GOOGLE_BOOKS_API_KEY}` : "";
  const url = `https://www.googleapis.com/books/v1/volumes?q=${encodeURIComponent(query)}&maxResults=${limit}${keyParam}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Google Books search failed: ${res.status}`);
  const data = await res.json();
  return (data.items || []).slice(0, limit).map(item => {
    const info = item.volumeInfo || {};
    const authors = info.authors ? info.authors.join(", ") : null;
    // Google sometimes returns http:// thumbnails, force https so they
    // don't get blocked by the page loading over https.
    const thumb = info.imageLinks && (info.imageLinks.thumbnail || info.imageLinks.smallThumbnail);
    // The year only helps when choosing between several books, so the single-match answer stays as it was.
    const year = (limit > 1 && info.publishedDate) ? String(info.publishedDate).slice(0, 4) : null;
    return {
      title: info.title || query,
      subtitle: [authors || "Book", year].filter(Boolean).join(", "),
      url: info.infoLink || info.previewLink || `https://books.google.com/books?id=${item.id}`,
      image: thumb ? thumb.replace(/^http:/, "https:") : null,
    };
  });
}

async function searchTmdbList(query, env, limit) {
  const url = `https://api.themoviedb.org/3/search/multi?api_key=${env.TMDB_API_KEY}&query=${encodeURIComponent(query)}&include_adult=false`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`TMDb search failed: ${res.status}`);
  const data = await res.json();
  // Movies and shows only (the multi search also returns people).
  return (data.results || [])
    .filter(r => r.media_type === "movie" || r.media_type === "tv")
    .slice(0, limit)
    .map(match => {
      const isMovie = match.media_type === "movie";
      const title = isMovie ? match.title : match.name;
      const dateStr = isMovie ? match.release_date : match.first_air_date;
      const year = dateStr ? dateStr.slice(0, 4) : null;
      return {
        title: year ? `${title} (${year})` : title,
        subtitle: isMovie ? "Movie" : "TV Show",
        url: `https://www.themoviedb.org/${match.media_type}/${match.id}`,
        image: match.poster_path ? `https://image.tmdb.org/t/p/w200${match.poster_path}` : null,
      };
    });
}

const LIST_SIZE = 5;
const SEARCHES = { "/spotify": searchSpotifyList, "/tmdb": searchTmdbList, "/googlebooks": searchGoogleBooksList };

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const origin = request.headers.get("Origin") || "";

    // Only the app may use this. Browsers always send Origin on the app's searches.
    if (!ALLOWED_ORIGINS.includes(origin)) {
      return new Response(JSON.stringify({ error: "Not allowed" }), { status: 403, headers: { "Content-Type": "application/json" } });
    }

    if (request.method === "OPTIONS") {
      return new Response(null, { headers: corsHeaders(origin) });
    }
    if (request.method !== "GET") {
      return jsonResponse({ error: "Method not allowed" }, 405, origin);
    }

    const query = (url.searchParams.get("q") || "").trim();
    if (!query) {
      return jsonResponse({ error: "Missing q parameter" }, 400, origin);
    }
    if (query.length > MAX_QUERY) {
      return jsonResponse({ error: "Search is too long" }, 400, origin);
    }

    const search = SEARCHES[url.pathname];
    if (!search) {
      return jsonResponse({ error: "Unknown endpoint" }, 404, origin);
    }
    const list = url.searchParams.get("list") === "1";

    // Repeat searches come from the cache and do not count toward the limit.
    const key = url.pathname + "|" + (list ? "list" : "one") + "|" + query.toLowerCase();
    const cacheReq = new Request("https://media-cache.spellcheck.invalid/" + encodeURIComponent(key));
    const remembered = memoGet(key);
    if (remembered) return jsonResponse(remembered, 200, origin);
    const cache = edgeCache();
    if (cache) {
      try {
        const hit = await cache.match(cacheReq);
        if (hit) {
          const body = await hit.json();
          memoSet(key, body);
          return jsonResponse(body, 200, origin);
        }
      } catch (e) { /* the cache is a bonus, never a reason to fail */ }
    }

    const ip = request.headers.get("CF-Connecting-IP") || "unknown";
    if (overLimit(ip)) {
      return jsonResponse({ error: "Too many searches, try again in a minute" }, 429, origin);
    }

    try {
      let body;
      if (list) {
        body = { results: await search(query, env, LIST_SIZE) };
      } else {
        // The original single-match answer, exactly as before.
        const first = (await search(query, env, 1))[0];
        body = { result: first || null };
      }
      memoSet(key, body);
      if (cache) {
        const put = cache.put(cacheReq, new Response(JSON.stringify(body), {
          headers: { "Content-Type": "application/json", "Cache-Control": `max-age=${CACHE_SECONDS}` },
        })).catch(() => {});
        if (ctx && ctx.waitUntil) ctx.waitUntil(put);
      }
      return jsonResponse(body, 200, origin);
    } catch (err) {
      return jsonResponse({ error: err.message }, 500, origin);
    }
  },
};
