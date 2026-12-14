"""Stream the IdP VM's serial port and keep lines tagged CADDYLOG: (Caddy JSON access log)."""
import os,time,sys,json
from gapi import call  # small helper: authorized JSON call to the Compute API
U=f"https://compute.googleapis.com/compute/v1/projects/{os.environ['GCP_PROJECT']}/zones/{os.environ.get('ZONE','us-central1-a')}/instances/oidc-lab-kc/serialPort?port=1&start="
start=0; raw=open('../evidence/serial-caddy.jsonl','a'); boot=open('../evidence/serial-boot.txt','a')
while True:
    try:
        r=call('GET',U+str(start))
        if 'contents' in r:
            for line in r['contents'].splitlines():
                if 'CADDYLOG:' in line: raw.write(line.split('CADDYLOG:',1)[1]+'\n')
                elif 'OIDC_LAB' in line or 'startup-script' in line: boot.write(line+'\n')
            raw.flush(); boot.flush(); start=int(r['next'])
    except Exception as e: print('err',e,flush=True)
    time.sleep(10)
