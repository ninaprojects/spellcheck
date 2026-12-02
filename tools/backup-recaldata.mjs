#!/usr/bin/env node
// Backup of everything under recalData. Read only: it never writes to the database.
// Usage: node tools/backup-recaldata.mjs [outputFolder]
// Needs Node 18 or newer. Default folder: ./backups (kept out of git, because the repo is public).
// Env: SPELLCHECK_DB overrides the database address (used by the test).
import { mkdirSync, writeFileSync, existsSync, readFileSync, statSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';

const DB = (process.env.SPELLCHECK_DB || 'https://cast-and-check-default-rtdb.firebaseio.com').replace(/\/$/, '');
const outDir = process.argv[2] || 'backups';

async function getJson(url, tries = 4) {
  let last;
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error('HTTP ' + r.status + ' for ' + url.split('?')[0]);
      return await r.json();
    } catch (e) {
      last = e;
      await new Promise(res => setTimeout(res, 500 * (i + 1)));
    }
  }
  throw last;
}

// Firebase path keys cannot contain . $ # [ ] / so a key is safe to put in a URL after encoding.
async function main() {
  const shallow = await getJson(DB + '/recalData.json?shallow=true');
  if (!shallow || typeof shallow !== 'object' || !Object.keys(shallow).length) throw new Error('recalData came back empty. Nothing was saved.');
  const keys = Object.keys(shallow).sort();
  const data = {};
  for (const k of keys) {
    data[k] = await getJson(DB + '/recalData/' + encodeURIComponent(k) + '.json');
  }
  // Check: every key listed must have come back, and the key count must match.
  const missing = keys.filter(k => !(k in data));
  if (missing.length) throw new Error('Missing keys: ' + missing.slice(0, 5).join(', '));
  const nulls = keys.filter(k => data[k] === null);
  if (nulls.length) console.warn('Note: ' + nulls.length + ' key(s) were empty when read: ' + nulls.slice(0, 5).join(', '));

  const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
  mkdirSync(outDir, { recursive: true });
  const file = join(outDir, 'recalData-' + stamp + '.json');
  if (existsSync(file)) throw new Error('Refusing to overwrite ' + file);
  const body = JSON.stringify({ exportedAt: new Date().toISOString(), db: DB, keyCount: keys.length, data });
  writeFileSync(file, body, { flag: 'wx' });

  // Verify the file we wrote parses and holds every key, then write its checksum.
  const back = JSON.parse(readFileSync(file, 'utf8'));
  if (Object.keys(back.data).length !== keys.length) throw new Error('Verification failed: key count differs. Do not rely on ' + file);
  const sha = createHash('sha256').update(body).digest('hex');
  writeFileSync(file + '.sha256', sha + '  ' + file.split('/').pop() + '\n', { flag: 'wx' });

  console.log('Saved ' + file);
  console.log('Keys: ' + keys.length + '   Size: ' + (statSync(file).size / 1048576).toFixed(2) + ' MB');
  console.log('SHA-256: ' + sha);
  console.log('Verified: file re-read, every key present.');
}
main().catch(e => { console.error('BACKUP FAILED: ' + e.message); process.exit(1); });
