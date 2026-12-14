"""Browser captures for the internal-tool section (Grafana behind ALB OIDC).
Writes only redacted data: no token, cookie value, code, state or password is saved."""
import base64, json, re, sys, time
from datetime import datetime, timezone
from urllib.parse import urlsplit, parse_qsl
from playwright.sync_api import sync_playwright

LAB = '/lab3'
OUT, EV = f'{LAB}/out', f'{LAB}/evidence'
import os
SHOT = os.environ.get('SHOTPFX', '')
sec = dict(l.strip().split('=', 1) for l in open(f'{LAB}/work/secrets.env'))
hosts = dict(kv.split('=') for kv in open(f'{LAB}/work/hosts.txt').read().split())
TOOLS = f"https://{hosts['tools']}/"
DIRECT = f"https://{hosts['direct']}/"
PROXY = {'server': sys.argv[1]} if len(sys.argv) > 1 else None
SECRET_PARAMS = {'code', 'state', 'code_challenge', 'nonce', 'session_state', 'session_code', 'execution', 'tab_id', 'client_data', 'iss'}
JWT_RE = r'eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}'
log = open(f'{EV}/' + (__import__('os').environ.get('RUNLOG') or 'B-browser-run.txt'), 'a')


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')[:-4] + 'Z'


def say(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    log.write(s + '\n')
    log.flush()


def scrub_url(u):
    p = urlsplit(u)
    q = [(k, f'<{len(v)} chars>' if k in SECRET_PARAMS else v) for k, v in parse_qsl(p.query, keep_blank_values=True)]
    qs = '&'.join(f'{k}={scrub_url(v) if v.startswith("http") else v}' for k, v in q)
    return f'{p.scheme}://{p.netloc}{p.path}' + (f'?{qs}' if qs else '')


def cookie_summary(sc):
    name = sc.split('=', 1)[0]
    attrs = [a.strip().split('=')[0] for a in sc.split(';')[1:]]
    m = re.search(r'Max-Age=(\d+)', sc, re.I)
    return {'name': name, 'attrs': attrs, 'max_age': int(m.group(1)) if m else None}


def jwt_claims(tok):
    from urllib.parse import unquote
    m = re.search(JWT_RE, unquote(tok))
    if not m:
        return {'note': f'id-token cookie is not a bare JWT (len {len(tok)}, starts {tok[:3]!r})'}
    p = m.group(0).split('.')[1]
    return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)))


def trace(page, chain):
    def on_resp(r):
        req = r.request
        if req.resource_type != 'document' or req.frame != page.main_frame:
            return
        h = r.headers_array()
        chain.append({
            't': now(), 'method': req.method, 'url': scrub_url(r.url), 'status': r.status,
            'location': scrub_url(r.headers.get('location', '')) if r.headers.get('location') else None,
            'set_cookie': [cookie_summary(x['value']) for x in h if x['name'].lower() == 'set-cookie'],
            'request_cookie_names': sorted(c.split('=')[0].strip() for c in (req.all_headers().get('cookie') or '').split(';') if c.strip()),
        })
    page.on('response', on_resp)


def api_user(page, base):
    page.goto(base + 'api/user', wait_until='load')
    txt = page.inner_text('body')
    try:
        u = json.loads(txt)
        return {k: u.get(k) for k in ('login', 'email', 'name', 'isGrafanaAdmin', 'orgId')}
    except Exception:
        return {'raw': re.sub(JWT_RE, '<jwt>', txt[:200])}


def login(browser, user, pw, name, headers=None, shots=True):
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, device_scale_factor=2, locale='en-US', timezone_id='UTC', extra_http_headers=headers or {})
    page = ctx.new_page()
    chain = []
    trace(page, chain)
    say(f'\n### {name}  user={user}  extra request headers={sorted((headers or {}).keys())}  {now()}')
    page.goto(TOOLS, wait_until='domcontentloaded', timeout=120000)
    page.wait_for_selector('#username', timeout=120000)
    if shots:
        page.screenshot(path=f'{OUT}/{SHOT}{name}-01-keycloak.png')
    page.fill('#username', user)
    page.fill('#password', pw)
    page.click('#kc-login')
    page.wait_for_url(lambda u: u.startswith(TOOLS) and '/oauth2/' not in u, timeout=120000)
    page.wait_for_load_state('networkidle', timeout=60000)
    time.sleep(4)
    if shots:
        page.screenshot(path=f'{OUT}/{SHOT}{name}-02-landing.png')
    for c in chain:
        say(json.dumps(c))
    cookies = {c['name']: c for c in ctx.cookies(TOOLS)}
    say('browser cookies for the tools host:', sorted(cookies))
    idc = next((c for n, c in cookies.items() if n.startswith('id-token')), None)
    if idc:
        cl = jwt_claims(idc['value'])
        if 'note' in cl:
            say(cl['note'])
        keep = ('iss', 'aud', 'sub', 'preferred_username', 'email', 'name', 'groups', 'plan', 'iat', 'exp', 'azp')
        say('id-token claims:', json.dumps({k: cl.get(k) for k in keep}))
    return ctx, page, chain


def main():
    with sync_playwright() as p:
        kw = {'headless': True}
        if PROXY:
            kw['proxy'] = PROXY
        b = p.chromium.launch(**kw)

        # 1 alice, staff: full chain, Grafana as alice
        ctx, page, chain = login(b, 'alice', sec['ALICE_PW'], 'alice')
        json.dump(chain, open(f'{EV}/{SHOT}B-01-alice-chain.json', 'w'), indent=1)
        say('alice /api/user via ALB:', json.dumps(api_user(page, TOOLS)))
        page.goto(TOOLS + 'profile', wait_until='networkidle')
        time.sleep(2)
        page.screenshot(path=f'{OUT}/{SHOT}alice-03-profile.png')
        ctx.close()

        # 2 alice sends a forged X-WEBAUTH-USER: admin through the ALB
        ctx, page, _ = login(b, 'alice', sec['ALICE_PW'], 'alice-forged', headers={'X-WEBAUTH-USER': 'admin'}, shots=False)
        say('alice + forged X-WEBAUTH-USER: admin, /api/user via ALB:', json.dumps(api_user(page, TOOLS)))
        ctx.close()

        # 3 bob, not staff
        ctx, page, chain = login(b, 'bob', sec['BOB_PW'], 'bob')
        r = page.goto(TOOLS, wait_until='load')
        say('bob GET / via ALB:', r.status, page.inner_text('body')[:80])
        page.screenshot(path=f'{OUT}/{SHOT}bob-03-denied.png')
        ctx.close()

        # 4 direct Grafana URL, no ALB login
        for hdr in ({}, {'X-WEBAUTH-USER': 'admin'}):
            ctx = b.new_context(viewport={'width': 1280, 'height': 800}, device_scale_factor=2, locale='en-US', timezone_id='UTC', extra_http_headers=hdr)
            page = ctx.new_page()
            say(f'\n### direct Grafana URL, headers={hdr}  {now()}')
            try:
                r = page.goto(DIRECT + 'api/user', wait_until='load', timeout=60000)
                say('status', r.status, json.dumps(api_user(page, DIRECT)))
                if hdr:
                    page.goto(DIRECT + 'admin/users', wait_until='networkidle', timeout=60000)
                    time.sleep(5)
                    page.screenshot(path=f'{OUT}/{SHOT}direct-admin.png')
            except Exception as e:
                say('error', type(e).__name__, str(e)[:200])
            ctx.close()
        b.close()


if __name__ == '__main__':
    main()
