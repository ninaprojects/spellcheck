"""The brew is one question for everyone, in every time zone (Dec 24 2026, index.html). Some questions follow the Moon
phase, which used to be named from midnight on the phone's own clock, so New York got a different question on some days.
Clock pinned to Dec 24 2026, Firebase blocked."""
import datetime, os
from playwright.sync_api import sync_playwright
from brewseed import BREW_SEED
APP=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','index.html')
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
def questions(b,zone):
    ctx=b.new_context(timezone_id=zone); p=ctx.new_page()
    p.route('**/*',lambda q: q.abort() if q.request.url.startswith('http') else q.continue_())
    p.clock.install(time=datetime.datetime(2026,12,24,20,tzinfo=datetime.timezone.utc))
    p.add_init_script(BREW_SEED)
    p.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}))")
    p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_selector('nav')
    out=p.evaluate("(()=>{const o={};let k=SEASON_START;while(k<='2027-12-31'){o[k]=brewQ(k);k=addDays(k,1)}return o})()")
    ctx.close(); return out
with sync_playwright() as pw:
    b=pw.chromium.launch(); home=questions(b,'America/Los_Angeles')
    ck('there are questions to compare',sum(1 for q in home.values() if q)>50)
    for zone in ('America/New_York','America/Chicago','Pacific/Honolulu','UTC','Asia/Tokyo'):
        there=questions(b,zone)
        ck(f'{zone} gets the Pacific question every day',there==home,[k for k in home if there.get(k)!=home[k]])
    b.close()
print(f't_brewzone.py: {checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
