#!/usr/bin/env python3
"""Capture NSO inventory and check-sync for the three-region lab.

Usage: python3 scripts/capture_devices.py --project PROJECT --output data/18-three-devices.json
Reads the lab's admin password Secret into memory; never prints or records it.
Does not sync-from: a drifted device must remain visible as out-of-sync.
"""
import argparse
import base64
import datetime
import json
from pathlib import Path
import subprocess
import time
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--project', required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()

def get(kind, name):
    return json.loads(subprocess.check_output([
        'datumctl', '--project', args.project, 'get', kind, name, '-o', 'json']))

password = base64.b64decode(get('secret', 'datum-cnso-env')['data']['ADMIN_PASSWORD']).decode()
if not password.startswith('$0$'):
    raise SystemExit('Expected the lab Secret to contain a $0$ password.')
auth = base64.b64encode(('admin:' + password[3:]).encode()).decode()
host = get('httpproxy', 'cnso-lab')['status']['hostnames'][0]

def request(path, method='GET'):
    req = urllib.request.Request('https://' + host + '/restconf/data/' + path,
        method=method, headers={'Authorization': 'Basic ' + auth,
            'Accept': 'application/yang-data+json',
            'Content-Type': 'application/yang-data+json'})
    with urllib.request.urlopen(req, timeout=60) as response:
        return {'http_status': response.status, 'body': json.load(response)}

capture = {'captured_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'controller': 'cnso-lab', 'controller_location': 'us-east-1',
    'inventory': request('tailf-ncs:devices/device?fields=name'), 'devices': []}
for name, workload, location in [
        ('ios0', 'cnso-lab-ios', 'us-east-1'),
        ('ioscentral', 'cnso-lab-ios-central', 'us-central-1'),
        ('ioswest', 'cnso-lab-ios-west', 'us-west-1')]:
    live = get('workload', workload)
    placements = live['spec']['placements']
    actual_locations = {item['name'] for placement in placements for item in placement['locations']}
    if actual_locations != {location}:
        raise SystemExit(f'{workload} has unexpected locations: {actual_locations}')
    start = time.monotonic()
    result = request('tailf-ncs:devices/device=' + name + '/check-sync', 'POST')
    capture['devices'].append({'name': name, 'workload': workload, 'location': location,
        'image': live['spec']['template']['spec']['runtime']['sandbox']['containers'][0]['image'],
        'ready_replicas': live['status'].get('readyReplicas', 0),
        'elapsed_seconds': round(time.monotonic() - start, 3), **result})
    if result['body'].get('tailf-ncs:output', {}).get('result') != 'in-sync':
        raise SystemExit(f'{name} is not in-sync; inspect the device before making a success capture.')
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(capture, indent=2) + '\n')
print(f'Saved {len(capture["devices"])} device checks to {args.output}')
