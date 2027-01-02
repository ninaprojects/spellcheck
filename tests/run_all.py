"""Run every Spell Check test and the syntax check. From the repo root:  python3 tests/run_all.py
Exit code 0 means everything passed."""
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.environ.get('SPELLCHECK_APP', os.path.join(HERE, '..', 'index.html'))
ok = True
# Every test runs on Pacific time, whatever the machine's own clock says (a cloud workspace is on UTC). The Moon turns on a
# different date in other time zones, so a few checks would fail there with nothing wrong in the app.
os.environ['TZ'] = 'America/Los_Angeles'

# 1. Syntax check on every inline script in index.html (this file has broken from small edits before)
html = open(APP, encoding='utf-8').read()
scripts = re.findall(r'<script(?![^>]*src)[^>]*>(.*?)</script>', html, re.S)
for i, js in enumerate(scripts):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f:
        f.write(js)
    r = subprocess.run(['node', '--check', f.name], capture_output=True, text=True)
    print(('PASS' if r.returncode == 0 else 'FAIL') + f' syntax check, script {i}')
    if r.returncode != 0:
        print(r.stderr[:400]); ok = False

# 2. Browser tests against mocked Firebase, location lookups, and photo files
for name in ['t_habits.py', 't_show.py', 't_habits_tab.py', 't_person.py', 't_currently.py', 't_profilephoto.py', 't_photos.py', 't_photoloc.py', 't_privphotos.py', 't_onephoto.py', 't_comments.py', 't_sky.py', 't_moon.py', 't_skyrows.py', 't_birthplace.py', 't_birthauto.py', 't_fullchart.py', 't_chart.py', 't_brew.py', 't_pushsched.py', 't_big3card.py', 't_tokenrefresh.py', 't_teatime.py', 't_feedorder.py', 't_feedname.py', 't_feedcover.py', 't_brewmini.py', 't_tags.py', 't_vote.py', 't_header.py', 't_habicons.py', 't_mergecard.py', 't_grouptoday.py', 't_dark.py', 't_brewgap.py', 't_brewzone.py', 't_brewfile.py', 't_csp.py', 't_spellweek.py', 't_weeklyspell.py', 't_headings.py', 't_fonts.py', 't_signin.py', 't_birtheasy.py', 't_archive.py', 't_polish.py', 't_pagehead.py', 't_datapaths.py', 't_covenshare.py', 't_onetick.py', 't_onepost.py', 't_groups.py', 't_names.py', 't_invites.py', 't_dataswitch.py', 't_claimcard.py', 't_faces.py', 't_vibe.py', 't_twintag.py', 't_spacing.py', 't_redesign.py', 't_livesky.py', 't_charms.py', 't_looseends.py', 't_news.py', 't_pour.py', 't_cardsize.py', 't_usage.py', 't_solstice.py', 't_standings.py', 't_keptweeks.py', 't_groupvote.py']:
    r = subprocess.run([sys.executable, '-B', os.path.join(HERE, name)], capture_output=True, text=True)
    out = r.stdout.strip().splitlines()
    fails = [l for l in out if l.startswith('FAIL')]
    summary = out[-1] if out else r.stderr[-300:]
    print(f'{name}: {summary}')
    for l in fails: print('   ' + l)
    if r.returncode != 0 or fails or (name == 'errs.py' and 'unexpected errors: []' not in r.stdout):
        ok = False
        if r.returncode != 0: print(r.stderr[-600:])
# 3. The push Worker, end to end with a fake Firebase and a fake push service
r = subprocess.run(['node', os.path.join(HERE, 'backup_test.mjs')], capture_output=True, text=True)
bo = r.stdout.strip().splitlines()
print('backup_test.mjs: ' + (bo[-1] if bo else r.stderr[-300:]))
if r.returncode != 0:
    ok = False
    print('\n'.join(l for l in bo if l.startswith('FAIL')))
r = subprocess.run(['node', os.path.join(HERE, 'worker_test.mjs')], capture_output=True, text=True)
out = [l for l in r.stdout.splitlines() if l.startswith('PASS') or l.startswith('FAIL') or 'checks,' in l]
print('worker_test.mjs: ' + (out[-1] if out else r.stderr[-300:]))
for l in out:
    if l.startswith('FAIL'): print('   ' + l)
if r.returncode != 0:
    ok = False

# 3. The media search Worker, against fake Spotify, TMDb and Google Books services
r = subprocess.run(['node', os.path.join(HERE, 'media_worker_test.mjs')], capture_output=True, text=True)
mo = r.stdout.strip().splitlines()
print('media_worker_test.mjs: ' + (mo[-1] if mo else r.stderr[-300:]))
for line in mo:
    if line.startswith('FAIL'): print('   ' + line)
if r.returncode != 0:
    ok = False

# 3a. Database rules (two groups, step 3): firebase-rules.json checked locally with targaryen
RD = os.path.join(HERE, 'rules')
if not os.path.isdir(os.path.join(RD, 'node_modules', 'targaryen')):
    subprocess.run(['npm', 'install', '--silent', '--prefix', RD], capture_output=True, text=True)
r = subprocess.run(['node', os.path.join(RD, 'rules_test.js')], capture_output=True, text=True)
ro = r.stdout.strip().splitlines()
print('rules_test.js: ' + (ro[-1] if ro else r.stderr[-300:]))
for line in ro:
    if line.startswith('FAIL'): print('   ' + line)
if r.returncode != 0:
    ok = False
# 3a2. The coven's one-time move, plan only (tools/move-plan.mjs)
r = subprocess.run(['node', os.path.join(RD, 'move_plan_test.js')], capture_output=True, text=True)
ro = r.stdout.strip().splitlines()
print('move_plan_test.js: ' + (ro[-1] if ro else r.stderr[-300:]))
for line in ro:
    if line.startswith('FAIL'): print('   ' + line)
if r.returncode != 0:
    ok = False

# 3b. The birth chart calculation against Swiss Ephemeris answers
r = subprocess.run(['node', os.path.join(HERE, 'birthcalc_test.mjs')], capture_output=True, text=True)
print('birthcalc_test.mjs: ' + (r.stdout.strip().splitlines() or [r.stderr[-300:]])[-1])
if r.returncode != 0:
    ok = False
    print(r.stdout[-600:])

# 4. The service worker: what a tap on a notification does
r = subprocess.run(['node', os.path.join(HERE, 'sw_test.mjs')], capture_output=True, text=True)
out = [l for l in r.stdout.splitlines() if l.startswith('PASS') or l.startswith('FAIL') or 'checks,' in l]
print('sw_test.mjs: ' + (out[-1] if out else r.stderr[-300:]))
for l in out:
    if l.startswith('FAIL'): print('   ' + l)
if r.returncode != 0:
    ok = False

# 5. Stored script injection: hostile names, habit fields and links are drawn as text on every screen
r = subprocess.run(['node', os.path.join(HERE, 'escape_test.mjs')], capture_output=True, text=True)
out = [l for l in r.stdout.splitlines() if l.startswith('PASS') or l.startswith('FAIL') or 'checks,' in l]
print('escape_test.mjs: ' + (out[-1] if out else r.stderr[-300:]))
for l in out:
    if l.startswith('FAIL'): print('   ' + l)
if r.returncode != 0:
    ok = False

print('\nALL PASSED' if ok else '\nSOMETHING FAILED')
sys.exit(0 if ok else 1)
