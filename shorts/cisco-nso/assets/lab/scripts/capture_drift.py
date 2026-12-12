#!/usr/bin/env python3
"""Run the drift scenario against a live NSO and record it for the animation.

Writes data/12-drift-capture.json: steps with wall-clock start/end (UTC epoch seconds), what was typed,
what came back, and NSO's own log lines (via `datumctl telemetry logs`) for the same window.
Env: DATUMCTL (command), BASE (https://host), NSO_PW, DEVICE (NSO device name), INSTANCE (device Instance), WORKLOAD.
"""
import json, os, re, subprocess, sys, time, shlex
DC = shlex.split(os.environ.get("DATUMCTL", "datumctl"))
BASE, PW = os.environ["BASE"], os.environ["NSO_PW"]
DEV, INST, WL = os.environ["DEVICE"], os.environ["INSTANCE"], os.environ.get("WORKLOAD", "cnso-lab")
OUT = sys.argv[1] if len(sys.argv) > 1 else "data/12-drift-capture.json"
D = f"{BASE}/restconf/data/tailf-ncs:devices/device={DEV}"
steps = []

def api(label, path, shown):
    t0 = time.time()
    r = subprocess.run(["curl", "-sS", "-m", "60", "-u", f"admin:{PW}", "-X", "POST",
                        "-H", "Content-Type: application/yang-data+json",
                        "-H", "Accept: application/yang-data+json", f"{D}/{path}"],
                       capture_output=True, text=True, env={**os.environ, "http_proxy": "", "https_proxy": ""})
    steps.append(dict(panel="nso", label=label, t0=t0, t1=time.time(), typed=f"POST …/device={DEV}/{shown}", out=r.stdout))
    return r.stdout

def oob(lines):
    t0 = time.time()
    script = "\\n".join(lines) + "\\nexit\\n"
    subprocess.run(DC + ["compute", "exec", INST, "--", "sh", "-c",
                         f"cd /tmp/netsim-run && printf '{script}' | ncs-netsim cli-i {DEV} >/dev/null"],
                   capture_output=True, text=True)
    steps.append(dict(panel="device", label="out-of-band change", t0=t0, t1=time.time(), typed=lines, out=""))

api("baseline sync", "sync-from", "sync-from")
api("baseline check", "check-sync", "check-sync")
oob(["enable", "configure terminal", "hostname core-sw-07", "snmp-server community lab-ro RO", "end"])
api("detect", "check-sync", "check-sync")
api("explain", "compare-config", "compare-config")
api("recover", "sync-from", "sync-from")
api("verify", "check-sync", "check-sync")
oob(["enable", "configure terminal", "hostname ios0", "no snmp-server community lab-ro", "end"])  # cleanup, not shown
steps[-1]["panel"] = "cleanup"
time.sleep(25)  # let the log pipeline catch up
t_lo, t_hi = steps[0]["t0"] - 3, steps[-1]["t1"] + 3
r = subprocess.run(DC + ["telemetry", "logs", f'{{datum_workload_name="{WL}"}}', "--since", "10m", "--limit", "-1"],
                   capture_output=True, text=True)
logs = []
for line in r.stdout.splitlines():
    m = re.search(r"(\d\d)-Dec-2026::(\d\d):(\d\d):(\d\d\.\d+) \S+ ncs\[\d+\](\[[^\]]*\])?: (.*)", line)
    if not m: continue
    body = m.group(6)
    if not (body.startswith("audit user: admin") and "RESTCONF" in body) and "progress" not in body: continue
    sec = int(m.group(2)) * 3600 + int(m.group(3)) * 60 + float(m.group(4))
    logs.append((sec, body))
# epoch of NSO's UTC clock for today
day0 = time.mktime(time.strptime(time.strftime("%Y-%m-%d", time.gmtime(steps[0]["t0"])), "%Y-%m-%d")) - time.timezone
logs = [dict(t=day0 + s, text=b) for s, b in sorted(set(logs)) if t_lo <= day0 + s <= t_hi]
json.dump(dict(steps=steps, logs=logs), open(OUT, "w"), indent=1)
print(len(steps), "steps,", len(logs), "log lines in window", t_hi - t_lo, "s")
