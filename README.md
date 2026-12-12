# Spell Check

A year-round, astrology-timed group habit tracker for four friends, the coven. It is a single-page web app installed on each phone's Home Screen, live at ninaprojects.github.io/spellcheck.

## What's in this repo

- `index.html`: the whole app. Habits with streaks, the daily brew question, Read your sky, The Tea (the group feed with reactions, comments and tags), standings, photos, and sign-in.
- `push-copy.json`: every push notification's wording.
- `sw.js`, `manifest.json` and the icons: what makes it installable and shows notifications.
- `firebase-rules.json`: the database rules (published by hand in the Firebase console).
- `workers/push/`: the Cloudflare Worker that sends every push. `workers/media/`: the Worker behind the Currently search (Spotify, TMDb, Google Books).
- `tools/backup-recaldata.mjs`: a dated backup of the app's data. Backups never go in this repo.
- `tests/`: the test suite (`python3 tests/run_all.py`).
- `round1.html` and `old-app.html`: the two earlier rounds, kept as read-only archives.

`CLAUDE.md` holds the working rules: data layout, what lives outside the repo, the hard rules, and how changes are reviewed and shipped.

## How it runs

- Hosting: GitHub Pages serves the `main` branch. Merging a pull request is a release.
- Data: Firebase Realtime Database (project `cast-and-check`), with Google and phone sign-in through Firebase Authentication.
- Pushes: a Cloudflare Worker on a one-minute schedule reads the database and sends data-only Firebase Cloud Messaging pushes.
- Secrets live only in Cloudflare. The Firebase web config in the app is public by design.

## History

- **Round 1** (`round1.html`): the first 31-day challenge, starting Sep 18, 2026. It ran on a daily spell (journal, no phone, water, a photo), weekly moves and shares, a shared photo journal and a leaderboard, with forecasts timed to the Moon. It was first built on Claude's storage, then moved to Firebase and GitHub Pages.
- **Round 2** (`old-app.html`): Oct 1 to 31, 2026. The same daily spell, plus the daily question (the brew), The Tea with reactions and comments, Log a move, sealed letters that opened on set days, and chapter receipts ("What we conjured"). Its records use the `r2:` prefix.
- **The habit tracker** (`index.html`): from Nov 5, 2026. Each person's own habits, shared or private, with the coven habit vote, the brew, Read your sky and The Tea.

Both archives still open from Settings ("Open Round 2") and read their original data, which stays in the database untouched. They can no longer write. Every line of the old code is in this repo's git history.
