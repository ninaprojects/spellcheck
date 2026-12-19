"""Twins tag (Dec 18 2026, index.html): when two or more people share a vibe, the "twins" tag above the shared pill
sits fully below the sticky page header on the Coven page, in light and dark, with 4 people and with the swipe row
of a bigger group. Before the fix the header covered its top half in light mode. Clock pinned, no network."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
def ms(d,h,m): return int(datetime.datetime(2026,12,d,h,m).timestamp()*1000)
def vib(i,t,at): return {'l':[dict(id=i,t=t,c='cozy',n=at,at=at)]}
def init(shared):
    s="localStorage.setItem('h3-whoami','Nina');if(!localStorage.getItem('seeded')){localStorage.setItem('seeded','1');"
    for p in ['Nina','Kellye','Lauren','Carolina']: s+=f"localStorage.setItem('h3c-prof-{p}','{{\"setup\":true}}');"
    for p,i,t in [('Nina','n1','marinating on the couch'),('Carolina','c1','marinating on the couch' if shared else 'horizontal'),('Kellye','k1','one iced coffee from greatness')]:
        s+=f"localStorage.setItem('h3c-vibe-{p}',JSON.stringify({json.dumps(vib(i,t,ms(12,9,0)))}));"
    return s+"}"
CLEAR="""(()=>{const t=document.querySelector('.vtwin .vtag').getBoundingClientRect(),h=document.querySelector('.pghd').getBoundingClientRect();
  const hit=document.elementFromPoint(t.left+t.width/2,t.top+1);return {gap:Math.round(t.top-h.bottom),hit:hit&&hit.className}})()"""
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for scheme in ('light','dark'):
        for w in (360,390,430):
            for shared in (True,False):
                tag=f'{scheme} {w} {"twins" if shared else "no twins"}:'
                ctx=b.new_context(viewport={'width':w,'height':800},color_scheme=scheme); p=ctx.new_page()
                p.clock.install(time=datetime.datetime(2026,12,12,9,30))
                p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
                p.add_init_script(init(shared)); errs=[]; p.on('pageerror',lambda e: errs.append(str(e)))
                p.goto('file://'+os.path.abspath(APP)+'#coven'); p.wait_for_selector('.viberow'); p.wait_for_timeout(400)
                if shared:
                    ck(f'{tag} the row is marked as having twins',p.locator('.viberow.hastwin').count()==1)
                    r=p.evaluate(CLEAR)
                    ck(f'{tag} the twins tag sits below the header, not under it',r['gap']>=2 and r['hit']=='vtag',r)
                    p.evaluate("setPeople(['Nina','Kellye','Lauren','Carolina','Ana','Bea']);render()"); p.wait_for_timeout(300)
                    if p.locator('.viberow.many .vtwin .vtag').count():
                        r=p.evaluate(CLEAR)
                        ck(f'{tag} 6 people: the twins tag clears the header on the swipe row',r['gap']>=2 and r['hit']=='vtag',r)
                    else: ck(f'{tag} 6 people: swipe row still shows the twins pill',False)
                else:
                    ck(f'{tag} without twins the row keeps its usual spacing',p.locator('.viberow.hastwin').count()==0 and p.evaluate("getComputedStyle(document.querySelector('.viberow')).marginTop")=='-8px',
                       p.evaluate("getComputedStyle(document.querySelector('.viberow')).marginTop"))
                ck(f'{tag} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
                ck(f'{tag} no errors',not errs,errs); ctx.close()
    b.close()
print(f'{checks-fails}/{checks} passed')
raise SystemExit(1 if fails else 0)
