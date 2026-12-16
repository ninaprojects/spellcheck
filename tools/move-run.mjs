// Runs the coven's one-time move (two groups, step 6) from Nina's signed-in browser, using the plan in move-plan.mjs.
// Decided by Nina, Dec 15, 2026: option A, her Chrome plus a short move window in the rules.
//
// Without write:true it is a dry run: it reads, plans and checks, and writes nothing.
// With write:true it needs the move window open (move = {open: true, g: 'coven'}, set by hand in the Firebase console,
// which is the only place it can be set) and every coven member claimed and seated. Then:
//   1. photo files, one write per person (files never change, so a repeat writes the same bytes)
//   2. every record, in ONE write, so nobody is ever half moved
//   3. reads everything back and compares it with the snapshot
// recalData is never written or deleted here. Closing it is a later step, after the app and the Worker switch.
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

  const claims = (await val(db.ref('claims'))) || {};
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
  const all = (await val(db.ref('recalData').orderByKey().startAt('h3-').endAt('h3-'))) || {};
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

  const bad = [];
  for (const [k, v] of Object.entries({ ...plan.records, ...plan.pics })) { const got = await val(db.ref(k)); if (got !== v) bad.push(k); }
  report.readBack = bad;
  report.steps.push(bad.length ? 'READ BACK FAILED for ' + bad.length + ' paths' : 'read back: every path matches');
  return report;
}
