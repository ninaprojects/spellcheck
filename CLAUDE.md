# Spell Check

A habit tracker with daily astrology for a friend group, the coven: Nina, Kellye, Lauren and Carolina. A second group, sagechicks, is being added (the two-groups build). The habit tracker started Nov 5, 2026 (`SEASON_START`). It is live and used daily. Treat every change as a production change.

Public name is always "Spell Check". "Practical Magic" is a private nickname only. Never use it in anything public-facing (it is Alice Hoffman / Warner Bros IP). The tagline phrase "a month of practical magic" is the one tolerated use. Do not promote it to a name, logo, or headline.

The two earlier rounds are read-only archives. The README's History section covers them.

## Source of truth

- This repo (github.com/ninaprojects/spellcheck, branch `main`) is the source of truth for the app. GitHub Pages serves `main` at ninaprojects.github.io/spellcheck.
- Cloudflare Workers and Firebase settings live outside the repo. See "Lives outside the repo" below. Keep their source and notes in `workers/` so this file never goes stale.
- Never build from a copy pasted into chat or from the Claude Project's files. Read the file in this repo first, and run `git log -5 --stat` to see what changed recently. Other chats merge into `index.html` often, so rebase right before opening a pull request.
- Before assuming a feature does not exist, search the repo (`grep`) and check recent commits.
- One canonical `index.html`. Do not fork it into parallel versions.
- When a feature is removed, remove its code, its tests and its notes here in the same pull request. Git history keeps the old code.

## Files

- `index.html`: the whole app. Single file, HTML/CSS/JS, no build step. Routes (`route()`): Today (`#today`, with `#sky` for Read your sky), Coven (`#coven` The Tea, `#standings`, `#photos`, `#photo/<id>`, `#person/<Name>`), Habits (`#habits`, `#habit/<id>`, `#edit/<id>`, `#add`), Me (`#me`), plus `#setup`, `#signin` and `#connections` (built, not linked yet; it is coming back).
- `push-copy.json`: every push wording, grouped (groups listed in its `_note`). The push Worker fetches it from GitHub Pages each run, so a wording change is a pull request, not a Cloudflare paste.
- `sw.js`: service worker. Offline support, installability, and manual display of push notifications through a raw `push` listener. A tap opens the post a push is about (`target`).
- `manifest.json` and the icon PNGs: PWA install files.
- `firebase-rules.json`: reference copy of the Realtime Database rules. The console is where they are actually published, so confirm they match before relying on this file. Publish it in the console after a rules pull request merges.
- `round1.html` and `old-app.html`: read-only archives of Round 1 and Round 2. Their storage layer never writes to the shared database, and a banner says so. Linked from Settings ("Open Round 2"). `tests/t_archive.py` guards this.
- `tools/backup-recaldata.mjs`: dated JSON backup of `recalData`. Backups never go in this public repo (they are gitignored).
- `workers/push/`: the push Worker source (`spellcheck-push-worker.js`) and its README. A copy of what is deployed.
- `workers/media/`: the media Worker source (`spellcheck-media-worker.js`) and its README. A copy of what is deployed.
- `tests/`: the test suite. Run `python3 tests/run_all.py`. See `tests/README.md`.

- VIBE CHECK (Dec 12, 2026, `index.html` and the push Worker): a 24 hour status in `h3-vibe-<Person>` `{l:[{id,t,c,n,at,tw?,x?}]}` (only add fields). Bubbles sit above the Coven sub-nav on all three Coven views, matching words fuse into one "twins" bubble, Today shows only a lavender dot on a friend's circle, and each vibe is a Tea post `vb:<Person>:<id>`. Your own row asks again after midnight; friends see yours for 24 hours. A change within 30 minutes replaces the post unless someone already reacted or replied. Twin it copies a friend's words (`tw`). The Worker waits 2 minutes, then sends VB from `push-copy.json`, or for a match made with Twin it sends the VY and VA groups (two matching) or V3, V4, V5 (three, four, five or more) instead. In those five groups titles and bodies rotate separately (`pickPair`). Switch: `vibe` in `recal-notif-prefs:<Person>`. Lavender is the coven colour. Tests: `t_vibe.py` and the vibe block in `worker_test.mjs`.

## Data layer

- Firebase Realtime Database, project `cast-and-check`, Blaze plan (pay as you go). Nina switched it on Dec 8, 2026 for phone sign-in, with a $5 a month budget alert at 50, 90 and 100 percent and no spend cap. Config is baked into `index.html` and `sw.js` and is not a secret.
- The app's data: `recalData/h3-<kind>-<Person>`, one record per kind per person, saved as JSON text. Kinds: `habits`, `log`, `prof`, `vote`, `rx`, `qa`, `photo`, `cur`, `shr`, `pic`, `cmt`, `ts`, plus `sched` (written by the app for the Worker). Each person writes only her own records. Add fields, never rename or remove them.
- Photos: `h3-pic-<Person>` is the index, and each photo is its own key, `h3-pic-<Person>-<id>` plus `-<id>-t` for the thumbnail. A photo follows its habit's sharing. Location stores only the place name (`loc`); the photo GPS is read in memory and never stored.
- Comments: `h3-cmt-<Person>` as `{feedId: [{id, t, at, o?, tg?}]}`, on anything with reactions, using the feed id.
- Tags: `tg:[names]` on photos, comments, brew answers and reads. Only add `tg`, never rename. Your own shared photo has Edit tags (or Tag someone) on its page (`ui.pvTag`, tag context `pv`); each tap saves and stamps `ta` (ms), which the Worker uses so a tag added later still pushes. Private photos get no tag row.
- Tags when two groups ship (decided by Nina, Dec 11, 2026, not built yet): you can tag any friend (anyone you share any group with), on photos, comments, brew answers and reads. The Tea is one feed of all your friends, so a tagged friend sees the post; she also sees its whole comment thread, including comments from people she is not friends with, and can comment in it. People should be able to tell when a thread is visible to someone outside their own friends. Until then `tagWho()` is everyone but you.
- Shared with the old apps, not prefixed: the push address `recal-fcm-token:<Person>` (one per person, last device wins) and the push switches `recal-notif-prefs:<Person>`.
- Worker state: `h3-push-state` and `h3-cmt-push-state`. Do not edit them by hand unless you are deliberately resetting what has been seen.
- Round 1 and Round 2 records (`recal:<Person>`, `r2:*`) stay in the database untouched. Only the archives read them.
- TWO GROUPS (Dec 2026; only the new data mode below reads them, and it is off for everyone): signed-in paths outside `recalData`. `users/<uid>` (own record; `shared` readable by friends, everything else owner only), `claims/<Person>` (a coven name, claimed once), `admins/<uid>` (set by hand in the console; only admins create groups), `codes/<CODE>` = `{g, n}` (8 chars A-Z and 2-9; readable one at a time, never listable), `groups/<gid>/info|members|seats|data|habits` (members read; joining = one multi-path write of `members/<uid>` `{seat, code, at}` plus `seats/<1-8>` = uid, so the cap of 8 is the seats), `friends/<uid>/<uid>` = `{via, at}` (written for each member on join; it is what lets friends read `users/<uid>/shared`). `pics/<uid>/shared` (friends read) and `pics/<uid>/priv` (owner only) hold photo files: data URLs under 3,000,000 characters. The brew is one for everyone, so answers live with the person, not the group. Rules are tested by `tests/rules/rules_test.js` (targaryen, local). The plan is the Claude Doc "Spell Check: two groups plan" and the decisions are in the project doc `claude/girlypops-decisions-dec1.md`.
- Claim your name (step 6 prep, Dec 2026): until a phone has seen her sign in (`h3-claimed:<Name>` in localStorage), a coven member gets a card on Today she cannot dismiss (`claimCard`, four approved lines in `CLAIM_LINES`, one per day in her own order) and a pink dot on Me. Opening `#signin` marks the phone and joins her to her group on her join ticket (`joinFromTicket`): `staged/<Person>` = `{g, code, seat}`, written by an admin (Nina) for a group she made, readable and removable only by whoever holds `claims/<Person>`. The join is one update: her member entry and seat, `users/<uid>/groups/<g>`, friends both ways with everyone seated, and the ticket removed. A seat someone else holds leaves the ticket alone. When `me` is set, every sign-in step has "Back to Spell Check" top right (`#siback`), because the Home Screen app has no back button. Her data does not move at claim time; the coven's data is copied once, for everyone, after all four have claimed. Decisions: project doc `claude/claim-card-dec12.md`. Test: `t_claimcard.py`.
- Sign-in (`#signin`, `viewSignin`): Google (popup) and phone number, US and Canada only. It writes only `users/<uid>` and `claims/<Person>`, always with `update`, never `set`, because the record also holds shared and private data.
- NEW DATA MODE (two groups step 4 part one, Dec 2026, off for everyone): a phone opened once with `?data=new` (`?data=old` turns it off; remembered as `h3-data` in localStorage) runs `newBoot()`: signed in, an account record with a name, and at least one group in `users/<uid>/groups/<gid>` (value = when you joined). Otherwise it stays on the old mode. In the new mode, `me` is the account's name, `PEOPLE` is everyone in your groups (`setPeople`; names from `users/<uid>/shared/name`), and data lives at `users/<uid>/shared/<kind>` (what friends see), `users/<uid>/priv/<kind>` (private habits, their check-ins `log`, done times `ts`, private photo entries `pic`, and `sched`), `groups/<home>/data/<uid>/vote` (home = your first group) and `pics/<uid>/shared|priv/<id>` (photo files, kept outside `users/` so one read of everyone's records never pulls photos). `splitOf` and `mergeParts` do the split; saving habits re-splits `log` and `ts`, so switching a habit's sharing moves its history. Values stay JSON text in the same shapes. Until step 6 the new mode also writes every old `recalData` path, so pushes and the old mode never miss a save; it reads only the new paths. The local cache is `h3n-` in the new mode (falling back to `h3c-`). Test: `t_datapaths.py`, which also replays every new-mode write against `firebase-rules.json`.

## Lives outside the repo

1. Cloudflare Worker, push (name `spellcheck-push`): source is in `workers/push/`. Deployed by pasting the file into the Cloudflare dashboard (Edit code, then Deploy). There is no wrangler setup. Cron Trigger every minute (`*/1 * * * *`, checked in the dashboard Dec 12, 2026). Needs one secret, `FIREBASE_SERVICE_ACCOUNT` (full JSON of a Firebase service-account key). Messages are data-only. Details in `workers/push/README.md`.
2. Cloudflare Worker, media search proxy (`spellcheck`, at `spellcheck.nnirema.workers.dev`, source in `workers/media/`): `GET /spotify?q=`, `GET /tmdb?q=`, `GET /googlebooks?q=`. Returns the best match for the Currently fields, or up to 5 with `&list=1` (the picker). It only answers the app's own address (`ALLOWED_ORIGINS`), allows 30 searches a minute per address, and caches answers for a day, so a typed URL or a script without the app's Origin gets 403. Test: `tests/media_worker_test.mjs`. Needs four secrets: `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `TMDB_API_KEY`, `GOOGLE_BOOKS_API_KEY`. Deployed the same way.
3. Firebase: the Realtime Database and its rules (console), Authentication (Google and phone, authorized domain ninaprojects.github.io), Cloud Messaging, and the service-account key.
4. Third-party services the app calls from the browser: the Overpass API and BigDataCloud for places, the media Worker, and Google Fonts. If a lookup is down the feature should degrade, for example the place picker falls back to the city or a typed place.
5. Approved copy lives in shared Claude Docs, not the repo, mainly "Spell Check: copy library". Do not rewrite copy. Ask Nina.
6. Secrets never go in this public repo. Keep them in Cloudflare Variables and Secrets.
7. Before touching any of these, read the current deployed version first. Do not assume the repo copy matches what is deployed.

## Hard rules (these have broken things before)

1. Do not change the shape of a saved record without a migration that keeps old records working. Existing data must never be lost. Add fields, do not rename or remove them.
2. Notifications are sent data-only (no `notification` field). iOS Safari does not reliably auto-display the standard Firebase `notification` type, so display is handled by a raw `push` listener in `sw.js`. Do not revert this.
3. The "from Spell Check" line under a notification title is iOS appending the app name. It is not in our code and cannot be removed. Do not try to fix it.
4. After any edit to `index.html`, run the tests described under Testing. It includes a `node --check` on every script. This file has broken from small edits before.
5. Visual bugs can be caching. iOS Safari HTTP cache, the GitHub Pages CDN, and the service worker Cache API are three separate layers. Test in a private window before assuming a code bug.
6. Keep these in sync between the app and the push Worker: `SEASON_START`; `L_GROUP`, `L_MILE` and `CUR_LINES` in `index.html` with the GH, CM and CU groups in `push-copy.json` (word for word, same order; `tests/worker_test.mjs` checks this); and the Worker's `FEED_LINES`, `pickLine` and `lineKey` with the app's feed code, so a push and its feed post read identically.
7. The push Worker reads and writes `recalData` over plain REST with no login. This only works while `recalData` rules are public. Do not tighten the rules without changing the Worker in the same release, or pushes and the app break together. Since PR #83 (Dec 12, 2026) its Google token also carries the `firebase.database` and `userinfo.email` scopes, but nothing uses them yet: reads and writes still send no token.
8. Every user-visible save goes through `save(kind)` or `setRaw(path, value)`, which drive the Saving and Saved status and the honest failure message.
9. Photos are re-encoded before they are stored (`fitJpeg`, longest side 1600 px and a 360 px thumbnail; profile photos `squareJpeg` at 512 px). Never store a raw upload. The re-encode drops the location stamp.
10. Every text box, text area, and dropdown must stay at 16px or larger. Below 16px, iPhone zooms the whole page when someone taps one. Keep `touch-action: manipulation` on tappable elements, which stops double-tap zoom while leaving pinch-to-zoom working. Never add `maximum-scale` or `user-scalable=no` to the viewport tag, because that blocks zooming for people who need it.
11. The push Worker must stay under Cloudflare's free-plan limit of 50 outside calls per run. A run over the limit crashes, and a crash before the "already sent" state is saved makes every push repeat every minute (this happened Oct 11, 2026). The Worker caches every read within a run, counts every call (`CALL_LIMIT`, with a reserve for the state save), saves scheduled pushes as done BEFORE sending them, queues pushes that do not fit for the next run, and isolates each job with `guard`. When adding a job or a read, run `node tests/worker_test.mjs` and check the call-budget tests still pass. Never add reads inside per-person loops without going through `readKey`/`readRaw`, which are cached.

## Patterns in index.html (use these, do not reinvent)

- State: `D[kind][Person]` holds every record, `me` is who is using the phone (`h3-whoami` in localStorage), `ui` holds screen state. `render()` redraws, `renderSoft()` redraws unless someone is typing.
- Saving and syncing: `save(kind)` writes your own record (and the local cache `h3c-<kind>-<Person>`), `startSync()` listens to every person's records, `keyFor(kind, Person)` is the path. `setRaw(path, value)` is for keys outside the h3 namespace.
- Habits: presets in `PRESETS` (`ALLP` flat). Thin line icons in `HI` with a tap animation each in `HI_AN`; custom habits get an icon from `suggestIcon(name)`. Teal is the done state (fill `#E3F4F1`, border `#7CCBBE`, ink `#1F8A7C`; dark mode `#1C3A36`, `#3E8F82`, `#7FD6C8`). A habit's `shared` flag decides whether friends see it; private habits never show up for anyone else, in the feed, pushes or counts.
- The brew (the daily question, button "Spill it"): `Q_PHASE`, `Q_SEASON` and `SKY_Q`, live while `BREW_LIVE` is true. `brewPick` walks every day from `SEASON_START` and never repeats a question. A pool entry is either 'question' or ['question','YYYY-MM-DD']; the dated form is only used from that date on, so a question added later never fills a past day that had none (decided by Nina, Dec 12, 2026). New pool questions are added in the dated form with the day they go in. `tests/t_brewgap.py` checks there is no blank day through Jan 1, 2027. The app writes `h3-sched-<Person>` (`writeSched`: brew questions for 7 days, her sky days for 14 with her headline) so the Worker never holds its own copy. It also saves her phone's time zone (`tz`): every scheduled push goes at her local time on her local date (decided by Nina, Dec 12, 2026), Pacific until her phone has saved one.
- Read your sky (`#sky`): degree-based planet rows (`skyLon`, `natalDeg`, `skyHits` within `SKY_ORB`, `skyPlanetRows`), lines from `PLANET_POOL` rotating by day (`skyRowText`), plain tag verbs (`SKY_VERB`, `skyVerb`) and plain names for natal points (`SKY_PT`). Never add a line that is not Approved in the copy library. Decisions are in the Claude doc "Spell Check: Read your sky, research and recommendation".
- The Tea: `buildFeed` and `feedItem`. Reactions are three symbols (`GL`: Heart swelling, Spellbound, Calm tides). Comments and tags: `tagRow`, `atSuggest`, `atPick`, `tagsOf`, `mentionHtml`, `taggedCard`, `tagWho`. `openPostFromPush` opens the post a push is about.
- Push address: `enableNotifs` and `refreshNotifToken`. The installed Home Screen app refreshes it when it is older than 12 hours (`isStandalone()`, `h3-notif-at:<Name>`); a browser tab saves it only once, so a laptop never takes pushes away from the phone.
- Links from the database go through `safeUrl` and `esc` before they are drawn.
- Buttons: one pill per screen for its main action (soft tint, all caps, no outline); every other action is an all caps text link with a pink underline, including Pause and Archive on a habit. No boxed outline buttons. The archive confirm is "Archive <habit>? Your streak stays saved, no hard feelings."
- Page headings: every tab has its big serif title (`pageHead`), which shrinks and stays pinned on scroll. Only Today has the small line above it (the date); `pageHead('', title)` leaves it out. Standings and Photos show the Coven title too, so the sub-tab row does not jump. Group names go on The Tea's filter chips, not in the heading. Test: `t_pagehead.py`.
- Spacing (Dec 12, 2026, Nina approved): keep screens tight. 8px between sections, 20px section headings, and the Your habits ring is 56px like the coven ring. Daily check circles stay 44px. Test: `t_spacing.py`.
- Setup step 1 has an optional photo picker (`.supic`, the same `#pf` save as Me). "Skip the photo" shows only while she has no photo. PR #82 removed that link and #85 brought it back on purpose with the picker: do not remove it again. Teal is the done color in the habit calendar and the Edit habit day picker too (PR #85). Test: `t_polish.py`.

## Testing

- `python3 tests/run_all.py` runs the syntax check, the browser tests, the rules test, the backup test and the Worker test. See `tests/README.md` for setup. It needs Node 18 or newer.
- Routine (set by Nina on Nov 8, 2026): for a small, contained change, run `node --check` on every script, the tests for the area touched, and `tests/errs.py`. Run the full suite for anything that touches several areas, shared code, the Worker, or before a release. Say which tests were run when reporting a merge.
- The browser tests run Chromium at a phone viewport with Firebase and every outside lookup blocked or faked. They never touch the real database.
- Every new feature gets a test. If an intended design change breaks a test, update that test in the same pull request. When a feature goes, its tests go with it.
- GitHub Pages serves only `main`, so a branch cannot be previewed on a phone, and any live copy points at the real database. That is why the tests matter: they are the check before merging.

## Workflow

- Nina reviews anything creative (copy, tone, wording) or structural (layout, navigation) before it is built. Show the plan or the actual text first. Wait for a go-ahead. Do not implement unapproved changes.
- Mockups show how a change fits the app as it is live now. Do not draw layouts the app does not have. Existing screens are screenshots of the live app; only new screens are drawn.
- Work on a branch named `claude/<short-topic>` and open a pull request. Merging deploys to four daily users, so a PR never merges without Nina's yes.
- In a chat with Nina, Claude does the merge so she does not have to go to GitHub. Confirm first: say what will go live and get a clear yes in that chat, then merge the PR (use the REST API, `gh api -X PUT repos/ninaprojects/spellcheck/pulls/<n>/merge`, because GraphQL is blocked) and report the merge commit. Her direct instruction to push or merge counts as the yes. Do not merge on your own initiative, in a scheduled or unattended run, or for anything she has not approved (copy, layout, or a change she has not seen).
- One exception, set by Nina on Nov 5, 2026: the scheduled task "Spell Check weekly brew sync" may merge its own PR without a chat yes, but only for brew questions that are marked Approved in the copy library. It may merge only when the diff changes nothing except question text inside `Q_PHASE`, `Q_SEASON` and `SKY_Q` in `index.html` (a dated entry, ['question','YYYY-MM-DD'] with the date it goes in, counts as question text), every added question matches an Approved row word for word, and `node --check` and the tests pass. It never changes `BREW_LIVE`, never touches anything else, and never merges a PR with a draft question in it. If any check fails it leaves the PR open and tells Nina. After a merge it marks those questions Live in the copy library and reports the merge commit so it can be reverted.
- After the merge, say plainly what to check on her phone and how to revert it (the merge commit). She checks right away, and if something is wrong, the merge gets reverted.
- Worker changes: edit the file under `workers/`, tell Nina exactly what changed, and deploy it (she pastes it into Cloudflare, or Claude does it in her Chrome when she asks). Before deploying, compare the deployed code with the repo so nothing deployed from elsewhere is lost.
- Commit messages: a short summary line, with an optional longer description. Say which file(s) changed.
- Ask one short question at a time.
- If you make a mistake, say so plainly and fix it. Do not get defensive or over-explain.
- When a session ends, give a three-line summary: what changed, what to check on a phone, what is still open.

## Voice for any in-app copy or notification

- Warm and affectionate first, cheeky second. If a line has no real warmth, a joke on top does not fix it.
- Never a fake singular "I" from the app. No "I love you", no "I believe in you". When it needs a voice, it is the group: "we".
- Light, current slang is fine, checked against real usage, never forced into every line. If a joke's key word does not fit how the sentence is used, cut it.
- Every line must parse as a real sentence with real meaning. Watch for dangling metaphors and ambiguous pronouns.
- Astrology references must be factually and thematically correct for that day (which sign, which transit). Cross-check, do not use vague "the sky says" filler.
- No astrology jargon in prose. Trine, square, and sextile belong only in small chip labels.
- No exclamation points as a substitute for warmth.
- For health-adjacent features in a social or leaderboard context, score against personal goals, never raw numbers or direct comparison.
- Never use em dashes. Anywhere. In code comments, copy, commit messages, or notifications.
- Spell and style the artist name as "SAINt JHN" with no exceptions.
- Use inclusive language when discussing the needs of people with disabilities.

## Known open items (verify before acting, then delete when fixed)

- GitHub secret scanning shows a Google API key alert for the Firebase web key in `index.html`, the archives and `sw.js`. That key is meant to be public in client code, and the alert was closed as "Won't fix" in Oct 2026. Do not rotate, remove, or "fix" it. If a different secret is ever flagged, treat it as urgent.
- Firebase rules allow public read and write on `recalData`. Habits, journal lines and photos are readable by anyone with the database URL. The two groups work (accounts, then moving the coven to signed-in paths, then closing `recalData`) fixes this. See hard rule 7.
- Decisions pending, do not build until Nina decides: a streak grace day; a poke button. Sleep tracking is the strongest fit if health data is ever added. Do not add macro or calorie tracking.
