// The coven's one-time move (two groups, step 6, Dec 2026). PLAN ONLY: this file never reads or writes the database.
// It turns a snapshot of recalData into the writes the new data mode expects, and checks that nothing is lost.
// It mirrors index.html exactly (splitOf, newPath, picNewKey), so a phone on the new mode reads back what it saved.
//
//   movePlan(all, uidOf, home) -> { records, pics, report }
//     all     the recalData object as read from the database (values are JSON text, as the app saves them)
//     uidOf   { Person: uid } for everyone moving
//     home    the group id their votes go to ('coven')
//     records { path: value } for one atomic update: users/<uid>/shared|priv/<kind>, users/<uid>/shared/name,
//             groups/<home>/data/<uid>/vote. Values stay JSON text, the same shapes as today.
//     pics    { path: dataURL } photo files: pics/<uid>/shared|priv/<id> (thumbnail <id>-t). Files never change once
//             added, so these can be copied ahead of the move and again on the night; a repeat writes the same bytes.
//     report  counts, plus anything skipped and why
//
//   checkPlan(all, uidOf, home, plan) -> [] when every record and photo round-trips, else a list of problems
//
// Not moved here, on purpose: Round 1 and Round 2 keys (recal:*, r2:*), which stay where they are for the archives;
// the Worker's own state (h3-push-state, h3-cmt-push-state); push addresses and push switches (recal-fcm-token:*,
// recal-notif-prefs:*). Those move with the Worker switch, because the Worker is what reads them.

export const KINDS = ['habits', 'log', 'prof', 'vote', 'rx', 'qa', 'photo', 'cur', 'shr', 'pic', 'cmt', 'ts', 'vibe', 'sched'];
export const SPLIT = { habits: 1, log: 1, ts: 1, pic: 1 }; // kinds with a shared part and a private part, as in index.html
const WORKER_STATE = new Set(['h3-push-state', 'h3-cmt-push-state']);

const parse = (raw) => { if (raw == null) return null; if (typeof raw !== 'string') return raw; try { return JSON.parse(raw); } catch (e) { return undefined; } };

// Same rule as sharedHid in index.html, but for any person: the weekly spell, a big sky day and the coven habit are always shared, a habit is shared when its
// shared flag is set, and anything else (a private habit, or a habit since deleted) stays private.
function sharedHidOf(habits) { return (hid) => String(hid).startsWith('_spell_') || String(hid).startsWith('_sol_') || String(hid).startsWith('_coven_') || !!(habits && habits[hid] && habits[hid].shared); }

export function splitFor(kind, v, habits) {
  const s = {}, q = {}; v = v || {};
  const isShared = sharedHidOf(habits);
  if (kind === 'habits') { for (const id in v) (v[id] && v[id].shared ? s : q)[id] = v[id]; }
  else if (kind === 'pic') { for (const id in v) (v[id] && v[id].sh ? s : q)[id] = v[id]; }
  else { for (const day in v) { const row = v[day] || {}; for (const hid in row) { const t = isShared(hid) ? s : q; (t[day] || (t[day] = {}))[hid] = row[hid]; } } }
  return [s, q];
}
export function mergeParts(kind, s, q) {
  s = s || {}; q = q || {};
  if (kind === 'habits' || kind === 'pic') return Object.assign({}, s, q);
  const out = {}; for (const part of [s, q]) for (const day in part) out[day] = Object.assign(out[day] || {}, part[day]); return out;
}
export function pathFor(kind, uid, home, part) {
  if (kind === 'vote') return 'groups/' + home + '/data/' + uid + '/vote';
  if (kind === 'sched') return 'users/' + uid + '/priv/sched';
  return 'users/' + uid + '/' + (part === 'priv' ? 'priv' : 'shared') + '/' + kind;
}

export function movePlan(all, uidOf, home) {
  all = all || {};
  const records = {}, pics = {}, skipped = [], counts = {};
  const people = Object.keys(uidOf);
  const bump = (k) => { counts[k] = (counts[k] || 0) + 1; };
  for (const p of people) {
    const uid = uidOf[p];
    if (!uid) { skipped.push(p + ': no account yet'); continue; }
    records['users/' + uid + '/shared/name'] = p;
    const habits = parse(all['h3-habits-' + p]) || {};
    for (const kind of KINDS) {
      const raw = all['h3-' + kind + '-' + p];
      if (raw == null) continue;
      const v = parse(raw);
      if (v === undefined) { skipped.push('h3-' + kind + '-' + p + ': not readable JSON, left in place'); continue; }
      if (SPLIT[kind]) {
        const [s, q] = splitFor(kind, v, habits);
        records[pathFor(kind, uid, home, 'shared')] = JSON.stringify(s);
        records[pathFor(kind, uid, home, 'priv')] = JSON.stringify(q);
      } else {
        records[pathFor(kind, uid, home)] = typeof raw === 'string' ? raw : JSON.stringify(v);
      }
      bump(kind);
    }
    // Photo files: h3-pic-<Person>-<id> and the thumbnail h3-pic-<Person>-<id>-t. A file follows its index entry's sh;
    // a file with no index entry is treated as shared, the same as picSh in index.html.
    const ix = parse(all['h3-pic-' + p]) || {};
    const pre = 'h3-pic-' + p + '-';
    for (const key of Object.keys(all)) {
      if (!key.startsWith(pre)) continue;
      const id = key.slice(pre.length);
      const data = all[key];
      if (typeof data !== 'string' || !data.startsWith('data:image/')) { skipped.push(key + ': not an image, left in place'); continue; }
      if (data.length >= 3000000) { skipped.push(key + ': larger than the rules allow, left in place'); continue; }
      const m = ix[id.replace(/-t$/, '')];
      const sh = m ? !!m.sh : true;
      pics['pics/' + uid + '/' + (sh ? 'shared' : 'priv') + '/' + id] = data;
      bump(id.endsWith('-t') ? 'thumbnail' : 'photo file');
    }
  }
  const notMoved = Object.keys(all).filter(k => k.startsWith('h3-') && !WORKER_STATE.has(k) &&
    !people.some(p => KINDS.some(kind => k === 'h3-' + kind + '-' + p) || k.startsWith('h3-pic-' + p + '-')));
  const bytes = (o) => Object.values(o).reduce((n, v) => n + String(v).length, 0);
  return { records, pics, report: { people, counts, skipped, notMoved, recordBytes: bytes(records), picBytes: bytes(pics) } };
}

// Rebuilds each person's records from the plan, the way the app reads them back, and compares with the snapshot.
export function checkPlan(all, uidOf, home, plan) {
  const problems = [];
  const same = (a, b) => JSON.stringify(sortKeys(a)) === JSON.stringify(sortKeys(b));
  for (const p of Object.keys(uidOf)) {
    const uid = uidOf[p]; if (!uid) continue;
    if (plan.records['users/' + uid + '/shared/name'] !== p) problems.push(p + ': name missing');
    for (const kind of KINDS) {
      const raw = all['h3-' + kind + '-' + p];
      if (raw == null) continue;
      const want = parse(raw); if (want === undefined) continue;
      let got;
      if (SPLIT[kind]) {
        const s = plan.records[pathFor(kind, uid, home, 'shared')], q = plan.records[pathFor(kind, uid, home, 'priv')];
        if (s == null || q == null) { problems.push(p + ' ' + kind + ': a part is missing'); continue; }
        got = mergeParts(kind, JSON.parse(s), JSON.parse(q));
        // nothing private may land in the shared part
        const sharedPart = JSON.parse(s), habits = parse(all['h3-habits-' + p]) || {};
        if (kind === 'habits') for (const id in sharedPart) if (!(sharedPart[id] && sharedPart[id].shared)) problems.push(p + ' habits: private habit ' + id + ' in the shared part');
        if (kind === 'pic') for (const id in sharedPart) if (!(sharedPart[id] && sharedPart[id].sh)) problems.push(p + ' pic: private photo ' + id + ' in the shared part');
        if (kind === 'log' || kind === 'ts') for (const day in sharedPart) for (const hid in sharedPart[day]) if (!sharedHidOf(habits)(hid)) problems.push(p + ' ' + kind + ': private habit ' + hid + ' on ' + day + ' in the shared part');
      } else {
        const v = plan.records[pathFor(kind, uid, home)];
        if (v == null) { problems.push(p + ' ' + kind + ': missing'); continue; }
        got = parse(v);
      }
      if (!same(got, want)) problems.push(p + ' ' + kind + ': does not match the snapshot');
    }
    const pre = 'h3-pic-' + p + '-';
    for (const key of Object.keys(all)) {
      if (!key.startsWith(pre)) continue;
      const id = key.slice(pre.length), data = all[key];
      if (typeof data !== 'string' || !data.startsWith('data:image/') || data.length >= 3000000) continue;
      const hit = ['shared', 'priv'].map(part => plan.pics['pics/' + uid + '/' + part + '/' + id]).filter(Boolean);
      if (hit.length !== 1 || hit[0] !== data) problems.push(key + ': photo file not copied exactly once');
    }
  }
  return problems;
}
function sortKeys(v) {
  if (Array.isArray(v)) return v.map(sortKeys);
  if (v && typeof v === 'object') { const o = {}; for (const k of Object.keys(v).sort()) o[k] = sortKeys(v[k]); return o; }
  return v;
}
