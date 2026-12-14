#!/usr/bin/env python3
"""Draw one NSO controller managing three regional devices.

Usage: python3 build_map.py PATH/TO/us-states.json [--preview]
Requires data/18-three-devices.json from scripts/capture_devices.py.
--preview writes separate proposal images and never claims an unmeasured sync result.
Map source (public domain):
https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json
Requires Pillow, ffmpeg and Liberation fonts.
"""
import json, math, shutil, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
FRAMES = HERE / "frames-map"
S, W, H, FPS = 2, 1000, 650, 16.25  # Another 25% faster than the previous 13 fps
NAVY, LIME, LIME_S, CREAM, GREY, MUTED, PINK, PINK_S = "#0C1D31", "#E6F59B", "#7C8A2E", "#F6F5F1", "#8A8E99", "#5A6372", "#EBCFD2", "#B5605E"
LAND, BORDER, BG, GREEN = "#ECEAE3", "#D3CFC4", "#FFFFFF", "#3E7B3A"
def ff(name): return subprocess.run(["fc-match", "-f", "%{file}", name], capture_output=True, text=True).stdout
SANS, SANSB, MONO = ff("Liberation Sans"), ff("Liberation Sans:bold"), ff("Liberation Mono")
def F(p, px): return ImageFont.truetype(p, int(px * S))

# Albers equal-area conic for the lower 48
P1, P2, LAT0, LON0 = map(math.radians, (29.5, 45.5, 37.5, -96.0))
n = (math.sin(P1) + math.sin(P2)) / 2; C = math.cos(P1) ** 2 + 2 * n * math.sin(P1)
rho0 = math.sqrt(C - 2 * n * math.sin(LAT0)) / n
def albers(lon, lat):
    lon, lat = math.radians(lon), math.radians(lat)
    rho = math.sqrt(C - 2 * n * math.sin(lat)) / n; th = n * (lon - LON0)
    return rho * math.sin(th), rho0 - rho * math.cos(th)

states = [f for f in json.load(open(sys.argv[1]))["features"] if f["properties"]["name"] not in ("Alaska", "Hawaii", "Puerto Rico")]
rings = []
for f in states:
    g = f["geometry"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    for poly in polys: rings.append([albers(x, y) for x, y in poly[0]])
xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
MX0, MX1, MY0, MY1 = 215, 785, 100, 390                       # map box on the canvas (1x px)
k = min((MX1 - MX0) / (max(xs) - min(xs)), (MY1 - MY0) / (max(ys) - min(ys)))
ox = MX0 + ((MX1 - MX0) - k * (max(xs) - min(xs))) / 2; oy = MY0 + ((MY1 - MY0) - k * (max(ys) - min(ys))) / 2
def proj(x, y): return ox + (x - min(xs)) * k, oy + (max(ys) - y) * k
def geo(lon, lat): return proj(*albers(lon, lat))


preview = '--preview' in sys.argv
capture_path = HERE / 'data/18-three-devices.json'
if not preview:
    if not capture_path.exists():
        raise SystemExit('Capture all three devices first with scripts/capture_devices.py, or use --preview.')
    capture = json.loads(capture_path.read_text())
    expected = {'ios0': 'us-east-1', 'ioscentral': 'us-central-1', 'ioswest': 'us-west-1'}
    actual = {row['name']: row['location'] for row in capture['devices']}
    assert actual == expected, 'Capture must contain all three devices and locations'
    assert capture['controller'] == 'cnso-lab' and capture['controller_location'] == 'us-east-1'
    assert all(row['http_status'] == 200 and row['ready_replicas'] == 1 and
               row['body']['tailf-ncs:output']['result'] == 'in-sync' for row in capture['devices'])
    stamp = 'Captured ' + capture['captured_at'][:10]
else:
    stamp = 'Proposed topology · central device capture pending'

base = Image.new('RGB', (W * S, H * S), BG)
d = ImageDraw.Draw(base)
for r in rings:
    d.polygon([(x*S, y*S) for x,y in (proj(*p) for p in r)], fill=LAND, outline=BORDER)

def text(d, x, y, value, size=18, color=NAVY, bold=False):
    d.text((x*S, y*S), value, font=F(SANSB if bold else SANS, size), fill=color)

def box(d, rect, fill=CREAM, outline=GREY):
    d.rounded_rectangle([v*S for v in rect], radius=10*S, fill=fill, outline=outline, width=2*S)

def line(d, a, b, progress=1, curve=0):
    points=[]
    for i in range(41):
        t=i/40*progress
        points.append(((a[0]+(b[0]-a[0])*t)*S,
                       (a[1]+(b[1]-a[1])*t-curve*math.sin(math.pi*t))*S))
    d.line(points, fill=NAVY, width=3*S)

EAST, CENTRAL, WEST = geo(-77.49,39.04), geo(-97.04,32.90), geo(-121.89,37.34)
DEVICES = [
    ('ioswest', 'us-west-1', 'San Jose', WEST, (25,425,325,535)),
    ('ioscentral', 'us-central-1', 'Dallas–Fort Worth', CENTRAL, (350,425,650,535)),
    ('ios0', 'us-east-1', 'Ashburn', EAST, (675,425,975,535)),
]
STEPS = [
    'One NSO controller runs in us-east-1.',
    'NSO reaches an IOS simulator in the same location.',
    'Devices in us-central-1 and us-west-1 join the same private network.',
    'One controller checks all three devices.' if preview else 'NSO check-sync: all three devices are in sync.',
]

def frame(step, progress):
    im=base.copy(); d=ImageDraw.Draw(im)
    text(d, 25, 20, 'One NSO controller, three devices', 28, bold=True)
    text(d, 25, 58, 'Simulated Cisco IOS · private IPv6 and SSH', 18, MUTED)
    box(d, (780,105,975,205), LIME,LIME_S)
    text(d, 797,119, 'NSO controller', 21, bold=True)
    text(d, 797,151, 'us-east-1', 17)
    text(d, 797,177, 'Public HTTPS URL', 15, MUTED)
    line(d, (780,170), EAST)
    for name,region,city,pin,rect in DEVICES:
        visible = step>=1 if name=='ios0' else step>=2
        if not visible:
            continue
        p = progress if (step==1 and name=='ios0') or (step==2 and name!='ios0') else 1
        if name!='ios0':
            line(d,EAST,pin,p,65 if name=='ioswest' else 0)
        x,y=pin
        d.ellipse([(x-6)*S,(y-6)*S,(x+6)*S,(y+6)*S],fill=NAVY,outline=BG,width=2*S)
        label_width=d.textlength(city,font=F(SANSB,15))/S
        text(d,x-label_width/2,y-26,city,15,bold=True)
        line(d,pin,((rect[0]+rect[2])/2,rect[1]))
        box(d,rect)
        text(d,rect[0]+16,rect[1]+12,name,22,bold=True)
        text(d,rect[0]+16,rect[1]+43,region,18)
        state = ('capture pending' if preview else 'check-sync: in-sync') if step==3 else 'simulated Cisco IOS'
        text(d,rect[0]+16,rect[1]+76,state,17,MUTED if preview or step<3 else GREEN)
    d.rectangle((0,560*S,W*S,H*S),fill=CREAM)
    text(d,25,578,STEPS[step],20,bold=True)
    text(d,25,614,stamp+' · checks run on demand',15,MUTED)
    return im.resize((W,H),Image.LANCZOS)

FRAMES.mkdir(exist_ok=True)
suffix = '-preview' if preview else ''
try:
    seq=[]
    for step in range(4):
        seq += [(step,i/9) for i in range(10)]
        seq += [(step,1)]*(50 if step==3 else 30)
    for i,(step,t) in enumerate(seq):
        frame(step,t).save(FRAMES/f'f{i:04d}.png')
    frame(3,1).save(OUT/f'08-map-steps{suffix}-poster.png')
    out=OUT/f'08-map-steps{suffix}.gif'
    subprocess.run(['ffmpeg','-y','-loglevel','error','-framerate',str(FPS),'-i',str(FRAMES/'f%04d.png'),
        '-vf','split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=bayer:bayer_scale=4',str(out)],check=True)
finally:
    shutil.rmtree(FRAMES)
print(out)
