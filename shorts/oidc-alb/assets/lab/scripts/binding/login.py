"""Sign in once through the ALB as alice. Logs scrubbed hop chain only."""
import json,sys,re
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qsl
from playwright.sync_api import sync_playwright
W='/lab4/work'; sec=dict(l.strip().split('=',1) for l in open(f'{W}/secrets.env'))
T=open(f'{W}/hosts.txt').read().split('=')[1].strip()
user=sys.argv[1] if len(sys.argv)>1 else 'alice'
SECRET={'code','state','code_challenge','nonce','session_state','session_code','execution','tab_id','client_data','iss'}
def now(): return datetime.now(timezone.utc).strftime('%H:%M:%S.%f')[:-3]+'Z'
def scrub(u):
    p=urlsplit(u); q=[(k,f'<{len(v)} chars>' if k in SECRET else v) for k,v in parse_qsl(p.query,keep_blank_values=True)]
    return f'{p.scheme}://{p.netloc}{p.path}'+('?'+'&'.join(f'{k}={v}' for k,v in q) if q else '')
out=[]
with sync_playwright() as pw:
    b=pw.chromium.launch(); ctx=b.new_context(locale='en-US',timezone_id='UTC'); pg=ctx.new_page()
    def on(r):
        if r.request.resource_type!='document': return
        h=r.headers; sc=[c.split('=',1)[0] for c in (h.get('set-cookie') or '').split('\n') if c]
        out.append({'t':now(),'method':r.request.method,'url':scrub(r.url),'status':r.status,'location':scrub(h['location']) if 'location' in h else None,'set_cookie_names':sc})
    pg.on('response',on)
    body=''
    try:
        pg.goto(f'https://{T}/')
        if pg.locator('#username').count():
            pg.fill('#username',user); pg.fill('#password',sec[user.upper()+'_PW']); pg.click('#kc-login')
        pg.wait_for_load_state('networkidle')
    except Exception as e:
        body='EXC '+str(e)[:200]+' | '
    body+=pg.inner_text('body')[:300]
    body=re.sub(r'cookie-header-present=.*','cookie-header-present=<redacted>',body)
    print(json.dumps({'user':user,'chain':out,'final_body':body},indent=1))
    b.close()
