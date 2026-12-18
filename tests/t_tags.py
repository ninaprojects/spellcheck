"""Tags (Dec 9 2026, index.html): tag a friend in a photo, comment, brew answer or shared read, by tapping her name or typing @.
Saved as tg:[names] on the item, shown as underlined names, and tagged photos show on her profile under Tagged in.
Clock pinned to Wed Dec 9 2026 4:10pm, no network, never touches the real database."""
import os, json, datetime, tempfile
from playwright.sync_api import sync_playwright
from PIL import Image
from brewseed import BREW_SEED
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0; checks=0
def ck(name,ok,detail=None):
    global fails,checks
    checks+=1
    if not ok: fails+=1; print('FAIL',name,'' if detail is None else str(detail)[:300])
tmp=tempfile.mkdtemp(); img=os.path.join(tmp,'a.jpg'); Image.new('RGB',(1200,900),(200,80,120)).save(img)
H={'o':{'id':'o','name':'OOTD','type':'yesno','days':[1]*7,'shared':True,'created':1,'createdDay':'2026-12-01','preset':'ootd'},
   'p':{'id':'p','name':'Private','type':'yesno','days':[1]*7,'shared':False,'created':2,'createdDay':'2026-12-01'}}
INIT=f"""
localStorage.setItem('h3-whoami','Nina');
localStorage.setItem('h3c-prof-Nina',JSON.stringify({{setup:true}}));
localStorage.setItem('h3c-habits-Nina',JSON.stringify({json.dumps(H)}));
"""
def get(page,k): return json.loads(page.evaluate(f"localStorage.getItem('{k}')") or 'null')
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        ctx=b.new_context(viewport={'width':w,'height':850}); page=ctx.new_page()
        page.clock.install(time=datetime.datetime(2026,12,9,16,10,0))
        page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        page.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
        page.add_init_script(INIT)
        errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
        page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.habit')
        # --- photo: tap a name, type @ in the caption, save
        page.evaluate("PicSheet.open({hid:'o',day:todayK()})"); page.wait_for_selector('#picsheet .two')
        page.set_input_files('#ps-lib',img); page.wait_for_selector('#picsheet .prev')
        ck(f'{w} photo sheet has the Who is in it row with the other three',page.locator('#picsheet [data-tagctx=ps] .tg').count()==3 and 'Who is in it?' in page.locator('#picsheet .tagrow').text_content())
        ck(f'{w} you are not in your own tag row',page.locator('#picsheet .tg[data-p=Nina]').count()==0)
        page.click('#picsheet .tg[data-p=Kellye]')
        ck(f'{w} tapping a name marks it',page.locator('#picsheet .tg[data-p=Kellye]').get_attribute('aria-pressed')=='true')
        page.click('#ps-cap'); page.keyboard.type('cozy szn @La')
        ck(f'{w} typing @ shows matching names',page.locator('#at-ps:not([hidden]) button').count()==1 and 'Lauren' in page.locator('#at-ps').text_content())
        page.click('#at-ps button[data-p=Lauren]')
        ck(f'{w} picking a suggestion fills the name',page.input_value('#ps-cap')=='cozy szn @Lauren ' and page.locator('#at-ps').is_hidden())
        ck(f'{w} typed name lights its chip too',page.locator('#picsheet .tg[data-p=Lauren]').get_attribute('aria-pressed')=='true')
        ck(f'{w} caption box keeps focus after picking',page.evaluate("document.activeElement&&document.activeElement.id")=='ps-cap')
        page.click('#picsheet .tg[data-p=Lauren]')
        ck(f'{w} untapping a typed name takes it out of the caption',page.input_value('#ps-cap').strip()=='cozy szn' and page.locator('#picsheet .tg[data-p=Lauren]').get_attribute('aria-pressed')=='false')
        page.click('#ps-cap'); page.keyboard.type(' @carolina')
        page.click('[data-act=pssave]'); page.wait_for_selector('#picsheet[hidden]',state='attached')
        ix=get(page,'h3c-pic-Nina'); pid=list(ix.keys())[0]; e=ix[pid]
        ck(f'{w} photo saves tapped and typed names, in order',e.get('tg')==['Kellye','Carolina'],e)
        ck(f'{w} photo still saves time and sharing',e['sh'] is True and abs(e['at']-int(datetime.datetime(2026,12,9,16,10).timestamp()*1000))<120000,e)
        # private habit: no tag row
        page.evaluate("PicSheet.open({hid:'p',day:todayK()})"); page.wait_for_selector('#picsheet .two')
        page.set_input_files('#ps-lib',img); page.wait_for_selector('#picsheet .prev')
        ck(f'{w} a private photo has no tag row',page.locator('#picsheet .tagrow').count()==0)
        page.evaluate("PicSheet.close()")
        # --- feed line and viewer
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(300)
        f=page.locator('.feed',has_text='added a photo').first
        ck(f'{w} feed says added a photo with both names',f.locator('a.mention').count()>=2 and 'added a photo with Kellye and Carolina.' in f.inner_text(),f.inner_text())
        ck(f'{w} a name in the caption is a link',f.locator('a.mention',has_text='@Carolina').get_attribute('href')=='#person/Carolina')
        # --- comment with a tap and @
        f.locator('[data-act=cmtopen]').click(); page.wait_for_selector('#cmt-in')
        ck(f'{w} comment box has the tag row',page.locator('[data-tagctx=cmt] .tg').count()==3)
        page.click('[data-tagctx=cmt] .tg[data-p=Lauren]')
        ck(f'{w} tapping a name in a comment adds @Name',page.input_value('#cmt-in')=='@Lauren ')
        page.keyboard.type('the socks')
        page.click('[data-act=cmtpost]'); page.wait_for_timeout(200)
        cm=get(page,'h3c-cmt-Nina') or {}
        c=[x for l in cm.values() for x in l][0]
        ck(f'{w} comment saves its tag',c.get('tg')==['Lauren'] and c['t']=='@Lauren the socks',c)
        ck(f'{w} the comment shows the name as a link',page.locator('.cmt a.mention',has_text='@Lauren').count()==1)
        # --- shared read
        page.goto('file://'+os.path.abspath(APP)+'#me'); page.wait_for_selector('#shr-url')
        ck(f'{w} share form has Who is it for',page.locator('[data-tagctx=shr] .tg').count()==3)
        page.fill('#shr-url','https://example.com/past-lives'); page.fill('#shr-label','Past lives book')
        page.click('[data-tagctx=shr] .tg[data-p=Carolina]')
        page.click('[data-act=shradd]'); page.wait_for_timeout(200)
        sr=get(page,'h3c-shr-Nina')
        ck(f'{w} shared read saves its tag',sr and sr[0].get('tg')==['Carolina'],sr)
        page.goto('file://'+os.path.abspath(APP)+'#coven'); page.wait_for_selector('.feed'); page.wait_for_timeout(300)
        ck(f'{w} feed says shared a read with Carolina','shared a read with Carolina.' in page.locator('.feed',has_text='shared a read').first.inner_text())
        # --- brew
        page.goto('file://'+os.path.abspath(APP)+'#today'); page.wait_for_selector('.habit')
        if page.locator('[data-act=brewopen]').count():
            page.click('[data-act=brewopen]'); page.wait_for_selector('#bi')
            ck(f'{w} brew has the tag row',page.locator('[data-tagctx=brew] .tg').count()==3)
            page.click('#bi'); page.keyboard.type('@Ke')
            page.click('#at-brew button[data-p=Kellye]'); page.keyboard.type('told me not to')
            page.evaluate("render()")
            ck(f'{w} brew text survives a redraw',page.input_value('#bi')=='@Kellye told me not to')
            page.click('[data-act=brewsave]'); page.wait_for_timeout(200)
            qa=get(page,'h3c-qa-Nina') or {}
            ck(f'{w} brew answer saves its tag',qa.get('2026-12-09',{}).get('tg')==['Kellye'],qa)
        else:
            ck(f'{w} brew card present',False)
        # --- profiles
        page.goto('file://'+os.path.abspath(APP)+'#person/Kellye'); page.wait_for_timeout(400)
        ck(f'{w} Kellye profile shows Tagged in with the photo',page.locator('.tagsec .pcell').count()==1 and 'from Nina' in page.locator('.tagsec').inner_text())
        page.goto('file://'+os.path.abspath(APP)+'#person/Lauren'); page.wait_for_timeout(400)
        ck(f'{w} no Tagged in when nobody tagged her',page.locator('.tagsec').count()==0)
        sw=page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        ck(f'{w} nothing scrolls sideways',sw)
        ck(f'{w} no page errors',not errs,errs)
        ctx.close()
    # another person tags Nina: it shows on her own Me profile
    ctx=b.new_context(viewport={'width':390,'height':850}); page=ctx.new_page()
    page.clock.install(time=datetime.datetime(2026,12,9,16,10,0))
    page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    page.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    page.add_init_script(INIT+"""localStorage.setItem('h3c-pic-Kellye',JSON.stringify({k1:{day:'2026-12-09',hid:'',cap:'twins',at:1,sh:true,tg:['Nina']},k2:{day:'2026-12-09',hid:'',cap:'@Nina private',at:2,sh:false}}));""")
    page.goto('file://'+os.path.abspath(APP)+'#me'); page.wait_for_timeout(500)
    ck('her own Me profile shows photos she is tagged in, never private ones',page.locator('.tagsec .pcell').count()==1)
    # edit tags on your own photo after saving
    ctx=b.new_context(viewport={'width':390,'height':850}); page=ctx.new_page()
    page.clock.install(time=datetime.datetime(2026,12,9,16,10,0))
    page.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    page.add_init_script(BREW_SEED) # the brew questions, from brew.json (file:// pages cannot fetch it)
    page.add_init_script(INIT+"""localStorage.setItem('h3c-pic-Nina',JSON.stringify({n1:{day:'2026-12-08',hid:'o',cap:'hi',at:1,sh:true,tg:['Kellye']},n2:{day:'2026-12-08',hid:'p',cap:'',at:2,sh:false}}));""")
    errs=[]; page.on('pageerror',lambda e: errs.append(str(e)))
    page.goto('file://'+os.path.abspath(APP)+'#photo/Nina.n1'); page.wait_for_timeout(500)
    ck('own photo shows With Kellye and Edit tags','With Kellye' in page.locator('#app').inner_text() and page.locator('[data-act=pvtag]').count()==1)
    page.click('[data-act=pvtag]'); page.wait_for_selector('[data-tagctx=pv]')
    ck('Edit tags opens the row with Kellye on',page.locator('[data-tagctx=pv] .tg[data-p=Kellye]').get_attribute('aria-pressed')=='true')
    page.click('[data-tagctx=pv] .tg[data-p=Lauren]'); page.wait_for_timeout(200)
    e=get(page,'h3c-pic-Nina')['n1']
    ck('adding a tag saves it with a tag time',e.get('tg')==['Kellye','Lauren'] and e.get('ta',0)>1,e)
    page.click('[data-tagctx=pv] .tg[data-p=Kellye]'); page.click('[data-tagctx=pv] .tg[data-p=Lauren]'); page.wait_for_timeout(200)
    e=get(page,'h3c-pic-Nina')['n1']
    ck('removing every tag clears the list',not e.get('tg'),e)
    page.click('[data-act=pvtag]'); page.wait_for_timeout(200)
    ck('Done closes the row and offers Tag someone',page.locator('[data-tagctx=pv]').count()==0 and 'tag someone' in page.locator('[data-act=pvtag]').text_content().lower())
    page.goto('file://'+os.path.abspath(APP)+'#photo/Nina.n2'); page.wait_for_timeout(400)
    ck('a private photo has no tag link',page.locator('[data-act=pvtag]').count()==0)
    page.goto('file://'+os.path.abspath(APP)+'#photo/Kellye.k1'); page.wait_for_timeout(300)
    ck('no page errors on edit tags',not errs,errs)
    print(f'{checks} checks, {fails} failed')
