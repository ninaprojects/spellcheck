// Runs the coven's one-time move (two groups, step 6) from Nina's signed-in browser, using the plan in move-plan.mjs.
// Decided by Nina, Dec 15, 2026: option A, her Chrome plus a short move window in the rules.
//
// Without write:true it is a dry run: it reads, plans and checks, and writes nothing.
// With write:true it needs the move window open (move = {open: true, g: 'coven'}, set by hand in the Firebase console,
// which is the only place it can be set) and every coven member claimed and seated. Then:
//   1. photo files, one write per person (files never change, so a repeat writes the same bytes)
//   2. every record, in ONE write, so nobody is ever half moved
//   3. reads back everything this sign-in may read and compares it with the snapshot
// recalData is never written or deleted here. Closing it is a later step, after the app and the Worker switch.
//
// The range end below is written as the escape \\uf8ff on purpose. As a raw character it is invisible and gets dropped when the
// code is pasted into a page, and the query then matches nothing (found on move night, Dec 18, 2026). Since the content security
// policy (PR #127) this file cannot be loaded into the app page as a file, so pasting it is how it runs.
//
// A photo too big for the rules (Lauren's Dec 11 photo was saved as a 4.2 MB PNG) is converted to JPEG at the same
// size first (toJpeg), and the report says so. The original stays in recalData.
import { movePlan, checkPlan } from './move-plan.mjs';

export const COVEN = ['Nina', 'Kellye', 'Lauren', 'Carolina'];
const LIMIT = 3000000;

// Browser only: redraws an image as JPEG at the same width and height.
export function canvasJpeg(dataUrl, q = 0.82) {
  return new Promise((res, rej) => {
    const img = new Image();
    img.onload = () => { const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight; c.getContext('2d').drawImage(img, 0, 0); res(c.toDataURL('image/jpeg', q)); };
    img.onerror = rej; img.src = dataUrl;
  });
}

export async function runMove({ db, write = false, people = COVEN, home = 'coven', toJpeg = canvasJpeg, log = () => {} } = {}) {
  const report = { write, people, home, converted: [], steps: [] };
  const val = async (ref) => (await ref.once('value')).val();
  const stop = (why) => { report.stopped = why; log('STOPPED: ' + why); return report; };

  const claims = {}; // one name at a time: the list of names is not readable (unique names, Dec 21, 2026)
  for (const p of people) claims[p] = await val(db.ref('claims/' + p));
  const members = (await val(db.ref('groups/' + home + '/members'))) || {};
  const uidOf = {}, missing = [];
  for (const p of people) { const u = claims[p]; if (u && members[u]) uidOf[p] = u; else missing.push(p + (u ? ' (claimed, not seated)' : ' (not claimed)')); }
  report.missing = missing;
  if (write && missing.length) return stop('not everyone has claimed and joined: ' + missing.join(', '));
  if (!write) for (const p of people) if (!uidOf[p]) uidOf[p] = 'dry-run-' + p; // a dry run still checks her records

  if (write) {
    const mv = await val(db.ref('move'));
    if (!mv || mv.open !== true || mv.g !== home) return stop('the move window is not open for ' + home + ' (set move = {open: true, g: "' + home + '"} in the console)');
  }

  // Only the h3 records: the Round 1 and Round 2 archives stay where they are.
  const all = (await val(db.ref('recalData').orderByKey().startAt('h3-').endAt('h3-\uf8ff'))) || {};
  report.steps.push('read ' + Object.keys(all).length + ' h3 records');

  for (const k of Object.keys(all)) {
    const v = all[k];
    if (/^h3-pic-.+-/.test(k) && typeof v === 'string' && v.startsWith('data:image/') && v.length >= LIMIT) {
      const j = await toJpeg(v);
      if (typeof j === 'string' && j.startsWith('data:image/jpeg') && j.length < LIMIT) { all[k] = j; report.converted.push(k + ': ' + v.length + ' to ' + j.length + ' characters'); }
    }
  }

  const plan = movePlan(all, uidOf, home);
  report.plan = plan.report;
  const problems = checkPlan(all, uidOf, home, plan);
  report.problems = problems;
  if (problems.length) return stop(problems.length + ' problems in the plan');
  if (plan.report.skipped.length && write) return stop('the plan skipped something: ' + plan.report.skipped.join('; '));
  report.steps.push('plan: ' + Object.keys(plan.records).length + ' records, ' + Object.keys(plan.pics).length + ' photo files, round trip clean');
  if (!write) { report.steps.push('dry run, nothing written'); return report; }

  for (const [p, uid] of Object.entries(uidOf)) {
    const mine = {}; for (const [k, v] of Object.entries(plan.pics)) if (k.startsWith('pics/' + uid + '/')) mine[k] = v;
    if (!Object.keys(mine).length) continue;
    await db.ref().update(mine);
    report.steps.push('photos for ' + p + ': ' + Object.keys(mine).length + ' files');
  }
  await db.ref().update(plan.records);
  report.steps.push('records: ' + Object.keys(plan.records).length + ' in one write');

  // Read back what this sign-in may read. Other people's private parts (users/<uid>/priv, pics/<uid>/priv) are writable in the
  // move window but never readable by the admin, so a refused read is counted, not treated as a failure: the write itself was
  // accepted by the rules. (Move night, Dec 18, 2026: 88 matched, 14 were not readable, 0 mismatched.)
  const bad = []; let matched = 0, unreadable = 0;
  for (const [k, v] of Object.entries({ ...plan.records, ...plan.pics })) {
    let got; try { got = await val(db.ref(k)); } catch (e) { unreadable++; continue; }
    if (got === v) matched++; else bad.push(k);
  }
  report.readBack = bad; report.matched = matched; report.unreadable = unreadable;
  report.steps.push(bad.length ? 'READ BACK FAILED for ' + bad.length + ' paths' : 'read back: ' + matched + ' match, ' + unreadable + ' not readable by this sign-in, 0 mismatches');
  return report;
}
