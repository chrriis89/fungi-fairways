#!/usr/bin/env python3
"""Build a city golf hole for Fungi Fairways from OpenStreetMap streets and buildings plus terrain tiles.

Usage:
  build_city_hole.py MAP.osm TILE_DIR OUT.json REF PAR TITLE TEE_LAT TEE_LON GREEN_LAT GREEN_LON "STREET NAME" [FAIRWAY_HALF_YD]

The named street between the tee and the green becomes the fairway; buildings become solid blocks
(heights from OSM where mapped, otherwise one or two storeys); other streets are drawn as roads;
streams and rivers become water hazards; mapped trees become mushrooms. The green is a round green
centred on GREEN_LAT/LON, as large as the buildings around it allow.
Output uses the same format as build_osm_hole.py (yards, tee at the origin facing -z) plus 'buildings'.
"""
import sys, math, json, os, subprocess, random, xml.etree.ElementTree as ET
from PIL import Image

osm, tiledir, out, ref, par, title = sys.argv[1:7]
T0 = (float(sys.argv[7]), float(sys.argv[8])); G0 = (float(sys.argv[9]), float(sys.argv[10]))
street = sys.argv[11]; FWH = float(sys.argv[12]) if len(sys.argv) > 12 else 9
Z = 15
os.makedirs(tiledir, exist_ok=True)
root = ET.parse(osm).getroot()
nodes, ntags = {}, {}
for n in root.iter('node'):
    nodes[n.get('id')] = (float(n.get('lat')), float(n.get('lon')))
    t = {k.get('k'): k.get('v') for k in n.iter('tag')}
    if t: ntags[n.get('id')] = t
ways = [({k.get('k'): k.get('v') for k in w.iter('tag')}, [nd.get('ref') for nd in w.iter('nd') if nd.get('ref') in nodes]) for w in root.iter('way')]

cl = math.cos(math.radians(T0[0]))
raw = lambda lat, lon: ((lon - T0[1]) * 111320 * cl / .9144, -(lat - T0[0]) * 110574 / .9144)
gx, gz = raw(*G0); dist = math.hypot(gx, gz); F = (gx / dist, gz / dist); R = (-F[1], F[0])
def loc(p):
    x, z = raw(*p); return (round(x * R[0] + z * R[1], 2), round(-(x * F[0] + z * F[1]), 2))
def unloc(lx, lz):
    x = lx * R[0] - lz * F[0]; z = lx * R[1] - lz * F[1]
    return (T0[0] - z * .9144 / 110574, T0[1] + x * .9144 / (111320 * cl))
green = loc(G0)
B = {'x0': -95, 'x1': 95, 'z0': math.floor(green[1] - 60), 'z1': 45}
near = lambda p, m=0: B['x0'] - m < p[0] < B['x1'] + m and B['z0'] - m < p[1] < B['z1'] + m

tiles = {}
def elev_m(lat, lon):
    n = 2 ** Z; X = (lon + 180) / 360 * n * 256 - .5; Y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * 256 - .5
    ix, iy = int(math.floor(X)), int(math.floor(Y)); fx, fy = X - ix, Y - iy
    def at(i, j):
        key = (i // 256, j // 256)
        if key not in tiles:
            f = os.path.join(tiledir, f'{Z}_{key[0]}_{key[1]}.png')
            if not os.path.exists(f):
                subprocess.run(['curl', '-s', '--fail', '--max-time', '60', '-o', f, f'https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{Z}/{key[0]}/{key[1]}.png'], check=True)
            tiles[key] = Image.open(f).convert('RGB').load()
        r, g, b = tiles[key][i % 256, j % 256]
        return r * 256 + g + b / 256 - 32768
    return (at(ix, iy) * (1 - fx) + at(ix + 1, iy) * fx) * (1 - fy) + (at(ix, iy + 1) * (1 - fx) + at(ix + 1, iy + 1) * fx) * fy
BASE = elev_m(*T0) / .9144 - 8   # heights are stored relative to the tee, which sits 8 yd up

def pip(poly, x, z):
    inside = False
    for i in range(len(poly)):
        (xi, zi), (xj, zj) = poly[i], poly[i - 1]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi) + xi: inside = not inside
    return inside
def seg_dist(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]; L = dx * dx + dz * dz
    t = 0 if not L else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L))
    return math.hypot(a[0] + t * dx - p[0], a[1] + t * dz - p[1])
def buffer_line(pts, w):   # one rectangle per segment plus an octagon at each joint
    polys = []
    for a, b in zip(pts, pts[1:]):
        dx, dz = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dz) or 1; px, pz = -dz / L * w, dx / L * w
        polys.append([(round(a[0] + px, 2), round(a[1] + pz, 2)), (round(b[0] + px, 2), round(b[1] + pz, 2)), (round(b[0] - px, 2), round(b[1] - pz, 2)), (round(a[0] - px, 2), round(a[1] - pz, 2))])
    for p in pts[1:-1]:
        polys.append([(round(p[0] + math.cos(k * math.pi / 4) * w, 2), round(p[1] + math.sin(k * math.pi / 4) * w, 2)) for k in range(8)])
    return polys

polys = {'green': [], 'fringe': [], 'tee': [], 'bunker': [], 'fairway': [], 'path': [], 'water': [], 'road': []}
buildings, line = [], None
ROAD_W = {'primary': 9, 'secondary': 8, 'tertiary': 7, 'residential': 6, 'unclassified': 6, 'service': 3.5, 'pedestrian': 4}
for t, nds in ways:
    pts = [loc(nodes[i]) for i in nds]
    if not pts or not any(near(p, 30) for p in pts): continue
    if 'building' in t and len(pts) > 3:
        h = None
        try:
            if 'height' in t: h = float(t['height'].split()[0])
            elif 'building:levels' in t: h = float(t['building:levels']) * 3.4 + 1
        except ValueError: h = None
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
        if h is None: h = random.Random(nds[0]).uniform(4.6, 6.2) if area < 180 else random.Random(nds[0]).uniform(6.5, 8.5)
        base = min(elev_m(*nodes[i]) for i in nds) / .9144 - BASE
        buildings.append({'p': pts, 'base': round(base, 2), 'top': round(base + h / .9144, 2)})
    elif t.get('name') == street and t.get('highway'):
        polys['fairway'] += buffer_line(pts, FWH)
    elif t.get('highway') in ROAD_W:
        polys['road'] += buffer_line(pts, ROAD_W[t['highway']] / .9144 / 2 + .5)
    elif t.get('waterway') in ('stream', 'river', 'canal'):
        polys['water'] += buffer_line(pts, 5 if t['waterway'] == 'stream' else 9)

# green: round, as big as the buildings allow (radius 8-14 yd), slightly longer along the street
def clear(p): return min((min(seg_dist(p, a, b) for a, b in zip(bd['p'], bd['p'][1:] + bd['p'][:1])) for bd in buildings if not pip(bd['p'], *p)), default=99)
gr = max(8, min(14, clear(green) - 2.5))
polys['green'].append([(round(green[0] + math.cos(k * math.pi / 16) * gr, 2), round(green[1] + math.sin(k * math.pi / 16) * gr * 1.15, 2)) for k in range(32)])
for sx, sz in ((-1, -.6), (1, .7)):   # a pot bunker on either side if there is room
    c = (green[0] + sx * (gr + 4), green[1] + sz * gr)
    if clear(c) > 5 and not any(pip(bd['p'], *c) for bd in buildings):
        polys['bunker'].append([(round(c[0] + math.cos(k * math.pi / 8) * 3, 2), round(c[1] + math.sin(k * math.pi / 8) * 2.4, 2)) for k in range(16)])
polys['tee'].append([(-5, -4), (5, -4), (5, 4), (-5, 4)])
line = [(0.0, 0.0), green]

STEP = 2
nx = (B['x1'] - B['x0']) // STEP + 1; nz = (B['z1'] - B['z0']) // STEP + 1
grid = [round((elev_m(*unloc(B['x0'] + i * STEP, B['z0'] + j * STEP)) / .9144 - BASE) * 100) for j in range(nz) for i in range(nx)]
spots = [loc(nodes[i]) for i, t in ntags.items() if t.get('natural') == 'tree' and near(loc(nodes[i]))]
OW, OH = B['x1'] - B['x0'] + 1, B['z1'] - B['z0'] + 1
data = {'ref': int(ref), 'par': int(par), 'title': title, 'city': True, 'dist': {'blue': f'{round(dist)} yd'},
        'source': 'OpenStreetMap contributors (ODbL); terrain: AWS Terrain Tiles (USGS 3DEP and others)',
        'origin': list(T0), 'forward': F, 'box': B, 'tee': [0, 0], 'greenPin': list(green), 'line': line,
        'elev': {'x0': B['x0'], 'z0': B['z0'], 'step': STEP, 'nx': nx, 'nz': nz, 'cy': grid},
        'polys': polys, 'coast': [], 'spots': spots, 'buildings': buildings,
        'ocean': {'w': OW, 'h': OH, 'bits': ''}}
json.dump(data, open(out, 'w'), separators=(',', ':'))
print(f'{title}: par {par}, {round(dist)} yd, green radius {gr:.1f}, {len(buildings)} buildings, {len(polys["fairway"])} fairway pieces, '
      f'{len(polys["road"])} road pieces, {len(polys["water"])} water pieces, {len(spots)} trees, elev {min(grid) / 100:.1f}..{max(grid) / 100:.1f} yd, {os.path.getsize(out) // 1024} KB')
