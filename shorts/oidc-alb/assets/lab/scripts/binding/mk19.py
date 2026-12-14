"""Turn the Caddy access log into data/19-first-binding.txt. Env: WORKSTATION_IP, IDP_HOST, EDGE_PREFIXES (comma list)."""
import os, json, datetime, collections
raw = open('serial-caddy.jsonl').read().splitlines()
lines = []
for l in raw:
    try:
        lines.append(json.loads(l))
    except Exception:
        lines.append(None)
OFF = 6.6  # Caddy clock minus workstation clock (probe at 15:57:52 local, 15:57:59.09 in Caddy)
T0 = datetime.datetime(2026, 12, 12, 15, 57, 54, tzinfo=datetime.timezone.utc).timestamp() + OFF
EDGE_PFX = tuple(os.environ['EDGE_PREFIXES'].split(','))
edge = {}
for d in lines:  # number edge addresses in order of first discovery fetch
    if d and 'openid-configuration' in d['request']['uri'] and d['request']['remote_ip'].startswith(EDGE_PFX):
        edge.setdefault(d['request']['remote_ip'], f'edge-{len(edge) + 1}')


def who(ip):
    if ip == os.environ['WORKSTATION_IP']:
        return 'workstation'
    if ip.startswith(EDGE_PFX):
        edge.setdefault(ip, f'edge-{len(edge) + 1}')
        return edge[ip]
    return None


def ua(d):
    return (d['request']['headers'].get('User-Agent') or [''])[0]


print('# First binding of a Datum ALB SecurityPolicy to an outside OIDC issuer (Keycloak 26.8.2 on a GCP VM behind Caddy 2).')
print("# Lab, 2026-12-12 UTC. Sources: the IdP's Caddy access log (JSON, streamed over the VM serial port) and datumctl status polls.")
print('# t = 0 is `datumctl apply -f securitypolicy-bind.yaml`. Caddy and workstation clocks differ by ~6.6 s; times are corrected, +-1 s.')
print('# edge-N = a distinct source address of Datum edge traffic. Internet scanner requests (many) are left out.')
print('# Caddy logs Authorization as present only; no token, code or secret is in this file.\n')
print('== Policy status and an unauthenticated probe of https://<tools-host>/ (workstation clock)')
for l in open('bind-timeline.txt'):
    print('  ' + l.rstrip().replace(os.environ['IDP_HOST'], '<idp-host>'))
print('\n== Requests from Datum to the IdP, first 30 s after apply')
for d in lines:
    if not d:
        continue
    r = d['request']
    t = d['ts'] - T0
    w = who(r['remote_ip'])
    if w and w != 'workstation' and -2 < t < 30 and not r['host'].startswith('app.'):
        print(f'  t+{t:4.1f}s  {w:7} {r["method"]:4} {r["uri"].split("?")[0]:44} {d["status"]}  UA={ua(d)}')
print("\n== Discovery fetches while the policy existed (per minute, all edge addresses)")
c = collections.Counter()
for d in lines:
    if d and 'openid-configuration' in d['request']['uri'] and ua(d).startswith('Go-http'):
        c[int((d['ts'] - T0) // 60)] += 1
for m in range(0, max(c) + 1):
    print(f'  minute {m:2}: {c[m]:4}')
print(f'  total {sum(c.values())} from {len(edge)} addresses; bursts, no fixed interval.')
print('  Minutes 13-15 include the policy and Secret edits below. The discovery client never fetched the JWKS.')


def window(a, b, title, tail):
    print(f'\n== {title}')
    for d in lines:
        if not d or not (a <= d['ts'] - T0 < b):
            continue
        r = d['request']
        w = who(r['remote_ip'])
        if not w or 'openid-configuration' in r['uri'] or '/resources/' in r['uri']:
            continue
        h = r['headers']
        extra = []
        if 'Authorization' in h:
            extra.append('Authorization:<present>')
        if 'Content-Type' in h:
            extra.append('Content-Type:' + h['Content-Type'][0])
        host = '<app>' if r['host'].startswith('app.') else '<idp>'
        print(f'  t+{d["ts"] - T0:5.0f}s {w:11} {r["proto"]:8} {r["method"]:4} {host}{r["uri"].split("?")[0][:44]:44} '
              f'{d["status"]} {d.get("duration", 0):.2f}s UA={ua(d)[:20] or "(none)"} {" ".join(extra)}')
    for x in tail:
        print('  ' + x)


window(230, 300, 'First sign-in (alice); the browser runs on the workstation',
       ['browser: GET / 302 -> auth 200 -> POST authenticate 302 -> GET /oauth2/callback 302 -> GET / 200',
        '<app> is the backend; it received x-webauth-user=alice'])
window(830, 880, 'Client secret in the Datum Secret replaced with a wrong value; sign-in ~60 s later',
       ['browser: GET / 302 -> auth 200 -> POST authenticate 302 -> GET /oauth2/callback 401, body "OAuth flow failed."',
        'The Secret change reached the edge without a policy change.'])
window(880, 930, 'Secret restored; redirectURL changed to https://<tools-host>/oauth2/cb-unregistered (not registered in Keycloak)',
       ['browser: GET / 302 -> auth?...&redirect_uri=https://<tools-host>/oauth2/cb-unregistered',
        'Keycloak page: "We are sorry...  Invalid parameter: redirect_uri". No code issued, no token request.'])
window(930, 1000, 'Original policy restored; sign-in ~25 s later',
       ['<app> received x-webauth-user=alice. After the policy change the keys were fetched again.'])
