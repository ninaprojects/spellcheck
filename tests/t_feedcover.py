"""Currently posts in The Tea (Dec 2026, index.html): a post carries the cover, and a small "by <artist or author>" line above the time.
Shows and movies get a cover but no "by" line. Older posts reuse the cover and name from the current value when the title matches.
Clock pinned Nov 10 2026, no network."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=''):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,str(detail)[:300])
hist=[
 {'f':'reading','t':'Come and Get It','s':'Kiley Reid','i':'https://example.com/book.jpg','at':'2026-11-10T19:44:00.000Z'},
 {'f':'listening','t':'Champagne','s':'Example Artist','i':'https://example.com/song.jpg','at':'2026-11-10T19:45:00.000Z'},
 {'f':'watching','t':'The Morning Show','s':'TV Show','i':'https://example.com/show.jpg','at':'2026-11-10T19:46:00.000Z'},
 {'f':'reading','t':'Older Book','s':'Book','i':'','at':'2026-11-10T19:30:00.000Z'},
 {'f':'listening','t':'Old Song','at':'2026-11-10T19:20:00.000Z'},
]
cur={'hist':hist,'listening':{'t':'Old Song','s':'Legacy Artist','i':'https://example.com/old.jpg'}}
SEED="localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));localStorage.setItem('h3c-cur-Nina',%s);"%json.dumps(json.dumps(cur))
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        page=b.new_context(viewport={'width':w,'height':800}).new_page()
        errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.clock.install(time=datetime.datetime(2026,11,10,13,0,0)); page.add_init_script(SEED)
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(400)
        info=page.evaluate("""[...document.querySelectorAll('.feed')].map(e=>({t:e.innerText,img:(e.querySelector('.fimg')||{}).src||'',sub:(e.querySelector('.fsub')||{}).textContent||'',
          order:(()=>{const s=e.querySelector('.fsub'),f=e.querySelector('.fts');return s&&f?!!(s.compareDocumentPosition(f)&4):null})(),
          h:(()=>{const i=e.querySelector('.fimg'),d=i&&i.parentElement.lastElementChild;return i?[Math.round(i.getBoundingClientRect().height),Math.round(d.getBoundingClientRect().height)]:null})()}))""")
        by=lambda k:next((x for x in info if k in x['t']),None)
        bk,so,sh,ob,os_=by('Come and Get It'),by('Champagne'),by('Morning Show'),by('Older Book'),by('Old Song')
        ck(f'{w} book has cover and author line above the time',bk and bk['img'].endswith('book.jpg') and bk['sub']=='by Kiley Reid' and bk['order'] is True,bk)
        ck(f'{w} song has cover and artist line above the time',so and so['img'].endswith('song.jpg') and so['sub']=='by Example Artist' and so['order'] is True,so)
        ck(f'{w} show has a cover and no by line',sh and sh['img'].endswith('show.jpg') and sh['sub']=='',sh)
        ck(f'{w} book with no author shows no by line',ob and ob['sub']=='' and not ob['img'],ob)
        ck(f'{w} older post reuses the current cover and name',os_ and os_['img'].endswith('old.jpg') and os_['sub']=='by Legacy Artist',os_)
        sz=page.evaluate("[...document.querySelectorAll('.fimg')].map(i=>{const r=i.getBoundingClientRect();return [i.closest('.feed').innerText.slice(0,40),Math.round(r.width),Math.round(r.height)]})")
        sq=[x for x in sz if 'Champagne' in x[0]]; pt=[x for x in sz if 'Come and Get It' in x[0] or 'Morning Show' in x[0]]
        ck(f'{w} song cover is square',sq and all(x[1]==x[2] for x in sq),sz)
        ck(f'{w} book and show covers are portrait',pt and all(x[2]>x[1] for x in pt),sz)
        ck(f'{w} no sideways scroll',page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} no page errors',not errs,errs)
print(f'{checks} checks, {fails} failed')
