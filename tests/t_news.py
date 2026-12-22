"""What's new (index.html): the pop-up that shows once on Today after a release a person would notice, the What's new page (#news),
the Settings link, and the approved wording word for word. Runs with Firebase blocked, on the local cache, with the clock pinned.
Never touches the real database."""
import os, json, sys, datetime as dt
from playwright.sync_api import sync_playwright
from pwwait import wait_js
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name)
H={'a':{'id':'a','name':'Move','type':'yesno','days':[1]*7,'shared':True,'created':1,'createdDay':'2026-11-09'}}
OLD={'2026-12-01':{'a':1},'2026-12-10':{'a':1}}
def open_(b,log,when=(2026,12,16,17,15),w=390,scheme='light',flag=True,motion='no-preference',extra='',live=True):
    ctx=b.new_context(viewport={'width':w,'height':844},device_scale_factor=1,color_scheme=scheme,timezone_id='America/Los_Angeles',reduced_motion=motion,has_touch=True)
    page=ctx.new_page(); page.clock.install(time=dt.datetime(*when))
    page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    page.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3-claimed:Nina','1');localStorage.setItem('h3-hint-hold','1');"
      +("localStorage.setItem('h3-news-test','1');" if flag else '')+
      "if(!sessionStorage.getItem('seeded')){sessionStorage.setItem('seeded','1');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true,big3:{sun:'Libra',moon:'Pisces',rising:''}}));"
      "localStorage.setItem('h3c-habits-Nina',JSON.stringify(%s));localStorage.setItem('h3c-log-Nina',JSON.stringify(%s));%s}"%(json.dumps(H),json.dumps(log),extra))
    errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.deck'); page.clock.run_for(300)
    if live: page.evaluate("loaded=true;render()"); page.clock.run_for(200)   # Firebase is blocked here, so say the data has arrived
    return ctx,page,errs
with sync_playwright() as pw:
    b=pw.chromium.launch()
    # ---- someone who was already using the app sees it once ----
    ctx,page,errs=open_(b,OLD)
    wn=page.locator('.wn')
    ck('the pop-up opens on Today for someone with history',wn.count()==1 and page.locator('.chscrim').count()==1)
    ck('label, headline and Got it, word for word',wn.locator('.wnl').inner_text().strip().lower()=="what's new" and wn.locator('.wnh').all_inner_texts()==['Water you waiting for','We got you something shiny'] and wn.locator('.pill').inner_text().strip().lower()=='got it')
    rows=page.evaluate("[...document.querySelectorAll('.wn .wnr')].map(r=>[r.querySelector('b').textContent,r.querySelector('span').textContent])")
    ck('four items, newest release first, word for word from the copy library',rows==[['One tap pours','Number habits are one tap now. Each tap pours a little in. Oops, undo if your thumb slips.'],['Charms','Every habit has a chain now. Show up and it fills with stones. Miss a day and you keep them all.'],['The jewel box',"Every charm you've earned, laid out like a jeweler's tray. Tap one to see how you got it."],['Press and hold','Tap a card to check it off, hold it to open it. Same card, two moods.']])
    ck('each item has its stone',wn.locator('.wnr svg .chm.on').count()==4)
    ck('it is a dialog, focus moves into it, and it fits the screen',wn.get_attribute('role')=='dialog' and page.evaluate("document.activeElement.classList.contains('wn')") and page.evaluate("(()=>{const r=document.querySelector('.wn').getBoundingClientRect();return r.top>=0&&r.bottom<=844&&r.left>=0&&r.right<=390;})()"))
    ck('no sideways scroll',page.evaluate("document.documentElement.scrollWidth")<=390)
    ck('a redraw does not replay its entrance',page.evaluate("render();document.querySelector('.wn').classList.contains('in')") is False)
    src=open(APP,encoding='utf-8').read(); blk=src[src.index('const WHATS_NEW='):src.index('function newsSeen')]
    ck('no em dashes, "spell", "cast" or a lone "I" in the entries',chr(8212) not in blk and 'spell' not in blk.lower() and 'cast' not in blk.lower() and ' I ' not in blk)
    wn.locator('.pill').click(); page.clock.run_for(200)
    ck('Got it closes it and remembers on this phone',page.locator('.wn').count()==0 and json.loads(page.evaluate("localStorage.getItem('h3-news:Nina')"))==['2026-12-15-pour','2026-12-15-charms'])
    page.reload(); page.wait_for_selector('.deck'); page.clock.run_for(300)
    page.evaluate("loaded=true;render()"); page.clock.run_for(200)
    ck('it does not come back after a reload',page.locator('.wn').count()==0)
    # ---- the page and the Settings link ----
    page.evaluate("location.hash='#me/settings'"); page.wait_for_selector('a.mrow[href="#news"]')
    row=page.locator('a.mrow[href="#news"]'); ck("Settings has a What's new row, 44px or more",row.locator('.h2').inner_text()=="What's new" and page.evaluate("document.querySelector('a.mrow[href=\"#news\"]').getBoundingClientRect().height")>=44)
    row.click(); wait_js(page, "location.hash==='#news'&&!!document.querySelector('.wnpage')")
    ck("the What's new page: title, date, headlines and the four items",page.locator('.wnpage .h1').inner_text()=="What's new" and page.locator('.wnpage .wnd').first.inner_text().strip().lower()=='tue dec 15' and page.locator('.wnpage .wnh').all_inner_texts()==['Water you waiting for','We got you something shiny'] and page.locator('.wnpage .wnr').count()==4)
    ck('the page keeps the Me tab lit and goes back to Settings',page.locator('nav a.on').get_attribute('data-tab')=='me' and page.locator('.top a.link').first.get_attribute('href')=='#me/settings')
    ck('the page does not open the pop-up',page.locator('.wn').count()==0 and page.evaluate("document.documentElement.scrollWidth")<=390)
    ck('no page errors',not errs); ctx.close()
    # ---- who does not see it ----
    ctx,page,errs=open_(b,{},live=False)
    ck('before her data has arrived it waits: no pop-up and nothing marked seen (an empty cache is not a new person)',page.locator('.wn').count()==0 and page.evaluate("localStorage.getItem('h3-news:Nina')") is None)
    ctx.close()
    ctx,page,errs=open_(b,{'2026-12-16':{'a':1}})
    ck('someone with no history before the release is new: no pop-up, quietly marked seen',page.locator('.wn').count()==0 and json.loads(page.evaluate("localStorage.getItem('h3-news:Nina')||'[]'"))==['2026-12-15-pour','2026-12-15-charms'])
    ctx.close()
    ctx,page,errs=open_(b,OLD,when=(2026,12,14,17,15))
    ck('before the release day there is nothing to show',page.locator('.wn').count()==0 and page.evaluate("localStorage.getItem('h3-news:Nina')") is None)
    page.evaluate("location.hash='#news'"); page.wait_for_selector('.wnpage'); ck('and the page lists nothing yet',page.locator('.wnpage .wnh').count()==0)
    ctx.close()
    ctx,page,errs=open_(b,OLD,flag=False)
    ck('automated browsers do not get the pop-up unless a test asks for it',page.locator('.wn').count()==0 and page.evaluate("localStorage.getItem('h3-news:Nina')") is None)
    ctx.close()
    ctx,page,errs=open_(b,OLD,extra="localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:false}));")
    ck('never on top of setup',page.locator('.wn').count()==0) if page.locator('.deck').count() else ck('never on top of setup',True)
    ctx.close()
    # ---- several missed releases roll into one card ----
    ctx,page,errs=open_(b,OLD)
    page.evaluate("WHATS_NEW.unshift({id:'t-2',k:'2026-12-16',h:'Second thing',items:[{t:'No picture',s:'A line.'}]});ui.news=null;localStorage.removeItem('h3-news:Nina');render()")
    ck('two missed releases: one card, newest first, one Got it',page.evaluate("[...document.querySelectorAll('.wn .wnh')].map(e=>e.textContent).join('|')")=='Second thing|Water you waiting for|We got you something shiny' and page.locator('.wn .pill').count()==1 and page.locator('.wn .wnr').count()==5)
    ck('an item with no picture has no stone',page.evaluate("document.querySelector('.wn .wnr').querySelector('svg')===null"))
    page.keyboard.press('Escape'); page.clock.run_for(200)
    ck('Escape closes it and marks both seen',page.locator('.wn').count()==0 and sorted(json.loads(page.evaluate("localStorage.getItem('h3-news:Nina')")))==['2026-12-15-charms','2026-12-15-pour','t-2'])
    ctx.close()
    # ---- the daily Vibe lines (Dec 22, 2026): one approved line, no title or picture ----
    ctx,page,errs=open_(b,OLD,when=(2026,12,22,17,15),extra="localStorage.setItem('h3-news:Nina',JSON.stringify(['2026-12-15-pour','2026-12-15-charms']));")
    ck('daily lines: only this entry, word for word',page.locator('.wn .wnh').all_inner_texts()==['New day, new nonsense'] and page.locator('.wn .wnr').all_inner_texts()==["We stocked Vibe check with hundreds of new lines, and three more show up in every tab each day. You're welcome."])
    ck('an item with no title leaves no empty title',page.locator('.wn .wnr b').count()==0 and not errs)
    if os.environ.get('SHOTS'): page.screenshot(path=os.path.join(os.environ['SHOTS'],'news-vibes.png'))
    page.locator('.wn .pill').click(); page.clock.run_for(200)
    ck('daily lines: Got it remembers it',page.locator('.wn').count()==0 and '2026-12-22-vibes' in json.loads(page.evaluate("localStorage.getItem('h3-news:Nina')")))
    ctx.close()
    # ---- small phone, dark, Reduce Motion ----
    ctx,page,errs=open_(b,OLD,w=360,scheme='dark',motion='reduce')
    ck('360 dark: opens, fits, no sideways scroll, no errors',page.locator('.wn').count()==1 and page.evaluate("(()=>{const r=document.querySelector('.wn').getBoundingClientRect();return r.left>=0&&r.right<=360&&r.bottom<=844;})()") and page.evaluate("document.documentElement.scrollWidth")<=360 and not errs)
    ck('Reduce Motion: it does not animate',page.evaluate("getComputedStyle(document.querySelector('.wn')).animationName")=='none')
    ck('dark: the card is not the light paper colour',page.evaluate("getComputedStyle(document.querySelector('.wn')).backgroundColor")=='rgb(28, 25, 52)')
    ctx.close(); b.close()
print(f't_news.py: {checks} checks, {fails} failed')
sys.exit(1 if fails else 0)
