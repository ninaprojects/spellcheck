# Push Worker (spellcheck-push)

This is the Cloudflare Worker that sends every Spell Check notification. It replaced `notify.js` and the two GitHub Actions workflows, which started 3 to 6 hours late.

The file here, `spellcheck-push-worker.js`, is a copy of what is deployed. If the two ever differ, the deployed version is what runs. Check before you edit.

## Two sources, one switch (roadmap step 6, Dec 23, 2026)

`config/pushSource` in the database, set by hand in the Firebase console, says where this Worker reads. Nothing, or anything other than `'new'`, means the old way: `recalData`, no login, exactly the pushes of before. `'new'` means the signed-in paths, read and written with the Worker's own token. Setting it back to `'old'` is the rollback and needs no deploy: what has been sent is carried over in both directions, so nothing is sent twice.

On `'new'`:

- **People** come from `groups/<gid>/members`, not a list. A person's key never changes: the coven's four keep their first name (from `claims/<Name>`), everyone else is their account id. The name in a push is only a label, read from `users/<uid>/shared/name` (`nm(key)`).
- **Friends** are the people you share a group with. A push about you goes to them and nobody else. "All four of us" lines and week lines are per group and sized to it (`sized`). People outside the coven get only the lines that work for anyone.
- **Any tick counts.** The first tick of the day says they showed up, even a private one. A private tick uses the INP lines, which never name the habit. "Tell friends I'm in" in Settings (`quiet: false`) turns that one off. The Worker also saves the days someone showed up to `users/<uid>/shared/up`, days only, so friends' phones can draw the gold ring.
- **"Is in" pushes bundle** (INM) for people with more than three friends, at most one an hour.
- **Weekly spell** (SP), 5pm on the days in `sched.spell`, if this week's spell is not done.
- **Addresses** are at `users/<uid>/priv/push/web` and `/ios`: `{t, at}`, and on iPhone `can`, the list of push kinds that app can open. An iPhone gets a kind only if its list has it, otherwise the web address does, so nobody gets it twice. A dead address is removed, unless a newer one was saved meanwhile. Switches are at `users/<uid>/priv/notif`. Until a phone has saved these, the `recalData` ones count (coven only, and only while `recalData` is open).
- **iPhone app** pushes carry a visible notification and a sound. Web pushes stay data-only (hard rule 2).
- **State** is at `worker/social` and `worker/comments`, which no phone can read, saved only if nobody else changed it since it was read.
- `config/oldData` = `'closed'` stops the Worker and the web app from reading or writing `recalData` at all.

While the switch is off, the Worker compares the two sources once an hour and saves counts only (never words) to `worker/compare`. Look there before switching.

Calls: a quiet minute is about 6 plus 3 per person (24 with six people), so the free plan's 50 is comfortable up to about 9 people. Past that, set `PAID_PLAN` = `yes` in the Worker's variables after moving to Cloudflare's paid plan.

Taps: every push has a `target`, and the app opens there (`openTarget` in `index.html`): `sky`, `today:brew|habits|spell|coven`, `vote`, `standings`, `person:<key>`, `post:<feed id>` or `tea`.

## Habit tracker pushes (Nov 2026 on, index.html)

Every run goes to `habitsRun`, then `h3CommentsRun`. The Round 2 jobs (Oct 2026) were removed in Dec 2026; git history has them. All wording is in `push-copy.json` at the repo root, fetched from GitHub Pages each run, so a wording change is a pull request, not a Cloudflare paste. Approved Nov 11 2026, see the project doc `claude/push-refresh-plan-nov11.md`.

Every scheduled push goes at her local time, on her local date (Nina, Dec 12, 2026). The app saves her phone's time zone in `h3-sched-<Name>` (`tz`); until it has, or if it is not a real zone, Pacific is used. Done records are `st.dn[job][person]` = her date.

- 8:00am, sky push (group B) on her sky days: New and Full Moons, the app's `SKY_DAYS`, and every Wednesday. The body is her own sky headline from Read your sky. On those days her usual morning line waits until 9:00.
- 8:00am, morning line (A habits, J journaling, C ritual). C13 and C14 go only to people tracking The Morning Show. After two days with nothing done, the comeback line (CB) goes out instead, once, until she does something again.
- Noon to 9:59pm, the brew question (titles BT), skipped once she has answered.
- 7:00pm, evening nudge (E) when a habit due today is open. If one of those has a streak of 3 or more, the streak line (ST) replaces it.
- Sunday 6pm, vote reminder (V) if she has not voted. Monday 8am, the result (R) if anyone voted. Every group has its own vote (Jan 2027): votes are read per group (`votesIn`), and a vote in any group counts as voted. Each person gets one reminder and one result, whatever the number of groups: groups that agree are said once, two that split are both named. A group's habit is named in "is in" only to that group's people (`_coven_<week>` is the coven's tick, `_coven_<week>:<gid>` any other group's); other friends hear an INP line that never says what was done. Deploy this Worker BEFORE the web app that writes `_coven_<week>:<gid>`: the older one cannot read that id.
- Sunday 5pm, the recap (RC) to all four: a regular, perfect (all four showed up all 7 days) or quiet (under 2 full-coven days) week line, with the days all four showed up, brew answers, and reactions on that week's posts. Private habits never count.
- Every run (the social job): friend showed up (IN, once per friend per day, shared habits, the coven habit or the moon spell only, never private habits); all four showed up (ALL, once a day, replaces the last friend's push); milestones at 7, 14 and 30 days (MP to her for any daily habit, CM to the coven for shared ones, the same line as the Tea post); reactions (RX, held about a minute, to the post's owner); brew answers (QA, to people who answered earlier); shared reads (SR); Currently updates (CU, same line as the Tea post); new group habits (GH, same line as the Tea post).

How it reads data: two key-range reads (`orderBy="$key"`) fetch every `h3-*` record except photos and avatars, so the jobs never read inside a per-person loop. If that read fails, the social job sits the run out and the scheduled jobs fall back to single reads.

The Worker holds no copy of the brew questions or the sky lines. The app writes `h3-sched-<Name>` (each person her own): her time zone, the brew question for the next 7 days and her sky days for the next 14, with her headline. If nobody has opened the app in a week, there is no brew push; if she has not opened it in two weeks, or has no Sun sign, there is no sky push.

Usage counter (Dec 20, 2026, roadmap 1c): every push carries a short kind, `k` (the job without its `h3` prefix, so `brew`, `sky`, `vibe`, `comments`, `tag` and so on; `pushKind`), next to `title`, `body` and `target`. It is still data-only and nothing on screen changes. `sw.js` keeps it on the notification and hands it to the app on a tap, so the app can count taps by kind. The Worker also keeps a tally of pushes sent, `sent[<Pacific date>][<Name>][<kind>]`, for the last 30 days (`tallySent`): in `h3-push-state` for every push from `habitsRun` (counted after FCM accepts it, saved in the write the run already makes), and in `h3-cmt-push-state` for comment and tag pushes (counted when claimed, in the claim write). Neither adds a call.

State: `h3-push-state` (`sched` per job and day, `morn`/`eve` line memory, `setLast` for keeping near-duplicate sets apart, `come` for comeback, `soc` for what the social job has already seen). The first run after this version deploys marks everything that already exists as seen and sends nothing from the social job.

GH, CM and CU in `push-copy.json` must match `L_GROUP`, `L_MILE` and `CUR_LINES` in `index.html` word for word and in order. `tests/worker_test.mjs` checks this.

If the Worker was down for a whole window, that day's morning or evening push is skipped, not sent late.

Quiet hours are switched off (`QUIET_HOURS_ON = false`). Reactions send any time of day.

Each person has switches in their profile: reactions and comments, activity, morning, nudge. Comments and tags use the reactions switch. Messages are data-only, with no `notification` field, because iOS Safari does not reliably show the standard type. The `push` listener in `sw.js` displays them.

Vibe checks have their own switch (`vibe`). Each new vibe pushes once, after a 2 minute hold, from the VB group. A twin (`tw`) sends instead: VY to the friend who was twinned and VA to everyone else when two match; V3, V4 or V5 to everyone else when three or more match. Titles and bodies rotate separately.

## Where it runs

- Cloudflare dashboard, Workers & Pages, Worker name `spellcheck-push`.
- Cron Trigger: every minute (`*/1 * * * *`) in Settings > Triggers. Slower than that, reaction and comment pushes arrive late, because of the one-minute hold on reactions.
- It is a separate Worker from the media-search one (`spellcheck`).

## Secret

One secret, set in Cloudflare under Settings > Variables and Secrets:

- `FIREBASE_SERVICE_ACCOUNT`: the full JSON of a Firebase service-account key.

Never put this key, or any other secret, in this repo. The repo is public.

## How it talks to Firebase

- Pushes go out through Firebase Cloud Messaging using the service account. Its access token also carries the database scope, used for every read and write once `config/pushSource` is `'new'`.
- On the old source, reading and writing the database uses plain REST calls with no login. That only works while the `recalData` rules allow public access, so never close `recalData` before the switch is on `'new'`.
- Phone addresses (`recal-fcm-token:<Name>`) and push switches (`recal-notif-prefs:<Name>`) come from two key-range reads per run, not one read per person. Photo indexes are read per person, because a range read would pull every photo.
- A push that does not fit in a run's call budget waits in `h3-push-state.queue` and goes out the next minute. Queued pushes older than 2 hours are dropped, not sent late.
- It keeps its own state at `recalData/h3-push-state` and `recalData/h3-cmt-push-state`. Do not edit those by hand unless you mean to reset what it has already seen.

## Keep in sync by hand

These must match `index.html`, or pushes and the app disagree:

- `SEASON_START` here and in `index.html` (Nov 5, 2026).
- `FEED_LINES`, `pickLine`, and `lineKey` with the app's feed code, so a push and its feed post read the same.
- GH, CM and CU in `push-copy.json` with `L_GROUP`, `L_MILE` and `CUR_LINES` in `index.html` (checked by `tests/worker_test.mjs`).

## How to change it

1. Edit `spellcheck-push-worker.js` in this repo.
2. In Cloudflare, open the Worker, click Edit code, select everything, paste the new file, and click Deploy.
3. Open the Worker's Logs and wait for the next run to confirm it works.
4. Before deploying, compare the deployed code with this repo, so nothing deployed from elsewhere is lost.

Tell Nina before deploying. This Worker sends real notifications to real people.

## Rollback

If only the new source misbehaves, set `config/pushSource` to `'old'` in the Firebase console. For the code itself:

Paste the previous version of `spellcheck-push-worker.js` from this repo's history into Edit code and click Deploy.

## Call limit and repeating pushes (added Oct 11, 2026)

Cloudflare's free plan allows 50 outside calls per run. Over that, the run crashes. Before this fix, a crash happened before the "already sent" state was saved, so the same pushes went out again every minute. Now: reads are cached per run, calls are counted (`CALL_LIMIT` 46, reserve up to 49 for the state save), scheduled pushes are saved as done before they are sent (if the save fails, nothing is sent), and each job runs inside `guard` so one failure does not stop the others. Pushes that do not fit in a run are queued for the next one. Tests: the call-budget checks in `tests/worker_test.mjs`, including runs with 8, 16 and 40 people.

## Keeping it light

Cloudflare's free plan allows 10 ms of CPU a run and may stop a Worker that keeps going over. So a quiet minute does as little as possible: the wording file (52 KB, and checking it was most of the work) is only loaded when there is a push to write, there is one clock per time zone, the four claims are read once, and the old addresses are read only while someone still needs them. Look at `cpuTimeMs` in Cloudflare (spellcheck-push, Observability) after every deploy. Before this, a run took about 16 ms.
