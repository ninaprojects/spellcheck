"""The brew questions live in brew.json (Dec 17 2026). A page opened from file:// cannot fetch it, so tests that need the brew
put the file's text where the app keeps its copy on the phone (localStorage h3-brew) before the page loads:
    page.add_init_script(BREW_SEED)"""
import json, os
BREW_TEXT = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'brew.json'), encoding='utf-8').read()
BREW_SEED = "try{if(!localStorage.getItem('h3-brew'))localStorage.setItem('h3-brew',%s)}catch(e){}" % json.dumps(BREW_TEXT)
