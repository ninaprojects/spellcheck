// Two groups, step 3 (Dec 2026): checks firebase-rules.json with targaryen, a local copy of
// Firebase's rule language. Nothing here touches the real database.
const path = require('path');
const targaryen = require('targaryen');
const rules = require(path.join(__dirname, '..', '..', 'firebase-rules.json'));
let fails = 0, checks = 0;
const ck = (name, ok, extra) => { checks++; if (!ok) { fails++; console.log('FAIL ' + name + (extra ? ' ' + extra : '')); } };
const NOW = 1765300000000;
const N = 'uNina', L = 'uLauren', E = 'uErin', O = 'uOlivia', X = 'uStranger', K = 'uKellye';
const base = {
  admins: { [N]: true },
  users: {
    [N]: { person: 'Nina', at: NOW, shared: { post1: 'hi' }, personal: { letter: 'private' } },
    [E]: { name: 'Erin', at: NOW },
    [X]: { name: 'Stranger', at: NOW, shared: { p: 'x' } }
  },
  claims: { Nina: N },
  recalData: { 'h3-habits-Nina': '{}' }
};
const raw = (data) => (data && data.snapshot ? data.snapshot('/').val() : data);
const db = (data, uid) => targaryen.database(rules, raw(data)).as(uid ? { uid } : null);
const can = (r) => r.allowed;
const create = (uid, gid, name, code) => ({
  ['groups/' + gid + '/info']: { name, by: uid, at: NOW },
  ['codes/' + code]: { g: gid, n: name },
  ['groups/' + gid + '/members/' + uid]: { seat: '1', code, at: NOW },
  ['groups/' + gid + '/seats/1']: uid
});
const join = (uid, gid, code, seat, friendsWith = []) => {
  const p = {
    ['groups/' + gid + '/members/' + uid]: { seat: String(seat), code, at: NOW },
    ['groups/' + gid + '/seats/' + seat]: uid
  };
  for (const f of friendsWith) {
    p['friends/' + uid + '/' + f] = { via: gid, at: NOW };
    p['friends/' + f + '/' + uid] = { via: gid, at: NOW };
  }
  return p;
};

// Old data is untouched by the new rules
ck('recalData still public read', can(db(base).read('recalData')));
ck('recalData still public write', can(db(base).write('recalData/h3-test', 'x')));

// Creating a group
let r = db(base, N).update('/', create(N, 'test-one', 'Test one', 'ABCD2345'));
ck('Nina (admin) can create a group with code, member and seat', can(r), r.info);
let d1 = r.newDatabase;
r = db(base, E).update('/', create(E, 'erin-grp', 'Erin group', 'EEEE2345'));
ck('a non-admin cannot create a group without a slot', !can(r));
ck('bad group id is refused', !can(db(base, N).update('/', create(N, 'Bad Id!', 'x', 'ABCD2346'))));
ck('bad code shape is refused', !can(db(base, N).update('/', create(N, 'test-two', 'x', 'abc'))));
ck('creator cannot reuse a code that exists', !can(db(d1, N).update('/', create(N, 'test-two', 'x', 'ABCD2345'))));
ck('creator can rename the group', can(db(d1, N).write('groups/test-one/info/name', 'Renamed')));
ck('creator cannot hand the group to someone else', !can(db(d1, N).write('groups/test-one/info', { name: 'x', by: E, at: NOW })));
ck('a stranger cannot rename the group', !can(db(d1, X).write('groups/test-one/info/name', 'mine')));

// Reading
ck('member reads the group', can(db(d1, N).read('groups/test-one')));
ck('non-member cannot read the group', !can(db(d1, E).read('groups/test-one')));
ck('signed-out cannot read the group', !can(db(d1).read('groups/test-one')));
ck('signed-in person with a code can read what it opens', can(db(d1, E).read('codes/ABCD2345')));
ck('nobody can list all codes', !can(db(d1, E).read('codes')));
ck('signed-out cannot read a code', !can(db(d1).read('codes/ABCD2345')));
ck('signed-in person can count seats before joining', can(db(d1, E).read('groups/test-one/seats')));

// Joining
r = db(d1, E).update('/', join(E, 'test-one', 'ABCD2345', 2, [N]));
ck('Erin joins with a valid code, a free seat, and friends Nina', can(r), r.info);
let d2 = r.newDatabase;
ck('Erin now reads the group', can(db(d2, E).read('groups/test-one')));
ck('wrong code is refused', !can(db(d1, E).update('/', join(E, 'test-one', 'ZZZZ2345', 2))));
r = db(d1, N).update('/', create(N, 'test-two', 'Test two', 'QQQQ2345'));
ck('Nina makes a second test group', can(r), r.info);
ck('a code for another group is refused', !can(db(r.newDatabase, E).update('/', join(E, 'test-one', 'QQQQ2345', 2))));
ck('a taken seat is refused', !can(db(d2, X).update('/', join(X, 'test-one', 'ABCD2345', 2))));
ck('seat 9 does not exist', !can(db(d1, E).update('/', join(E, 'test-one', 'ABCD2345', 9))));
ck('cannot take a seat for someone else', !can(db(d1, X).update('/', { 'groups/test-one/seats/3': E, 'groups/test-one/members/uErin': { seat: '3', code: 'ABCD2345', at: NOW } })));
ck('a second seat for the same person is refused', !can(db(d2, E).write('groups/test-one/seats/3', E)));
ck('a seat without a member entry is refused', !can(db(d1, E).write('groups/test-one/seats/3', E)));
ck('a member entry without a seat is refused', !can(db(d1, E).write('groups/test-one/members/' + E, { seat: '3', code: 'ABCD2345', at: NOW })));
ck('joining twice is refused', !can(db(d2, E).update('/', join(E, 'test-one', 'ABCD2345', 4))));

// The cap of 8
let full = d1;
['u2', 'u3', 'u4', 'u5', 'u6', 'u7', 'u8'].forEach((u, i) => { const res = db(full, u).update('/', join(u, 'test-one', 'ABCD2345', i + 2)); if (!res.allowed) ck('fill seat ' + (i + 2), false, res.info); full = res.newDatabase; });
ck('the group is full at 8', Object.keys(full.snapshot('groups/test-one/seats').val() || {}).length === 8);
let ninth = false; for (let s = 1; s <= 9; s++) { if (db(full, 'u9').update('/', join('u9', 'test-one', 'ABCD2345', s)).allowed) ninth = true; }
ck('a ninth person cannot get in through any seat', !ninth);

// Leaving
r = db(d2, E).update('/', { ['groups/test-one/members/' + E]: null, 'groups/test-one/seats/2': null });
ck('Erin can leave (member entry and seat)', can(r), r.info);
ck('Erin cannot remove Nina', !can(db(d2, E).update('/', { ['groups/test-one/members/' + N]: null, 'groups/test-one/seats/1': null })));

// Group data and group habits
ck('member writes her own group data', can(db(d2, E).write('groups/test-one/data/' + E + '/vote', 'walk')));
ck('member cannot write someone else\'s group data', !can(db(d2, E).write('groups/test-one/data/' + N + '/vote', 'walk')));
ck('non-member cannot write group data', !can(db(d2, X).write('groups/test-one/data/' + X + '/vote', 'walk')));
r = db(d2, E).write('groups/test-one/habits/h1', { name: 'Walk', by: E, at: NOW });
ck('member starts a group habit', can(r), r.info);
ck('another member cannot edit it', !can(db(r.newDatabase, N).write('groups/test-one/habits/h1', { name: 'Run', by: N, at: NOW })));
ck('unknown keys inside a group are refused', !can(db(d2, N).write('groups/test-one/whatever', 1)));

// Friends and shared posts
ck('Nina can read Erin as a friend entry', can(db(d2, N).read('friends/' + E + '/' + N)));
ck('Erin reads Nina\'s shared posts', can(db(d2, E).read('users/' + N + '/shared')));
ck('Erin cannot read Nina\'s personal habits', !can(db(d2, E).read('users/' + N + '/personal')));
ck('Erin cannot read Nina\'s whole record', !can(db(d2, E).read('users/' + N)));
ck('a stranger cannot read Nina\'s shared posts', !can(db(d2, X).read('users/' + N + '/shared')));
ck('a stranger cannot make himself a friend', !can(db(d2, X).write('friends/' + X + '/' + N, { via: 'test-one', at: NOW })));
ck('a friend entry needs both people in the group', !can(db(d1, E).write('friends/' + E + '/' + N, { via: 'test-one', at: NOW })));
ck('either friend can remove the friendship', can(db(d2, N).write('friends/' + E + '/' + N, null)));
ck('Nina writes her own shared posts', can(db(d2, N).write('users/' + N + '/shared/p2', 'hello')));
ck('Erin cannot write into Nina\'s shared posts', !can(db(d2, E).write('users/' + N + '/shared/p2', 'hello')));

// New data mode (step 4 part one): private parts, photo files, the group list on your record, the vote
const IMG = 'data:image/jpeg;base64,AAAA';
ck('Nina writes her private part', can(db(d2, N).write('users/' + N + '/priv/habits', '{}')));
ck('Erin cannot read Nina\'s private part', !can(db(d2, E).read('users/' + N + '/priv/habits')));
ck('Nina updates her group list without losing her record', can(db(d2, N).update('users/' + N, { groups: { 'test-one': NOW } })));
r = db(d2, N).update('/', { ['users/' + N + '/shared/habits']: '{}', ['users/' + N + '/priv/habits']: '{}' });
ck('one write saves both parts', can(r), r.info);
ck('a member saves her vote in the group', can(db(d2, E).write('groups/test-one/data/' + E + '/vote', '{"2026-12-14":"walk"}')));
ck('Nina saves a shared photo file', can(db(d2, N).write('pics/' + N + '/shared/p1', IMG)));
ck('Nina saves a private photo file', can(db(d2, N).write('pics/' + N + '/priv/p1', IMG)));
r = db(d2, N).write('pics/' + N + '/shared/p1', IMG);
ck('Erin, a friend, reads Nina\'s shared photo', can(db(r.newDatabase, E).read('pics/' + N + '/shared/p1')));
r = db(d2, N).write('pics/' + N + '/priv/p1', IMG);
ck('Erin cannot read Nina\'s private photo', !can(db(r.newDatabase, E).read('pics/' + N + '/priv/p1')));
ck('a stranger cannot read Nina\'s shared photo', !can(db(d2, X).read('pics/' + N + '/shared/p1')));
ck('Erin cannot write Nina\'s photos', !can(db(d2, E).write('pics/' + N + '/shared/p2', IMG)));
ck('a photo file must be an image', !can(db(d2, N).write('pics/' + N + '/shared/p3', 'hello')));
ck('a photo file has a size limit', !can(db(d2, N).write('pics/' + N + '/shared/p4', 'data:image/jpeg;base64,' + 'A'.repeat(3000000))));
ck('nothing else lives under pics', !can(db(d2, N).write('pics/' + N + '/other/p1', IMG)));

// Join tickets (step 6 prep): staged/<Person> = {g, code, seat}, written by Nina in the console
const COV = { ...base, users: { ...base.users, [K]: { person: 'Kellye', at: NOW } }, claims: { Nina: N, Kellye: K } };
let cov = db(COV, N).update('/', create(N, 'coven', 'The coven', 'COVENABC')).newDatabase.snapshot('/').val();
cov.staged = { Kellye: { g: 'coven', code: 'COVENABC', seat: '2' }, Lauren: { g: 'coven', code: 'COVENABC', seat: '3' } };
ck('Kellye reads her own ticket', can(db(cov, K).read('staged/Kellye')));
ck('Kellye cannot read Lauren\'s ticket', !can(db(cov, K).read('staged/Lauren')));
ck('a stranger cannot read a ticket', !can(db(cov, X).read('staged/Kellye')));
ck('tickets cannot be listed', !can(db(cov, K).read('staged')));
ck('Kellye cannot change her ticket', !can(db(cov, K).write('staged/Kellye/seat', '1')));
ck('Kellye cannot write a ticket for someone else', !can(db(cov, K).write('staged/Carolina', { g: 'coven', code: 'COVENABC', seat: '4' })));
const kJoin = { ...join(K, 'coven', 'COVENABC', 2, [N]), ['users/' + K + '/groups/coven']: NOW, ['staged/Kellye']: null };
r = db(cov, K).update('/', kJoin);
ck('Kellye joins on her ticket in one write', can(r), r.info);
if (can(r)) {
  const after = r.newDatabase;
  ck('after joining, Kellye and Nina read each other\'s shared posts', can(db(after, K).read('users/' + N + '/shared')) && can(db(after, N).read('users/' + K + '/shared')));
  ck('the ticket is gone', raw(after).staged.Kellye === undefined);
}
ck('a ticket cannot be used for a seat someone holds', !can(db(cov, K).update('/', { ...join(K, 'coven', 'COVENABC', 1, [N]), ['staged/Kellye']: null })));
ck('Lauren cannot join on Kellye\'s ticket without claiming Kellye', !can(db(cov, L).update('/', { ['staged/Kellye']: null })));

// Nina (admin) writes the tickets for the group she made, in the same write as the group
const SET = { ...create(N, 'coven', 'The coven', 'COVENABC'),
  'staged/Kellye': { g: 'coven', code: 'COVENABC', seat: '2' }, 'staged/Lauren': { g: 'coven', code: 'COVENABC', seat: '3' } };
ck('an admin creates the group and its tickets in one write', can(db(COV, N).update('/', SET)), db(COV, N).update('/', SET).info);
ck('a non-admin cannot write a ticket', !can(db(COV, K).update('/', { ...create(K, 'kgroup', 'K', 'KGROUPAB'), 'staged/Lauren': { g: 'kgroup', code: 'KGROUPAB', seat: '2' } })));
ck('an admin cannot write a ticket for a group she did not make', !can(db({ ...cov, admins: { [N]: true, [K]: true } }, K).write('staged/Carolina', { g: 'coven', code: 'COVENABC', seat: '4' })));
ck('a ticket needs a seat from 1 to 8', !can(db(cov, N).write('staged/Carolina', { g: 'coven', code: 'COVENABC', seat: '9' })));
ck('the admin can take a ticket back', can(db(cov, N).write('staged/Lauren', null)));

// The move window (step 6): while move/open is on (set in the console only), the admin who made the group may write
// its members' shared and private records, photo files and group data. Nothing else, and nothing once it is closed.
{
  const MV = JSON.parse(JSON.stringify(raw(db({ ...base, users: { ...base.users, [L]: { person: 'Lauren', at: NOW } }, claims: { Nina: N, Lauren: L } }, N).update('/', { ...create(N, 'coven', 'the coven', 'COVENABC') }).newDatabase)));
  MV.groups.coven.members[L] = { seat: '3', code: 'COVENABC', at: NOW }; MV.groups.coven.seats['3'] = L;
  const IMG = 'data:image/jpeg;base64,AAAA';
  const moveWrite = { ['/users/' + L + '/shared/habits']: '{}', ['/users/' + L + '/priv/habits']: '{}', ['/users/' + L + '/shared/name']: 'Lauren', ['/pics/' + L + '/shared/p1']: IMG, ['/pics/' + L + '/priv/p2']: IMG, ['/groups/coven/data/' + L + '/vote']: '{}' };
  const open = { ...MV, move: { open: true, g: 'coven' } };
  ck('move window closed: the admin cannot write a member\'s records', !can(db(MV, N).update('/', moveWrite)));
  let r = db(open, N).update('/', moveWrite);
  ck('move window open: the admin moves a member\'s records, photos and vote in one write', can(r), r.info);
  ck('move window open: still no writing outside shared and priv (her name claim)', !can(db(open, N).write('users/' + L + '/person', 'Nina')));
  ck('move window open: a member who is not the group\'s maker cannot write someone else\'s records', !can(db(open, L).write('users/' + N + '/shared/habits', '{}')));
  ck('move window open: the admin cannot write someone outside the group', !can(db(open, N).write('users/' + E + '/shared/habits', '{}')));
  ck('move window open: the admin cannot write a stranger\'s photos', !can(db(open, N).write('pics/' + X + '/shared/p', IMG)));
  ck('move window open for another group: nothing', !can(db({ ...MV, move: { open: true, g: 'other' } }, N).update('/', moveWrite)));
  ck('move window: a non-admin who made the group cannot use it', !can(db({ ...open, admins: {} }, N).update('/', moveWrite)));
  ck('move window: nobody can open it from the app', !can(db(MV, N).write('move', { open: true, g: 'coven' })));
  ck('move window: photo files still have to be images under the limit', !can(db(open, N).write('pics/' + L + '/shared/p3', 'hello')));
  ck('move window: the admin can read whether it is open', can(db(open, N).read('move')) && !can(db(open, L).read('move')));
  ck('move window: owners still write their own records as before', can(db(MV, L).write('users/' + L + '/shared/habits', '{}')));
}

// Admin list
ck('Nina reads her own admin flag', can(db(base, N).read('admins/' + N)));
ck('nobody can make themselves an admin', !can(db(base, E).write('admins/' + E, true)));
ck('Nina cannot change admins from the app', !can(db(base, N).write('admins/' + E, true)));

// Sign-in records from step 2b still behave
ck('claim a free name', can(db(base, L).write('claims/Lauren', L)));
ck('cannot take a claimed name', !can(db(base, E).write('claims/Nina', E)));
// Unique names (roadmap step 2 part A, Dec 21, 2026): a name belongs to one person. A new person's name and its claim,
// claims/<name in lower case without . # $ [ ] />, land in one write. The coven's four names are taken in every spelling.
{
  const nm = (uid, name, key) => ({ ['users/' + uid + '/name']: name, ['users/' + uid + '/at']: NOW, ['claims/' + key]: uid });
  const C = { ...base, claims: { Nina: N, Lauren: L, Kellye: K, Carolina: 'uCaro' }, users: { ...base.users, [O]: undefined } };
  delete C.users[O];
  r = db(C, O).update('/', nm(O, 'Olivia', 'olivia'));
  ck('names: a new person saves a name and claims it in one write', can(r), r.info);
  const C2 = r.newDatabase;
  ck('names: nobody else can take it', !can(db(C2, X).update('/', nm(X, 'Olivia', 'olivia'))));
  ck('names: not in another case either', !can(db(C2, X).update('/', nm(X, 'OLIVIA', 'olivia'))) && !can(db(C2, X).update('/', nm(X, 'olivia', 'olivia'))));
  ck('names: not with a period either', !can(db(C2, X).update('/', nm(X, 'Olivia.', 'olivia'))));
  ck('names: the claim key must be the name as typed, lowered', !can(db(C, X).update('/', nm(X, 'Olivia', 'Olivia'))) && !can(db(C, X).update('/', nm(X, 'Olivia', 'olivia r'))));
  ck('names: a claim must match your own name', !can(db(C, X).write('claims/olivia', X)) && !can(db(C, X).write('claims/someone', X)));
  ck('names: a name cannot be saved without its claim', !can(db(C, X).update('/', { ['users/' + X + '/name']: 'Zed', ['users/' + X + '/at']: NOW })));
  ck('names: a name cannot use a claim held by someone else', !can(db(C2, X).update('/', { ['users/' + X + '/name']: 'Olivia', ['users/' + X + '/at']: NOW })));
  ck('names: the coven names are taken in any spelling', ['lauren', 'nina', 'kellye', 'carolina'].every(k => !can(db(C, X).update('/', nm(X, k[0].toUpperCase() + k.slice(1), k)))) && !can(db(C, X).update('/', nm(X, 'Lauren.', 'lauren'))));
  r = db(C, X).update('/', nm(X, 'Lauren V.', 'lauren v'));
  ck('names: a different name like Lauren V. is fine', can(r), r.info);
  ck('names: no leading, trailing or double spaces', !can(db(C, X).update('/', nm(X, ' Zed', ' zed'))) && !can(db(C, X).update('/', nm(X, 'Zed ', 'zed '))) && !can(db(C, X).update('/', nm(X, 'Ze  d', 'ze  d'))));
  ck('names: saving your own claimed name again is fine', can(db(C2, O).update('/', nm(O, 'Olivia', 'olivia'))));
  ck('names: a claim cannot be removed or handed over', !can(db(C2, O).write('claims/olivia', null)) && !can(db(C2, O).write('claims/olivia', X)));
  ck('names: one name can be looked up when signed in', can(db(C2, X).read('claims/olivia')) && !can(db(C2, null).read('claims/olivia')));
  ck('names: the list of names cannot be read', !can(db(C2, X).read('claims')) && !can(db(C2, N).read('claims')));
  ck('names: the coven claims still work as before', can(db({ ...base, claims: {} }, L).write('claims/Lauren', L)));
  ck('names: the name friends see must be your own', can(db(C2, O).write('users/' + O + '/shared/name', 'Olivia')) && !can(db(C2, O).write('users/' + O + '/shared/name', 'Lauren')) && can(db(base, N).write('users/' + N + '/shared/name', 'Nina')) && !can(db(base, N).write('users/' + N + '/shared/name', 'Nina R')));
  // Changing a name later (roadmap step 6, Dec 23, 2026): the same one write, with the name friends see. The key never moves.
  const chg = (uid, name, key) => ({ ['users/' + uid + '/name']: name, ['users/' + uid + '/shared/name']: name, ['claims/' + key]: uid });
  r = db(C2, O).update('/', chg(O, 'Liv', 'liv'));
  ck('change name: a new free name, its claim and what friends see in one write', can(r), r.info);
  ck('change name: the old name stays held, so nobody else can take it', !can(db(r.newDatabase, X).update('/', nm(X, 'Olivia', 'olivia'))));
  r = db(C, N).update('/', chg(N, 'Nina Bee', 'nina bee'));
  ck('change name: a coven member can, and can go back to the first name', can(r) && can(db(r.newDatabase, N).write('users/' + N + '/shared/name', 'Nina')), r.info);
  ck('change name: not to a name someone holds', !can(db(C2, X).update('/', chg(X, 'Olivia', 'olivia'))) && !can(db(C2, N).update('/', chg(N, 'Olivia', 'olivia'))));
  // What the push Worker and the phones use (roadmap step 6). The Worker's own sign-in is not held by these rules.
  ck('push: your own address, switches and schedule can be saved', ['push/web', 'push/ios', 'notif', 'sched'].every(k => can(db(C2, O).write('users/' + O + '/priv/' + k, '{}'))));
  ck('push: nobody else can read or change them', ['push/web', 'push/ios', 'notif', 'sched'].every(k => !can(db(C2, X).read('users/' + O + '/priv/' + k)) && !can(db(C2, X).write('users/' + O + '/priv/' + k, '{}'))));
  ck('push: the Worker keeps its notes where no phone can look', [null, X, N].every(u => !can(db(C2, u).read('worker/social')) && !can(db(C2, u).write('worker/social', '{}'))));
  ck('push: the console switches can be read and never written by a phone', ['pushSource', 'oldData'].every(k => can(db(C2, null).read('config/' + k)) && !can(db(C2, N).write('config/' + k, 'new'))));
  ck('names: accounts keep saving other things', can(db(base, E).update('/', { ['users/' + E + '/how']: 'phone' })));
}
ck('unknown root paths stay closed', !can(db(base, N).write('somewhere', 1)) && !can(db(base, N).read('somewhere')));

// Start a group and invites (two groups, step 7, Release A): anyone signed in can start up to 3 groups, one numbered slot
// each (made/<uid>/1..3, written once, never removed). invites/<CODE> is public by exact code: the group name and, per
// seat, a first name and a small photo, written only by whoever holds that seat.
const start = (uid, gid, name, code, slot, f) => ({
  ...create(uid, gid, name, code),
  ['made/' + uid + '/' + slot]: gid,
  ['users/' + uid + '/groups/' + gid]: NOW,
  ['invites/' + code + '/n']: name,
  ['invites/' + code + '/s/1']: { f: f || 'Erin', at: NOW }
});
r = db(base, E).update('/', start(E, 'g-erin1', 'Run club', 'RUNC2345', 1));
ck('Erin starts a group in slot 1, with its invite record', can(r), r.info);
let s1 = r.newDatabase;
ck('Erin reads her own slots', can(db(s1, E).read('made/' + E)));
ck('nobody else reads her slots', !can(db(s1, N).read('made/' + E)));
ck('a slot cannot be reused', !can(db(s1, E).update('/', start(E, 'g-erin2', 'Two', 'TWOO2345', 1))));
ck('a slot cannot be removed', !can(db(s1, E).write('made/' + E + '/1', null)));
ck('slot 4 does not exist', !can(db(s1, E).update('/', start(E, 'g-erin4', 'Four', 'FOUR2345', 4))));
ck('a slot cannot point at someone else\'s group', !can(db(d1, E).write('made/' + E + '/2', 'test-one')));
ck('a group without a slot is refused', !can(db(s1, E).update('/', create(E, 'g-noslot', 'No', 'NOSL2345'))));
let s3 = s1;
[2, 3].forEach(n => { const res = db(s3, E).update('/', start(E, 'g-erin' + (n + 1), 'G' + n, 'GGG' + n + '2345', n)); if (!res.allowed) ck('slot ' + n, false, res.info); s3 = res.newDatabase; });
ck('three groups started', Object.keys(s3.snapshot('made/' + E).val() || {}).length === 3);
let fourth = false; for (let n = 1; n <= 4; n++) if (db(s3, E).update('/', start(E, 'g-erin9', 'Nine', 'NINE2345', n)).allowed) fourth = true;
ck('a fourth group is refused in every slot', !fourth);
ck('anyone can read an invite by its code, signed out too', can(db(s1, null).read('invites/RUNC2345')) && can(db(s1, X).read('invites/RUNC2345')));
ck('nobody can list invites', !can(db(s1, null).read('invites')) && !can(db(s1, E).read('invites')));
ck('the invite name must match the group name', !can(db(s1, E).write('invites/RUNC2345/n', 'Something else')));
ck('a stranger cannot write the invite name', !can(db(s1, X).write('invites/RUNC2345/n', 'Run club')));
ck('a seat holder updates their own invite face', can(db(s1, E).write('invites/RUNC2345/s/1', { f: 'Erin', p: IMG, at: NOW })));
ck('nobody else can write that seat', !can(db(s1, X).write('invites/RUNC2345/s/1', { f: 'X', at: NOW })) && !can(db(s1, X).write('invites/RUNC2345/s/2', { f: 'X', at: NOW })));
ck('an invite photo has a small size limit', !can(db(s1, E).write('invites/RUNC2345/s/1', { f: 'Erin', p: 'data:image/jpeg;base64,' + 'A'.repeat(20000), at: NOW })));
ck('an invite photo must be an image', !can(db(s1, E).write('invites/RUNC2345/s/1', { f: 'Erin', p: 'hello', at: NOW })));
ck('nothing else goes in an invite', !can(db(s1, E).write('invites/RUNC2345/s/1', { f: 'Erin', at: NOW, uid: E })) && !can(db(s1, E).write('invites/RUNC2345/x', 1)));
r = db(s1, O).update('/', { ...join(O, 'g-erin1', 'RUNC2345', 2, [E]), ['users/' + O + '/name']: 'Olivia', 'claims/olivia': O, ['users/' + O + '/at']: NOW, ['users/' + O + '/groups/g-erin1']: NOW, 'invites/RUNC2345/s/2': { f: 'Olivia', at: NOW } });
ck('Olivia joins and adds her invite face in one write', can(r), r.info);
let s2 = r.newDatabase;
ck('Olivia reads her friends list', can(db(s2, O).read('friends/' + O)));
ck('nobody reads someone else\'s friends list', !can(db(s2, E).read('friends/' + O)) && !can(db(s2, X).read('friends/' + O)));
r = db(s2, O).update('/', { ['groups/g-erin1/members/' + O]: null, 'groups/g-erin1/seats/2': null, ['users/' + O + '/groups/g-erin1']: null, 'invites/RUNC2345/s/2': null });
ck('Olivia leaves and takes her invite face with her', can(r), r.info);
ck('the friendship stays when she leaves', r.allowed && r.newDatabase.snapshot('friends/' + O + '/' + E).exists());
ck('Erin cannot remove Olivia\'s invite face', !can(db(s2, E).write('invites/RUNC2345/s/2', null)));
ck('the admin still starts groups the old way', can(db(base, N).update('/', create(N, 'admin-grp', 'Admin', 'ADMN2345'))));

// The console switch (step 6): config/dataMode is read by every phone, signed in or not, and only the console writes it
const CFG = { ...base, config: { dataMode: 'new' } };
ck('a signed-out phone can read the switch', can(db(CFG, null).read('config/dataMode')));
ck('a signed-in phone can read the switch', can(db(CFG, K).read('config/dataMode')));
ck('nobody can flip the switch from the app, not even an admin', !can(db(CFG, N).write('config/dataMode', 'old')) && !can(db(CFG, null).write('config/dataMode', 'old')) && !can(db(CFG, X).write('config', null)));

// The usage counter (roadmap 1c, Dec 20, 2026): each account adds only to its own counts, only known count names and
// only numbers, and only an admin (Nina) can read any of it, so nobody sees anyone's counts, their own included.
{
  const U = { ...base, usage: { [K]: { '2026-12-20': { open: 2 } }, [L]: { '2026-12-20': { open: 1 } } } };
  ck('usage: a person adds to her own count', can(db(U, K).write('usage/' + K + '/2026-12-20/open', 3)));
  ck('usage: a multi-path update of her own counts works', can(db(U, K).update('/', { ['/usage/' + K + '/2026-12-21/open']: 1, ['/usage/' + K + '/2026-12-21/o_morn']: 1, ['/usage/' + K + '/2026-12-21/app_home']: 1, ['/usage/' + K + '/2026-12-21/p_brew']: 1, ['/usage/' + K + '/2026-12-21/v_Ab3dE6gH']: 1, ['/usage/' + K + '/2026-12-21/notif_on']: 1 })));
  ck('usage: she cannot write anyone else\'s counts', !can(db(U, K).write('usage/' + L + '/2026-12-20/open', 5)));
  ck('usage: signed out writes nothing', !can(db(U, null).write('usage/' + K + '/2026-12-20/open', 5)));
  ck('usage: only known count names', !can(db(U, K).write('usage/' + K + '/2026-12-20/note', 1)) && !can(db(U, K).write('usage/' + K + '/2026-12-20/p_Brew', 1)) && !can(db(U, K).write('usage/' + K + '/2026-12-20/tab_secret', 1)));
  ck('usage: only numbers, never text', !can(db(U, K).write('usage/' + K + '/2026-12-20/open', 'hello')) && !can(db(U, K).write('usage/' + K + '/2026-12-20/open', -1)) && !can(db(U, K).write('usage/' + K + '/2026-12-20/open', { a: 1 })));
  ck('usage: only date-shaped days', !can(db(U, K).write('usage/' + K + '/today/open', 1)) && !can(db(U, K).write('usage/' + K + '/2026-12-20x/open', 1)));
  ck('usage: she can clear her own old day', can(db(U, K).write('usage/' + K + '/2026-12-20', null)));
  ck('usage: she cannot wipe her whole record or anyone\'s', !can(db(U, K).write('usage/' + K, null)) && !can(db(U, K).write('usage', null)) && !can(db(U, K).write('usage/' + L + '/2026-12-20', null)));
  ck('usage: the admin (Nina) reads everyone\'s counts', can(db(U, N).read('usage')) && can(db(U, N).read('usage/' + K)));
  ck('usage: a person cannot read her own counts or anyone else\'s', !can(db(U, K).read('usage/' + K)) && !can(db(U, K).read('usage/' + L)) && !can(db(U, K).read('usage')));
  ck('usage: signed out reads nothing', !can(db(U, null).read('usage')) && !can(db(U, null).read('usage/' + K + '/2026-12-20')));
}

// Deleting an account (Dec 24, 2026): everything of hers goes in one write, the name included, so somebody else can have it.
{
  const start = db(base, N).update('/', { ...create(N, 'sage', 'sagechicks', 'SAGE2345'), 'invites/SAGE2345/n': 'sagechicks', 'invites/SAGE2345/s/1': { f: 'Nina', at: NOW } }).newDatabase;
  const inn = db(start, O).update('/', { ...join(O, 'sage', 'SAGE2345', 2, [N]), ['users/' + O]: { name: 'Olivia', at: NOW, groups: { sage: NOW }, shared: { name: 'Olivia' }, priv: { log: '{}' } },
    'claims/olivia': O, 'invites/SAGE2345/s/2': { f: 'Olivia', at: NOW }, ['usage/' + O + '/2026-12-24/open']: 2 });
  ck('delete: the person is set up', can(inn), inn.info);
  let D = db(inn.newDatabase, O).write('groups/sage/data/' + O + '/vote', '{}').newDatabase;
  D = db(D, O).write('pics/' + O + '/shared/p1', 'data:image/jpeg;base64,xx').newDatabase;
  const gone = { ['users/' + O]: null, 'claims/olivia': null, ['pics/' + O]: null, ['usage/' + O]: null, ['groups/sage/members/' + O]: null, 'groups/sage/seats/2': null,
    ['groups/sage/data/' + O]: null, 'invites/SAGE2345/s/2': null, ['friends/' + O + '/' + N]: null, ['friends/' + N + '/' + O]: null };
  const all = db(D, O).update('/', gone);
  ck('delete: everything goes in one write', can(all), all.info);
  const left = JSON.stringify(raw(all.newDatabase));
  ck('delete: nothing of theirs is left', !left.includes(O) && !left.includes('Olivia'), left);
  ck('delete: the group and Nina are untouched', !!raw(all.newDatabase).groups.sage.members[N] && raw(all.newDatabase).users[N].person === 'Nina');
  ck('delete: the next person can have the name', can(db(all.newDatabase, X).update('/', { ['users/' + X + '/name']: 'Olivia', 'claims/olivia': X })));
  ck('delete: a name cannot be let go while the account stays', !can(db(D, O).write('claims/olivia', null)));
  ck('delete: nor the counts', !can(db(D, O).write('usage/' + O, null)));
  ck('delete: nobody else can do it', !can(db(D, X).update('/', gone)) && !can(db(D, N).update('/', gone)));
  ck('delete: a coven name is never let go', !can(db(base, N).update('/', { ['users/' + N]: null, 'claims/Nina': null })));
  const S = db(base, E).update('/', { ...create(E, 'erin-grp', 'Erin group', 'EEEE2345'), ['made/' + E + '/1']: 'erin-grp' }).newDatabase;
  ck('delete: a used group slot goes only with the account', !can(db(S, E).write('made/' + E + '/1', null)) && can(db(S, E).update('/', { ['users/' + E]: null, ['made/' + E + '/1']: null })));
}

console.log('rules_test.js: ' + checks + ' checks, ' + fails + ' failed');
process.exit(fails ? 1 : 0);
