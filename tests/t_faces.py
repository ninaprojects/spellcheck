"""Faces (Dec 15, 2026, index.html, decided by Nina): photo first, else her initial as an italic serif monogram on cream.
No person colours, so a face looks the same on every phone and in every group. Gold ring = showed up today. Her Sun sign
as a small line glyph only on big faces (the Coven vibe row and profile pages), never on the small rows.
Clock pinned, Firebase blocked. Never touches the real database."""
import os, datetime, json
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE, '..', 'index.html'))
fails = 0; checks = 0
def ck(name, ok, detail=None):
    global fails, checks
    checks += 1
    if not ok: fails += 1; print('FAIL', name, '' if detail is None else str(detail)[:300])
PHOTO = 'data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q=='
H = {'h1': {'id': 'h1', 'name': 'Move', 'type': 'yesno', 'days': [1]*7, 'shared': True, 'created': 1, 'createdDay': '2026-11-05', 'preset': 'move'}}
SEED = "localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3-claimed:Nina','1');"
for p, sun in [('Nina', 'Aries'), ('Kellye', 'Pisces'), ('Lauren', 'Virgo'), ('Carolina', '')]:
    SEED += f"localStorage.setItem('h3c-prof-{p}',{json.dumps(json.dumps({'setup': True, 'big3': {'sun': sun, 'moon': '', 'rising': ''}}))});"
    SEED += f"localStorage.setItem('h3c-habits-{p}',{json.dumps(json.dumps(H))});"
SEED += f"localStorage.setItem('h3c-photo-Lauren',{json.dumps(json.dumps({'d': PHOTO}))});"
SEED += "localStorage.setItem('h3c-log-Nina',JSON.stringify({'2026-12-15':{h1:1}}));localStorage.setItem('h3c-log-Kellye',JSON.stringify({'2026-12-15':{h1:1}}));"

src = open(APP).read()
ck('no person colours left in the code', 'PCOL' not in src and 'pcol(' not in src)

with sync_playwright() as pw:
    b = pw.chromium.launch()
    for scheme in ('light', 'dark'):
        for w in (360, 390, 430):
            ctx = b.new_context(viewport={'width': w, 'height': 800}, color_scheme=scheme); p = ctx.new_page(); errs = []
            p.on('pageerror', lambda e: errs.append(str(e)))
            p.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            p.clock.install(time=datetime.datetime(2026, 12, 15, 10, 0, 0)); p.add_init_script(SEED)
            tag = f'{scheme} {w}:'
            p.goto('file://' + os.path.abspath(APP) + '#today'); p.wait_for_selector('.top .strip'); p.wait_for_timeout(400)
            st = p.evaluate("""()=>{const y=getComputedStyle(document.documentElement).getPropertyValue('--yellow').trim();
              const fs=[...document.querySelectorAll('.top .strip .avs a.av:not(.more)')];
              const probe=document.createElement('i');probe.style.color=y;document.body.appendChild(probe);const yc=getComputedStyle(probe).color;probe.remove();
              return fs.map(a=>({lab:a.getAttribute('aria-label')||'',bg:getComputedStyle(a).backgroundColor,fst:getComputedStyle(a).fontStyle,on:a.classList.contains('on'),sh:getComputedStyle(a).boxShadow,img:!!a.querySelector('img'),badge:!!a.querySelector('.fbadge'),inline:a.getAttribute('style')||'',yc}));}""")
            ck(f'{tag} the top row shows everyone', len(st) == 4, st)
            mono = [x for x in st if not x['img']]
            ck(f'{tag} every monogram face has the same cream fill', len({x['bg'] for x in mono}) == 1, [x['bg'] for x in mono])
            ck(f'{tag} monograms are italic serif', all(x['fst'] == 'italic' for x in mono), mono)
            ck(f'{tag} no face carries its own colour', all('--pc' not in x['inline'] for x in st))
            ck(f'{tag} a photo shows as the face', any(x['img'] and 'Lauren' in x['lab'] for x in st), st)
            ck(f'{tag} showed up = gold ring', all((x['yc'] in x['sh']) == x['on'] for x in st), [(x['lab'], x['on'], x['sh']) for x in st])
            ck(f'{tag} no Sun sign on the small top row', not any(x['badge'] for x in st))
            p.goto('file://' + os.path.abspath(APP) + '#coven'); p.wait_for_selector('.viberow'); p.wait_for_timeout(400)
            vr = p.evaluate("""()=>[...document.querySelectorAll('.viberow .vface')].map(f=>({t:(f.parentElement.querySelector('.vnm')||{}).textContent||'',badge:!!f.querySelector('.fbadge svg'),fst:getComputedStyle(f).fontStyle}))""")
            ck(f'{tag} the vibe row shows the Sun sign on big faces', sum(1 for x in vr if x['badge']) == 3, vr)
            ck(f'{tag} no Sun sign without a Sun sign', not any(x['badge'] for x in vr if 'Carolina' in x['t']), vr)
            ck(f'{tag} vibe row monograms are italic', all(x['fst'] == 'italic' for x in vr), vr)
            ck(f'{tag} no sideways scroll on Coven', p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            p.goto('file://' + os.path.abspath(APP) + '#me'); p.wait_for_selector('.mehead'); p.wait_for_timeout(300)
            ck(f'{tag} your profile shows your Sun sign', p.evaluate("!!document.querySelector('.mehead .phwrap .fbadge svg')"))
            ck(f'{tag} your profile monogram is italic serif', p.evaluate("getComputedStyle(document.querySelector('.mehead .phbig')).fontStyle")=='italic')
            ck(f'{tag} your photo picker still works from the face', p.evaluate("!!document.querySelector('.mehead .phwrap label.phbig[for=pf]')"))
            p.goto('file://' + os.path.abspath(APP) + '#person/Kellye'); p.wait_for_selector('.mehead'); p.wait_for_timeout(300)
            pk = p.evaluate("()=>{const f=document.querySelector('.mehead .phbig');return {notme:f.classList.contains('notme'),bg:getComputedStyle(f).backgroundColor,badge:!!document.querySelector('.mehead .fbadge svg'),sf:getComputedStyle(document.body).getPropertyValue('--surface')}}")
            ck(f"{tag} a friend's profile is a cream monogram with her Sun sign", pk['notme'] and pk['badge'], pk)
            ck(f'{tag} no sideways scroll on a profile', p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
            ck(f'{tag} no page errors', not errs, errs); ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed'); raise SystemExit(1 if fails else 0)
