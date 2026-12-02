// Tests tools/backup-recaldata.mjs against a fake Firebase. Never touches the real database.
import http from 'node:http';
import { execFile } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';

const here = dirname(fileURLToPath(import.meta.url));
const script = join(here, '..', 'tools', 'backup-recaldata.mjs');
let fails = 0, writes = 0;
const check = (name, ok) => { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) fails++; };

const DATA = {
  'h3-habits-Nina': '{"a":1}',
  'h3-pic-Nina-abc': 'data:image/jpeg;base64,/9j/4AAQ',
  'r2:recal:Lauren': '{"x":2}',
  'recal-fcm-token:Nina': 'tok',
  'h3-push-state': '{"sendLog":{}}',
};
let flaky = 1;
function serve(db) {
  return http.createServer((req, res) => {
    if (req.method !== 'GET') writes++;
    const u = new URL(req.url, 'http://x');
    if (u.pathname === '/recalData.json' && u.searchParams.get('shallow') === 'true') {
      res.end(JSON.stringify(Object.fromEntries(Object.keys(db).map(k => [k, true])))); return;
    }
    const m = u.pathname.match(/^\/recalData\/(.+)\.json$/);
    if (m) {
      if (flaky-- > 0) { res.statusCode = 503; res.end('x'); return; }  // first read fails once, script must retry
      res.end(JSON.stringify(db[decodeURIComponent(m[1])] ?? null)); return;
    }
    res.statusCode = 404; res.end();
  });
}
// async, because the fake Firebase lives in this process and must keep answering
const run = (port, dir) => new Promise(res => execFile('node', [script, dir], { env: { ...process.env, SPELLCHECK_DB: 'http://127.0.0.1:' + port }, encoding: 'utf8' }, (err, stdout, stderr) => res({ status: err ? (err.code ?? 1) : 0, stdout, stderr })));

const s1 = serve(DATA); await new Promise(r => s1.listen(0, r));
const dir = mkdtempSync(join(tmpdir(), 'bk-'));
const r = await run(s1.address().port, dir);
check('backup exits 0 and reports verified', r.status === 0 && /Verified/.test(r.stdout));
const files = readdirSync(dir);
const jf = files.find(f => f.endsWith('.json'));
check('writes a dated json file and a checksum file', !!jf && files.some(f => f.endsWith('.sha256')));
const body = jf ? readFileSync(join(dir, jf), 'utf8') : '{}';
const parsed = JSON.parse(body);
check('every key and value is in the file, unchanged', Object.keys(DATA).every(k => parsed.data[k] === DATA[k]) && parsed.keyCount === 5);
check('checksum matches the file', jf && readFileSync(join(dir, jf + '.sha256'), 'utf8').startsWith(createHash('sha256').update(body).digest('hex')));
check('retried the failed read (503) and still finished', r.status === 0);
check('read only: the script made no write requests', writes === 0);
s1.close();

const s2 = serve({}); await new Promise(r => s2.listen(0, r));
const dir2 = mkdtempSync(join(tmpdir(), 'bk-'));
const r2 = await run(s2.address().port, dir2);
check('empty recalData fails loudly and saves nothing', r2.status === 1 && readdirSync(dir2).length === 0);
s2.close();

console.log(fails ? 'backup_test.mjs: SOMETHING FAILED' : 'backup_test.mjs: ALL PASSED');
process.exit(fails ? 1 : 0);
