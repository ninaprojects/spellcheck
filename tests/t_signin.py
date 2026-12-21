"""Sign-in, step 2b of the two groups plan (Dec 2026, index.html #signin). Firebase sign-in and the database are
faked in the page, with the claim rule (a name can be claimed once) copied from firebase-rules.json. Checks the hidden
page, phone formatting, the code step, claiming a name, Someone new, adding a second way in, and that the normal app
never loads sign-in. Clock pinned, no network, never touches the real database."""
import os, json, datetime
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
APP=os.environ.get('SPELLCHECK_HABITS', os.path.join(HERE,'..','index.html'))
fails=0
def ck(n,ok,d=None):
    global fails
    if not ok: fails+=1; print('FAIL',n,'' if d is None else str(d)[:300])
STUB=r"""
window.__S = window.__S || {};
window.__authCalls = 0;
(function(){
  const S = window.__S;
  const snap = v => ({ exists(){ return v!==undefined && v!==null; }, val(){ return v===undefined?null:v; } });
  function read(path){
    if(path in S) return S[path];
    const pre = path + '/'; let o = null;
    for(const k in S){ if(k.indexOf(pre)===0){ o = o || {}; o[k.slice(pre.length)] = S[k]; } }
    return o;
  }
  let user = null; const subs = [];
  function fire(){ subs.forEach(f=>f(user)); }
  function mkUser(uid, prov){
    const u = { uid, providerData:[{providerId:prov}], reload(){ return Promise.resolve(); },
      linkWithPopup(){ if(u.providerData.some(p=>p.providerId==='google.com')) return Promise.reject({code:'auth/provider-already-linked'});
        u.providerData.push({providerId:'google.com'}); return Promise.resolve({user:u}); },
      linkWithPhoneNumber(n){ window.__lastPhone=n; return Promise.resolve({ confirm(c){ if(c!=='123456') return Promise.reject({code:'auth/invalid-verification-code'}); u.providerData.push({providerId:'phone'}); return Promise.resolve({user:u}); } }); } };
    return u;
  }
  const AUTH = {
    get currentUser(){ return user; },
    onAuthStateChanged(cb){ subs.push(cb); setTimeout(()=>cb(user),0); return ()=>{}; },
    signInWithPopup(){ user = mkUser('uG', 'google.com'); setTimeout(fire,0); return Promise.resolve({user}); },
    signInWithPhoneNumber(n){ window.__lastPhone = n; return Promise.resolve({ confirm(c){
      if(c!=='123456') return Promise.reject({code:'auth/invalid-verification-code'});
      user = mkUser('uP', 'phone'); setTimeout(fire,0); return Promise.resolve({user}); } }); },
    signOut(){ user = null; setTimeout(fire,0); return Promise.resolve(); }
  };
  window.firebase = {
    initializeApp(){},
    database(){ return { ref(path){ path = path || ''; return {
      once(){ window.__READS=(window.__READS||[]); window.__READS.push(path); return Promise.resolve(snap(read(path))); },
      on(evt, cb){ setTimeout(()=>cb(snap(read(path))),0); }, off(){},
      set(v){ window.__SETS=(window.__SETS||[]); window.__SETS.push(path);
        if(path.indexOf('claims/')===0){ const p=path.slice(7);
          if(S[path]!==undefined || !['Nina','Kellye','Lauren','Carolina'].includes(p) || !user || v!==user.uid) return Promise.reject(new Error('PERMISSION_DENIED')); }
        if(path.indexOf('users/')===0){ if(!user || path!=='users/'+user.uid) return Promise.reject(new Error('PERMISSION_DENIED'));
          if(v.person && S['claims/'+v.person]!==user.uid) return Promise.reject(new Error('PERMISSION_DENIED')); }
        S[path]=v; return Promise.resolve(); },
      update(o){ window.__SETS=(window.__SETS||[]); window.__SETS.push(path); // the app updates the account record, never overwrites it
        if(path===''){ // one write from the root, as in firebase-rules.json: a name and its claim land together or not at all
          if(!user) return Promise.reject(new Error('PERMISSION_DENIED'));
          const own='users/'+user.uid+'/', rec={}; let nm=null;
          for(const k in o){ if(k.indexOf(own)===0){ rec[k.slice(own.length)]=o[k]; if(k===own+'name') nm=o[k]; } else if(k.indexOf('claims/')!==0) return Promise.reject(new Error('PERMISSION_DENIED')); }
          for(const k in o){ if(k.indexOf('claims/')!==0) continue; const key=k.slice(7);
            if(window.__race===key){ S[k]='racer'; window.__race=null; }
            if(o[k]!==user.uid || (S[k]!==undefined && S[k]!==user.uid) || ['nina','kellye','lauren','carolina'].includes(key)) return Promise.reject(new Error('PERMISSION_DENIED')); }
          if(nm!==null){ const key=nm.toLowerCase().replace(/[.#$\[\]\/]/g,''); const held=('claims/'+key in o)?o['claims/'+key]:S['claims/'+key]; if(held!==user.uid) return Promise.reject(new Error('PERMISSION_DENIED')); }
          for(const k in o){ if(k.indexOf('claims/')===0) S[k]=o[k]; }
          S['users/'+user.uid]=Object.assign({}, S['users/'+user.uid]||{}, rec); return Promise.resolve(); }
        if(path.indexOf('users/')===0){ if(!user || path!=='users/'+user.uid) return Promise.reject(new Error('PERMISSION_DENIED'));
          if(o.person && S['claims/'+o.person]!==user.uid) return Promise.reject(new Error('PERMISSION_DENIED')); }
        S[path]=Object.assign({}, S[path]||{}, o); return Promise.resolve(); },
      remove(){ delete S[path]; return Promise.resolve(); }
    }; } }; },
    messaging(){ return { getToken(){ return Promise.resolve(null); }, onMessage(){} }; }
  };
  firebase.database.ServerValue = {TIMESTAMP:1};
  firebase.auth = function(){ window.__authCalls++; return AUTH; };
  firebase.auth.GoogleAuthProvider = function(){};
  firebase.auth.RecaptchaVerifier = function(){ this.clear = function(){}; };
})();
"""
def new_page(b, w, seed=None):
    ctx=b.new_context(viewport={'width':w,'height':800},has_touch=True,is_mobile=True)
    p=ctx.new_page(); p.clock.install(time=datetime.datetime(2026,12,8,12,0,0))
    p.route('**/*',lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    p.add_init_script("window.__S=%s;" % json.dumps(seed or {}))
    p.add_init_script(STUB)
    errs=[]; p.on('pageerror',lambda e: errs.append(str(e)))
    return p,errs
def T(p,sel): return ' '.join((p.locator(sel).first.text_content() or '').split())
with sync_playwright() as pw:
    b=pw.chromium.launch()
    for w in (360,390,430):
        # the normal app never starts sign-in
        p,errs=new_page(b,w)
        p.add_init_script("localStorage.setItem('h3-whoami','Nina');localStorage.setItem('h3c-prof-Nina',JSON.stringify({setup:true}));")
        p.goto('file://'+os.path.abspath(APP)+'#today'); p.wait_for_timeout(600)
        ck(f'{w} Today never starts sign-in',p.evaluate('window.__authCalls')==0)
        ck(f'{w} Today has no sign-in screen',p.locator('.si').count()==0)
        # start screen
        p.evaluate("location.hash='#signin'"); p.wait_for_timeout(400)
        ck(f'{w} hidden page opens',T(p,'.si .h1')=='Come on in.')
        btns=[x.strip() for x in p.locator('.si [data-si]').all_text_contents()]
        ck(f'{w} two ways in, Google and phone, no email {btns}',btns==['Google','Phone #'])
        ck(f'{w} sign-in title uses the page title serif',p.evaluate("(()=>{const c=getComputedStyle(document.querySelector('.si .h1'));return c.fontFamily.startsWith('\"Instrument Serif\"')&&c.fontWeight==='400'})()"))
        ck(f'{w} wordmark stays Noto Serif Display',p.evaluate("getComputedStyle(document.querySelector('.si .brand')).fontFamily").startswith('"Noto Serif Display"'))
        ck(f'{w} footer says your group',"what your group sees" in p.locator('.si').text_content())
        p.evaluate("location.hash='#setup'"); p.wait_for_timeout(300)
        ck(f'{w} setup title uses the page title serif',p.evaluate("getComputedStyle(document.querySelector('.h1')).fontFamily").startswith('"Instrument Serif"'))
        ck(f'{w} name picker title uses the page title serif',p.evaluate("viewGate().includes('<div class=\"h1 ftitle\">Welcome back. Which witch are you?')"))
        p.context.close()
        # phone flow and claiming a name, with Kellye already taken
        p,errs=new_page(b,w,{'claims/Kellye':'someoneElse'})
        p.goto('file://'+os.path.abspath(APP)+'#signin'); p.wait_for_timeout(400)
        p.click('[data-si=phone]'); p.wait_for_selector('#si-phone')
        p.locator('#si-phone').press_sequentially('2245870897')
        ck(f'{w} phone formats as typed',p.input_value('#si-phone')=='(224) 587-0897',p.input_value('#si-phone'))
        p.fill('#si-phone',''); p.locator('#si-phone').press_sequentially('+1 224 587 0897')
        ck(f'{w} a leading +1 is handled',p.input_value('#si-phone')=='(224) 587-0897',p.input_value('#si-phone'))
        ck(f'{w} reCAPTCHA notice shows',p.locator('.si').text_content().count('Protected by reCAPTCHA')==1)
        ck(f'{w} no friends-can-find-you promise yet','Friends can find you' not in p.locator('.si').text_content())
        p.fill('#si-phone',''); p.locator('#si-phone').press_sequentially('22458'); p.click('[data-si=send]'); p.wait_for_timeout(200)
        ck(f'{w} short number is caught',"10 digit" in T(p,'.si [role=alert]'))
        p.fill('#si-phone',''); p.locator('#si-phone').press_sequentially('2245870897'); p.click('[data-si=send]'); p.wait_for_selector('#si-code')
        ck(f'{w} sends the full number',p.evaluate('window.__lastPhone')=='+12245870897')
        ck(f'{w} code screen shows the number',"(224) 587-0897" in p.locator('.si').text_content())
        p.fill('#si-code','111111'); p.click('[data-si=confirm]'); p.wait_for_timeout(200)
        ck(f'{w} wrong code message',"didn't match" in T(p,'.si [role=alert]'))
        p.fill('#si-code','123456'); p.click('[data-si=confirm]'); p.wait_for_selector('text=Which witch are you?')
        ck(f'{w} taken name is shown and disabled',p.locator('[data-si="pick:Kellye"]').is_disabled() and 'Taken' in T(p,'[data-si="pick:Kellye"]'))
        p.click('[data-si="pick:Nina"]'); p.click('[data-si=ask]'); p.wait_for_selector('.si-ask')
        ck(f'{w} confirm asks first',T(p,'.si-ask .h2')=='Claim Nina?')
        p.click('[data-si=claim]'); p.wait_for_selector("text=You're in, Nina.")
        S=p.evaluate('window.__S')
        ck(f'{w} claim saved',S.get('claims/Nina')=='uP',S)
        ck(f'{w} user record saved',(S.get('users/uP') or {}).get('person')=='Nina' and (S.get('users/uP') or {}).get('how')=='phone',S.get('users/uP'))
        ck(f'{w} never writes recalData',not any(x.startswith('recalData') for x in p.evaluate('window.__SETS||[]')))
        ck(f'{w} offers Google as a second way in',p.locator('[data-si=addgoogle]').count()==1)
        p.evaluate("window.__S['users/uP']=Object.assign({},window.__S['users/uP'],{shared:{name:'Nina'}})")  # data saved under the account must survive a second sign-in method
        p.click('[data-si=addgoogle]'); p.wait_for_timeout(300)
        ck(f'{w} linking keeps the rest of the account record',((p.evaluate('window.__S')['users/uP'] or {}).get('shared') or {}).get('name')=='Nina')
        ck(f'{w} Google linked to the same account',p.locator('[data-si=addgoogle]').count()==0 and (p.evaluate('window.__S')['users/uP'] or {}).get('how')=='phone,google')
        ck(f'{w} text boxes are 16px or larger',p.evaluate("[...document.querySelectorAll('input')].every(i=>parseFloat(getComputedStyle(i).fontSize)>=16)"))
        ck(f'{w} no sideways scroll',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        ck(f'{w} no page errors (phone)',not errs,errs)
        p.context.close()
        # Google flow, someone grabs Lauren first, then Someone new
        p,errs=new_page(b,w)
        p.goto('file://'+os.path.abspath(APP)+'#signin'); p.wait_for_timeout(400)
        p.click('[data-si=google]'); p.wait_for_selector('text=Which witch are you?')
        p.evaluate("window.__S['claims/Lauren']='beatYou'")
        p.click('[data-si="pick:Lauren"]'); p.click('[data-si=ask]'); p.click('[data-si=claim]'); p.wait_for_timeout(300)
        ck(f'{w} a name claimed meanwhile is refused',"already claimed Lauren" in T(p,'.si [role=alert]'))
        ck(f'{w} the list refreshes',p.locator('[data-si="pick:Lauren"]').is_disabled())
        p.click('[data-si=new]'); p.wait_for_selector('#si-name')
        p.click('[data-si=newsave]'); p.wait_for_timeout(150)
        ck(f'{w} empty name is caught',"Type the name" in T(p,'.si [role=alert]'))
        p.fill('#si-name','Erin'); p.click('[data-si=newsave]'); p.wait_for_selector("text=You're in, Erin.")
        S=p.evaluate('window.__S')
        ck(f'{w} new person saved with their claim, in lower case',(S.get('users/uG') or {}).get('name')=='Erin' and S.get('claims/erin')=='uG' and 'claims/Erin' not in S)
        ck(f'{w} the list of names is never read','claims' not in p.evaluate('window.__READS'),p.evaluate('window.__READS'))
        ck(f'{w} offers a phone as a second way in',p.locator('[data-si=addphone]').count()==1)
        p.click('[data-si=out]'); p.wait_for_selector('text=Come on in.')
        ck(f'{w} sign out goes back to the start',T(p,'.si .h1')=='Come on in.')
        ck(f'{w} no page errors (google)',not errs,errs)
        p.context.close()
    # Unique names (roadmap step 2 part A, Dec 21, 2026): a taken name keeps them on the step with a fresh line each try
    LINES=["Plot twist: there's already an Olivia. Add a last initial so we can tell you apart.",
           'There can only be one Olivia here, and they got here first. Try a last initial or a nickname.',
           'Two Olivias at one table? Not this season. Add a last initial or a nickname.',
           'Olivia is spoken for. A last initial or a nickname will do the trick.']
    for w in (360,390,430):
        p,errs=new_page(b,w,{'claims/olivia':'someoneElse','claims/Nina':'uNina'})
        p.goto('file://'+os.path.abspath(APP)+'#signin'); p.wait_for_timeout(400)
        p.click('[data-si=google]'); p.wait_for_selector('text=Which witch are you?')
        p.click('[data-si=new]'); p.wait_for_selector('#si-name')
        seen=[]
        for typed in ('Olivia','olivia','Olivia.','OLIVIA','Olivia'):
            p.fill('#si-name',typed); p.click('[data-si=newsave]'); p.wait_for_timeout(250)
            seen.append(T(p,'.si [role=alert]'))
        exp=[LINES[0],LINES[1].replace('Olivia','olivia'),LINES[2],LINES[3].replace('Olivia','OLIVIA'),LINES[0]]
        ck(f'{w} taken in any case or with a period, the four lines in order, then round again',seen==exp,seen)
        ck(f'{w} they stay on the name step with what they typed',p.locator('#si-name').input_value()=='Olivia' and p.locator('text=Welcome in.').count()==1)
        S=p.evaluate('window.__S')
        ck(f'{w} nothing was saved for a taken name','users/uG' not in S and S.get('claims/olivia')=='someoneElse',S)
        p.fill('#si-name','lauren'); p.click('[data-si=newsave]'); p.wait_for_timeout(250)
        ck(f'{w} a coven name is taken for a new person too',T(p,'.si [role=alert]')=='There can only be one lauren here, and they got here first. Try a last initial or a nickname.',T(p,'.si [role=alert]'))
        ck(f'{w} the taken line wraps on a small screen',p.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        # someone grabs the name between the check and the save
        p.evaluate("window.__race='jo r'")
        p.fill('#si-name','Jo  R'); p.click('[data-si=newsave]'); p.wait_for_timeout(300)
        t=T(p,'.si [role=alert]')
        ck(f'{w} a name taken a moment ago gets the taken line, not an error',"Jo R" in t and "didn't save" not in t,t)
        p.fill('#si-name','Olivia R.'); p.click('[data-si=newsave]'); p.wait_for_selector("text=You're in, Olivia R..")
        S=p.evaluate('window.__S')
        ck(f'{w} a different name saves with its claim',(S.get('users/uG') or {}).get('name')=='Olivia R.' and S.get('claims/olivia r')=='uG',S)
        ck(f'{w} the list of names is never read (taken flow)','claims' not in p.evaluate('window.__READS'))
        ck(f'{w} no page errors (taken)',not errs,errs)
        p.context.close()
    p,errs=new_page(b,390); p.goto('file://'+os.path.abspath(APP)+'#signin'); p.wait_for_timeout(300)
    pl=p.evaluate("['James','Max','Inez','Sasha','Mitch','Kellye','Lauren V'].map(namePlural)")
    ck('plurals for the Not this season line',pl==['Jameses','Maxes','Inezes','Sashas','Mitches','Kellyes','Lauren Vs'],pl)
    ck('name keys match the rules',p.evaluate("[nameKey('Lauren V.'),nameKey('A#b$c[d]e/f'),nameKey('ZOË')]")==['lauren v','abcdef','zoë'])
    ck('names are tidied before saving',p.evaluate("[nameClean('  Jo   R  '),nameClean('<b>Al</b>'),nameClean('x'.repeat(50)).length]")==['Jo R','bAl/b',40])
    p.context.close()
print('t_signin:','FAIL' if fails else 'PASS')
raise SystemExit(1 if fails else 0)
