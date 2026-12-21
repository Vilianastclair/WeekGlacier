"""Memory-only registration through the official page for this disposable runner."""
import hashlib, json, re, secrets, sys, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4,UUID
from difflib import SequenceMatcher
from playwright.sync_api import sync_playwright

ORIGIN='https://cloud.viliana.cn'
root=Path(sys.argv[1]); root.mkdir(exist_ok=True)
email='smoke-'+uuid4().hex+'@example.invalid'
password='Wg7!'+secrets.token_urlsafe(32)
received=threading.Event();enrolled=threading.Event();stop=threading.Event()
state={}
def evidence(name): (root/name).touch()
def require(v):
    if not v: raise ValueError('unexpected test state')
def digest(v):return hashlib.sha256(v.encode()).hexdigest()
class Local(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        status=400
        try:
            require(self.client_address[0]=='127.0.0.1' and self.headers.get('Host')=='127.0.0.1:48751')
            length=int(self.headers.get('Content-Length',0));require(0<length<8192)
            s=self.rfile.read(length).decode()
            if self.path=='/first-sign-in' and not received.is_set():
                u=urlsplit(s);q=parse_qs(u.query);redirect=urlsplit(q['redirect_uri'][0])
                require((u.scheme,u.netloc,u.path)==('https','cloud.viliana.cn','/v1/auth/authorize')
                        and set(q)=={'response_type','client_id','redirect_uri','code_challenge','code_challenge_method','state','device_id'}
                        and q['client_id']==['weekglacier-native'] and q['code_challenge_method']==['S256']
                        and redirect.scheme=='http' and redirect.hostname=='127.0.0.1' and redirect.path=='/oauth/callback'
                        and not u.fragment and all(len(v)==1 for v in q.values()))
                device=str(UUID(q['device_id'][0]));state['url']=s
                (root/'subject.json').write_text(json.dumps({'account_email_sha256':digest(email),'install_device_sha256':digest(device)}))
                received.set()
            elif self.path in ('/profile-a','/profile-b') and enrolled.is_set():
                lines=json.loads(s); require(isinstance(lines,list) and len(lines)<120)
                text=max((SequenceMatcher(None,email,row.replace(' ','').lower()).ratio() for row in lines if isinstance(row,str)),default=0)
                require(text>=0.79);evidence(self.path[1:])
            else:raise ValueError()
            status=204
        except Exception:pass
        self.send_response(status);self.end_headers()
def serve():
    with HTTPServer(('127.0.0.1',48751),Local) as listener:
        listener.timeout=1
        while not stop.is_set():listener.handle_request()
threading.Thread(target=serve,daemon=True).start()

stage='loopback'
try:
    evidence('listening')
    deadline=time.monotonic()+300
    while not received.wait(.5):
        if (root/'finish').exists() or time.monotonic()>deadline:raise ValueError('no registration needed')
    end=time.monotonic()+60
    # No XCTest screen recording is active while the password is entered.
    while not (root/'browser-permitted').exists() and time.monotonic()<end:
        if (root/'finish').exists():raise ValueError('no registration needed')
        time.sleep(.2)
    require((root/'browser-permitted').exists())
    with sync_playwright() as p:
        stage='browser-launch'
        browser=p.chromium.launch(chromium_sandbox=True,headless=False)
        ctx=browser.new_context(accept_downloads=False)
        try:
            stage='authorize-navigation'
            tab=ctx.new_page();response=tab.goto(state.pop('url'),wait_until='commit',timeout=30000)
            require(tab.url.startswith(ORIGIN+'/v1/auth/authorize?'))
            if response and response.status >= 400: print('Disposable authorization HTTP status:',response.status,flush=True)
            stage='registration-controls'
            tab.locator('#login a[href="#register"]').click()
            frm=tab.locator('#register form')
            frm.locator('[name=email]').fill(email)
            frm.locator('[name=password]').fill(password)
            frm.locator('[name=confirm_password]').fill(password)
            stage='registration-submit'
            state['submitted']=True
            frm.locator('button[type=submit]').click()
            # The genuine callback in the installed app completes code redemption.
            for _ in range(80):
                u=urlsplit(tab.url)
                if u.hostname=='127.0.0.1' and u.path=='/oauth/callback':break
                if u.netloc=='cloud.viliana.cn' and u.path=='/account':break
                tab.wait_for_timeout(300)
            else:raise ValueError('normal signup did not complete')
            enrolled.set()
        finally:ctx.close();browser.close()
    evidence('registered')
    # The server maintainer owns narrowly scoped disposal after observing B.
    password=None
    for _ in range(1800):
        if (root/'finish').exists():break
        time.sleep(.5)
except Exception as ex:
    # Playwright exception text may embed the authorization URL. Report only class.
    code=re.search(r'net::(ERR_[A-Z0-9_]{2,60})\b',str(ex))
    detail=code.group(1) if code else ('timeout' if 'Timeout' in str(ex) else 'redacted')
    print('Disposable first sign in:',stage,type(ex).__name__,detail,flush=True);evidence('failure')
finally:
    stop.set()
