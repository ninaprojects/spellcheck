# Media Worker (spellcheck)

This is the Cloudflare Worker that looks up books, movies, TV shows, and songs for the Currently fields (Reading, Watching, Listening). It keeps the API keys out of the public repo and out of the app.

The file here, `spellcheck-media-worker.js`, is a copy of what is deployed. If the two ever differ, the deployed version is what runs. Check before you edit.

## Where it runs

- Cloudflare dashboard, Workers & Pages, Worker name `spellcheck`.
- Address: `https://spellcheck.nnirema.workers.dev`. The app has this in `MEDIA_WORKER_BASE` in `index.html`.
- It is a separate Worker from the push Worker (`spellcheck-push`). Do not mix them up.
- It has no cron trigger. It only answers requests.

## Endpoints

All three are GET requests with a `?q=` search text (100 characters at most). They return `{ "result": { title, subtitle, url, image } }`, or `{ "result": null }` when nothing matches. Add `&list=1` for up to 5 matches as `{ "results": [...] }`, which is what the Currently picker uses.

- `/spotify?q=` searches tracks.
- `/tmdb?q=` searches movies and TV shows.
- `/googlebooks?q=` searches books.

The app calls these from `index.html` (`MEDIA_BASE`): Reading uses `googlebooks`, Watching uses `tmdb`, Listening uses `spotify`. The Round 2 archive calls them the same way.

## Lockdown (Dec 2026)

- **App only.** It answers only requests whose `Origin` is `https://ninaprojects.github.io` (the web app) or `app://com.ninaprojects.spellcheck` (the iPhone app, `MediaSearch.origin`), both in `ALLOWED_ORIGINS`. Anything else gets 403 with no CORS header, including an address typed into a browser tab, which sends no Origin. To check it by hand, search from the app.
- **Limit.** 30 searches a minute per internet address (`RATE_LIMIT`), then 429 until the minute is up. The app says "Search is not available right now" and still lets her use what she typed. The count lives in memory, so each Cloudflare instance counts on its own: blunt, but free and with no setup. A real rate limit binding needs a wrangler setup, which this Worker does not have.
- **Cache.** Answers are remembered for a day (`CACHE_SECONDS`), in memory and in Cloudflare's cache where it works, so a repeat search never reaches Spotify, TMDb or Google twice and does not count toward the limit. Failed searches are not cached.
- **What it does not stop:** a script can fake the Origin header. The limit and the cache are what keep that slow. The quotas are free, so the worst case is the Currently search failing for a while, not a bill.

## Secrets

Four secrets, set in Cloudflare under Settings > Variables and Secrets:

- `SPOTIFY_CLIENT_ID`
- `SPOTIFY_CLIENT_SECRET`
- `TMDB_API_KEY`
- `GOOGLE_BOOKS_API_KEY`

Never put any of these in this repo. The repo is public. The code only refers to them by name.

If `GOOGLE_BOOKS_API_KEY` is missing, book search still works but shares Google's lower, shared rate limit, which caused 429 errors before.

## How to change it

1. Edit `spellcheck-media-worker.js` in this repo.
2. In Cloudflare, open the Worker, click Edit code, select everything, paste the new file, and click Deploy.
3. Test by searching for a book, a movie, and a song in the Currently fields on Me. Run `node tests/media_worker_test.mjs` before deploying.

Tell Nina before deploying.

## Rollback

Paste the previous version of `spellcheck-media-worker.js` from this repo's history into Edit code and click Deploy.
