"""New and Full Moons fall on their true day, in their true sign, everywhere the app shows or sends them (Dec 28 2026,
index.html): the sky card's tag, Coming up, and the schedule the push Worker reads. Until then Coming up and the pushes
used the mean Moon, which can be a day off, and the sign was read at noon, before the Moon had changed sign.
The dates and signs below are Pacific, from the astronomy library ephem. Clock pinned, Firebase blocked."""
import datetime, os, time
os.environ['TZ']='America/Los_Angeles'; time.tzset()
from playwright.sync_api import sync_playwright
APP=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','index.html')
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
TRUE='''2026-11-08 New Scorpio|2026-11-24 Full Gemini|2026-12-08 New Sagittarius|2026-12-23 Full Cancer|2027-01-07 New Capricorn
2027-01-22 Full Leo|2027-02-06 New Aquarius|2027-02-20 Full Virgo|2027-03-08 New Pisces|2027-03-22 Full Libra|2027-04-06 New Aries
2027-04-20 Full Scorpio|2027-05-06 New Taurus|2027-05-20 Full Scorpio|2027-06-04 New Gemini|2027-06-18 Full Sagittarius
2027-07-03 New Cancer|2027-07-18 Full Capricorn|2027-08-02 New Leo|2027-08-17 Full Aquarius|2027-08-31 New Virgo
2027-09-15 Full Pisces|2027-09-29 New Libra|2027-10-15 Full Aries|2027-10-29 New Scorpio|2027-11-13 Full Taurus
2027-11-27 New Sagittarius|2027-12-13 Full Gemini|2027-12-27 New Capricorn'''.replace('\n','|').split('|')
TRUE=[(x.split()[0],f'{x.split()[1]} Moon in {x.split()[2]}') for x in TRUE]
def page(b,when,zone='America/Los_Angeles'):
    ctx=b.new_context(viewport={'width':390,'height':800},timezone_id=zone); p=ctx.new_page()
    p.route('**/*',lambda q: q.abort() if q.request.url.startswith('http') else q.continue_())
    p.clock.install(time=when)
    p.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Aquarius',moon:'Aquarius',rising:'Sagittarius'}}))")
    p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_selector('.skylab')
    return ctx,p
with sync_playwright() as pw:
    b=pw.chromium.launch()
    ctx,p=page(b,datetime.datetime(2027,3,7,12))
    tags=p.evaluate("(()=>{const o=[];let k='2026-11-05';while(k<='2027-12-31'){const t=skyTagToday(k);if(/New Moon|Full Moon/.test(t))o.push([k,t]);k=addDays(k,1)}return o})()")
    ck('the sky card names every New and Full Moon on its day, in its sign',[tuple(x) for x in tags]==TRUE,[x for x in tags if tuple(x) not in TRUE])
    ev=p.evaluate("(()=>{const o=[];let k='2026-11-05';while(k<='2027-12-31'){const e=moonEvents(k,k)[0];if(e)o.push([k,e.name]);k=addDays(k,1)}return o})()")
    ck('the push schedule picks the same days',[tuple(x) for x in ev]==[(k,n.split(' in ')[0]) for k,n in TRUE],ev)
    ck('one long range gives the same days as one day at a time',p.evaluate("moonEvents('2026-11-05','2027-12-31').map(e=>[e.k,e.name])")==ev)
    up=p.evaluate("skyUpcoming('2027-03-07').map(e=>[e.k,e.name])")
    ck('Coming up on Mar 7 2027 starts with the Mar 8 New Moon',up==[['2027-03-08','New Moon in Pisces'],['2027-03-22','Full Moon in Libra'],['2027-04-06','New Moon in Aries']],up)
    ck('the drawn Moon is the true one',p.evaluate("(()=>{let k='2026-11-05',w=0;while(k<='2027-12-31'){const e=((moonLon(k)-skyLon('Sun',skyNoonJd(k)))%360+360)%360/360;w=Math.max(w,Math.abs(e-moonFrac(k)));k=addDays(k,1)}return w})()")<1e-9)
    ck('it is full on a Full Moon and dark on a New Moon',p.evaluate("moonSvg('2027-04-20').ill>.99&&moonSvg('2027-03-08').ill<.01"))
    ctx.close()
    # the day the Moon changes sign: the house on Read your sky follows the sign on the tag
    ctx,p=page(b,datetime.datetime(2027,4,20,12)); p.goto('file://'+os.path.abspath(APP)+'#sky'); p.wait_for_selector('.sbh,.tctab',state='attached')
    txt=p.evaluate("skyPop()")
    ck('Apr 20 2027 reads Full Moon in Scorpio, in the 12th house for Sagittarius rising','Full Moon in Scorpio' in txt and '12th house' in txt,txt[:400])
    ctx.close()
    # another time zone gets its own date
    ctx,p=page(b,datetime.datetime(2027,3,7,20,tzinfo=datetime.timezone.utc),'America/New_York')
    ck('New York: the Nov 8 2026 11:02pm Pacific New Moon is Nov 9',p.evaluate("moonEvents('2026-11-01','2026-11-15').map(e=>e.k)")==['2026-11-09'])
    ctx.close(); b.close()
print(f't_moon.py: {checks} checks, {fails} failed'); raise SystemExit(1 if fails else 0)
