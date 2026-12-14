import json, os, re, time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

LAB = '/lab2'
OUT = f'{LAB}/out'
EV = f'{LAB}/evidence'
sec = dict(l.strip().split('=', 1) for l in open(f'{LAB}/work/secrets.env'))
GW = open(f'{LAB}/evidence/A-gw-hostname.txt').read().strip()
BASE = f'https://{GW}/'
PROXY = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy') or None
if os.environ.get('NO_BROWSER_PROXY') == '1':
    PROXY = None

JWT_RE = r'eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}'
JWT_JS = r'/eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}/g'

# Runs in the page: replace sensitive values (keys matching authorization, cookie, token) and any
# JWT-looking string in the DOM text, then return the redacted text.
REDACT_JS = """
() => {
  const sens = k => /authorization|cookie|token/i.test(k);
  const R = s => '<redacted len=' + String(s).length + '>';
  const allR = v => Array.isArray(v) ? v.map(allR)
      : (v && typeof v === 'object') ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, allR(x)]))
      : R(v);
  const walk = v => Array.isArray(v) ? v.map(walk)
      : (v && typeof v === 'object') ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, sens(k) ? allR(x) : walk(x)]))
      : v;
  const el = document.querySelector('pre') || document.body;
  const txt = el.innerText;
  let out;
  try { out = JSON.stringify(walk(JSON.parse(txt)), null, 2); }
  catch (e) { out = txt; }
  out = out.replace(JWT_JS, '<redacted jwt>');
  el.textContent = out;
  return out;
}
""".replace('JWT_JS', JWT_JS)

def redact_py(text):
    return re.sub(JWT_RE, '<redacted jwt>', text)

def hostpath(u):
    p = urlsplit(u)
    return f'{p.netloc}{p.path}'

def run_scenario(browser, name, user, pw, shot_prefix, extra_headers=None, post_goto_home=False, login_shot=None):
    ctx = browser.new_context(viewport={'width': 1280, 'height': 800}, device_scale_factor=2,
                              extra_http_headers=extra_headers or {})
    page = ctx.new_page()
    chain = []
    def on_resp(r):
        try:
            if r.request.resource_type == 'document' and r.request.frame == page.main_frame:
                chain.append((r.status, hostpath(r.url)))
        except Exception:
            pass
    page.on('response', on_resp)
    rec = {'scenario': name, 'user': user, 'extra_request_headers_names': sorted((extra_headers or {}).keys())}
    page.goto(BASE, wait_until='domcontentloaded', timeout=120000)
    page.wait_for_selector('#username', timeout=120000)
    page.wait_for_load_state('load')
    if login_shot:
        page.screenshot(path=f'{OUT}/{login_shot}.png')
        rec['kc_login_host'] = urlsplit(page.url).netloc
        rec['kc_login_title'] = page.title()
        rec['pre_login_chain_status_host_path'] = list(chain)
        print(login_shot, 'saved; login host', rec['kc_login_host'], flush=True)
    page.fill('#username', user)
    page.fill('#password', pw)
    page.click('#kc-login')
    page.wait_for_url(lambda u: u.startswith(BASE) and '/oauth2/' not in u, timeout=120000)
    page.wait_for_load_state('load')
    if post_goto_home:
        chain.clear()
        page.goto(BASE, wait_until='load', timeout=120000)
    try:
        page.wait_for_selector('pre', timeout=10000)
    except Exception:
        pass
    time.sleep(1)
    txt = page.evaluate(REDACT_JS)
    page.screenshot(path=f'{OUT}/{shot_prefix}.png')
    jpath = f'{OUT}/{shot_prefix}.json'
    open(jpath, 'w').write(redact_py(txt))
    try:
        echo = json.loads(txt)
    except Exception:
        echo = {}
    hdrs = echo.get('headers', {}) or {}
    rec['final_url'] = page.url.split('?')[0]
    rec['document_chain_status_host_path'] = chain
    rec['final_http_status'] = chain[-1][0] if chain else None
    rec['origin_hostname'] = (echo.get('os') or {}).get('hostname')
    hn = str(rec['origin_hostname'])
    rec['origin_is'] = 'echo-a' if 'echo-a' in hn else ('echo-b' if 'echo-b' in hn else 'unknown')
    rec['origin_x_plan'] = hdrs.get('x-plan', '<absent>')
    rec['origin_saw_authorization_header'] = 'authorization' in hdrs
    rec['origin_saw_cookie_header'] = 'cookie' in hdrs
    rec['browser_cookie_names_for_gw'] = sorted(c['name'] for c in ctx.cookies(BASE))
    saved = open(jpath).read()
    rec['jwt_left_in_saved_json'] = len(re.findall(JWT_RE, saved))
    ctx.close()
    print(name, json.dumps(rec, indent=1), flush=True)
    return rec

def main():
    results = []
    with sync_playwright() as p:
        kw = {'headless': True}
        if PROXY:
            kw['proxy'] = {'server': PROXY}
        print('browser proxy used:', bool(PROXY), flush=True)
        browser = p.chromium.launch(**kw)
        results.append(run_scenario(browser, 'alice', 'alice', sec['ALICE_PW'], 'A-02-alice-echo', login_shot='A-01-kc-login'))
        results.append(run_scenario(browser, 'bob', 'bob', sec['BOB_PW'], 'A-03-bob-echo'))
        results.append(run_scenario(browser, 'bob-forged', 'bob', sec['BOB_PW'], 'A-04-bob-forged',
                                    extra_headers={'x-plan': 'pro'}, post_goto_home=True))
        browser.close()
    json.dump(results, open(f'{EV}/A-05-raw-results.json', 'w'), indent=1)

if __name__ == '__main__':
    main()
