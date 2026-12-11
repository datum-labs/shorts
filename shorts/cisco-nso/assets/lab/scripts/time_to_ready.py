#!/usr/bin/env python3
"""Cold-start timeline: from `datumctl apply` to NSO answering on its public URL and syncing a device.
Applies MANIFEST (NSO Workload + NetworkService + HTTPProxy + TrafficProtectionPolicy), then polls.
Env: DATUMCTL, MANIFEST, WORKLOAD, NSO_PW, DEVICE_ADDR (private DNS name of an existing device).
Writes data/13-apply-to-ready.json (UTC epoch seconds per milestone)."""
import json, os, re, shlex, subprocess, sys, time
DC = shlex.split(os.environ.get("DATUMCTL", "datumctl"))
WL, PW, MAN, ADDR = os.environ["WORKLOAD"], os.environ["NSO_PW"], os.environ["MANIFEST"], os.environ["DEVICE_ADDR"]
OUT = sys.argv[1] if len(sys.argv) > 1 else "data/13-apply-to-ready.json"
ev = {}
def mark(k):
    if k not in ev: ev[k] = time.time(); print(f"{ev[k]-ev['apply_start']:7.1f}s  {k}", flush=True)
def dc(*a):
    return subprocess.run(DC + list(a), capture_output=True, text=True).stdout
ev["apply_start"] = time.time()
subprocess.run(DC + ["apply", "-f", "-"], input=open(MAN).read(), capture_output=True, text=True)
mark("apply_returned")
host, n = None, 0
while time.time() - ev["apply_start"] < 600 and "first_200" not in ev:
    n += 1
    if n % 3 == 1:
        row = [l for l in dc("compute", "workloads").splitlines() if l.startswith(WL + " ")]
        if row:
            mark("workload_listed")
            if "Available" in row[0] and "1/1" in row[0]: mark("workload_available_1of1")
        if not host:
            h = dc("get", "httpproxy", WL, "-o", "jsonpath={.status.hostnames[0]}").strip()
            if h and "." in h: host = h; mark("proxy_hostname_assigned")
    if host:
        r = subprocess.run(["curl", "-s", "-o", "/dev/null", "-m", "4", "-w", "%{http_code}", "-u", f"admin:{PW}",
                            f"https://{host}/restconf/data/tailf-ncs-monitoring:ncs-state/version"],
                           capture_output=True, text=True, env={**os.environ, "https_proxy": "", "http_proxy": ""})
        code = r.stdout.strip()
        if code not in ("", "000"): mark("first_http_answer_" + code) if "first_http_answer" not in "".join(ev) else None
        if code == "200": mark("first_200")
    time.sleep(1)
# register a device through the new NSO
t = time.time()
add = subprocess.run(["sh", os.path.join(os.path.dirname(__file__), "add-device.sh"), f"https://{host}", f"admin:{PW}", "ios0", ADDR],
                     capture_output=True, text=True, env={**os.environ, "https_proxy": "", "http_proxy": ""})
ev["device_script_s"] = time.time() - t
ev["device_synced"] = '"result": true' in add.stdout and add.stdout.count('"result": true') >= 2
mark("device_synced") if ev["device_synced"] else print("device sync FAILED", add.stdout[-300:])
ev["host_present"] = bool(host)
json.dump(ev, open(OUT, "w"), indent=1)
