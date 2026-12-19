// Keeps the content security policy's script fingerprint in step with index.html (Dec 18, 2026).
// The policy (the <meta http-equiv="Content-Security-Policy"> tag near the top of index.html) lets the
// browser run only the app's own inline script, matched by its sha256 fingerprint. Any change to that
// script changes the fingerprint, so after editing index.html run:
//   node tools/csp-hash.mjs          rewrites the fingerprint in place
//   node tools/csp-hash.mjs --check  exits 1 if it is out of date (tests/t_csp.py runs this)
import { readFileSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const file = join(dirname(fileURLToPath(import.meta.url)), '..', 'index.html');
const html = readFileSync(file, 'utf8');

// Every inline script (a <script> tag with no src). The fingerprint covers the exact text between the tags.
const inline = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const hashes = inline.map(t => `'sha256-${createHash('sha256').update(t, 'utf8').digest('base64')}'`);

const meta = html.match(/<meta http-equiv="Content-Security-Policy" content="([^"]*)">/);
if (!meta) { console.error('csp-hash: no Content-Security-Policy meta tag in index.html'); process.exit(1); }
const policy = meta[1];
const script = policy.split(';').map(s => s.trim()).find(s => s.startsWith('script-src'));
if (!script) { console.error('csp-hash: the policy has no script-src'); process.exit(1); }
const now = script.split(/\s+/).filter(t => t.startsWith("'sha256-"));
const fresh = JSON.stringify([...now].sort()) === JSON.stringify([...hashes].sort());

if (process.argv.includes('--check')) {
  if (fresh) { console.log(`csp-hash: up to date (${hashes.length} inline script${hashes.length === 1 ? '' : 's'})`); process.exit(0); }
  console.error('csp-hash: the fingerprint is out of date. Run: node tools/csp-hash.mjs');
  process.exit(1);
}
if (fresh) { console.log('csp-hash: already up to date'); process.exit(0); }
const rest = script.split(/\s+/).filter(t => !t.startsWith("'sha256-"));
const newScript = [rest[0], ...hashes, ...rest.slice(1)].join(' ');
const newPolicy = policy.replace(script, newScript);
writeFileSync(file, html.replace(meta[0], meta[0].replace(policy, newPolicy)));
console.log(`csp-hash: fingerprint updated (${hashes.length} inline script${hashes.length === 1 ? '' : 's'})`);
