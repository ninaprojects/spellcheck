# Tests

One command checks the whole app in a phone-sized browser, and the push Worker with it. Nothing here touches the real database.

## Run it

From the repo root:

    pip install -r tests/requirements.txt
    playwright install chromium
    python3 tests/run_all.py

It needs Node.js 18 or newer for the syntax check and the Worker test. It prints PASS or FAIL for each check and ends with ALL PASSED or SOMETHING FAILED. Run it after every change to `index.html` or the Worker, before opening a pull request.

Every test runs on Pacific time: `run_all.py` sets it, whatever the machine's clock says. When running one browser test on its own on a machine set to another zone, put `TZ=America/Los_Angeles` in front. A few files share timing with the real clock, so if one fails while several run at once, run it alone before looking for a bug.

To test a different copy of the app, set `SPELLCHECK_HABITS` (the browser tests) and `SPELLCHECK_APP` (the syntax check) to its path. For a different Worker file, set `SPELLCHECK_WORKER`.

## What it does

- Syntax check on every script inside `index.html`.
- `t_*.py`: one file per area of the app (habits, Today, the brew, Read your sky, The Tea, comments, tags, photos, Currently, standings, setup, sign-in, fonts and headings, pushes the app schedules). Each file's first lines say what it covers. They run with Firebase and every outside lookup blocked, on the app's local cache.
- `t_archive.py`: the two read-only archives (`round1.html` and `old-app.html`) open, show their banner, link back, and never write to the database. It uses the fake Firebase in `h.py`.
- `t_datapaths.py`: where the app saves and reads. The old mode writes only `recalData`; the new mode (`?data=new`) uses the signed-in paths, splits private habits, check-ins and photos, keeps the vote per group, still writes `recalData`, and falls back to the old mode when it can't start. Every new-mode write is replayed against `firebase-rules.json`.
- `t_moon.py`: every New and Full Moon through 2027 is on its true day and in its true sign, on the sky card, in Coming up and in the push schedule.
- `t_covenshare.py`: the coven habit tick lands in the part friends can read, and a friend's Today shows it (two phones on one fake database). Also fails if a new kind of non-habit tick is not added to `sharedHid` and the move tool.
- `t_onetick.py`: a check-in changes one entry in the latest saved record, so a tick from another device is never erased: a screen that was asleep, water on both devices, quick taps, a line that drops mid save, editing and sharing a habit, coven ticks from before the Dec 21 fix, a refused save and an unreadable record. The same for habits: a habit added or changed on the iPhone survives an edit here. Every write is replayed against `firebase-rules.json`.
- `t_onephoto.py`: adding, editing and deleting a photo saves only that photo, so one added in the iPhone app is never dropped: a screen that was asleep, a habit going private at the same moment, a photo moved or deleted on the other device, a line that drops, a refused save and an unreadable list.
- `t_onepost.py`: reactions, comments, vibes, brew answers and votes are saved entry by entry, so what the iPhone app saved is never erased: a screen that was asleep, taking things back, a line that drops mid save, a refused save and an unreadable record. The iPhone's four new reactions show with a count.
- `errs.py`: opens every page of the app with a seeded person and fails on any unexpected browser error.
- `rules/rules_test.js`: the Firebase rules (`firebase-rules.json`) for sign-in and groups, checked locally with targaryen (installed into `tests/rules` on first run). Covers who can create a group, joining with a code into one of 8 seats, leaving, group data, friends and shared posts, and that `recalData` is unchanged.
- `backup_test.mjs`: the backup tool in `tools/`.
- `media_worker_test.mjs`: the media search Worker against fake Spotify, TMDb and Google Books: single and list answers, the app-only Origin check, the per-address limit, the cache, and odd input.
- `worker_test.mjs`: the push Worker end to end against a fake Firebase and a fake push service: every habit tracker push, comments and tags, the send queue, the call budget with 4, 8, 16 and 40 people, and the rules that stop duplicates.
- `sw_test.mjs`: the service worker's notification taps.

## How it stays safe

- Firebase is blocked or replaced by an in-memory stand-in (`h.py` for the archives, `worker_test.mjs` for the Worker), so no real entries, photos, or tokens are read or written.
- The place lookups (Overpass and BigDataCloud), the notification service, and the Google sign-in step are all mocked.
- The clock is pinned to chosen moments where a test depends on the date.
- Screenshots go to a temporary folder, not the repo.

## When it fails

If a test fails after an intended design change, update that test in the same pull request. If it fails after a change that was not meant to affect it, treat it as a bug in the change.

These tests describe the app as it is now. When you add a feature, add a test for it.
