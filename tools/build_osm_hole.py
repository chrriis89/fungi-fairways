#!/usr/bin/env python3
"""Build a playable hole for Fungi Fairways from OpenStreetMap golf data and terrain tiles.

Usage: build_osm_hole.py MAP.osm TILE_DIR HOLE_REF TEE_LAT TEE_LON GREEN_LAT GREEN_LON OUT.json [NAME]

MAP.osm   OpenStreetMap XML for the area (api.openstreetmap.org/api/0.6/map?bbox=...)
TILE_DIR  Terrarium elevation tiles at zoom 15 named 15_X_Y.png (elevation-tiles-prod, AWS Terrain Tiles)
The hole is rotated so the tee faces -z, in yards, with the back tee at the origin.
"""
import sys, math, json, os, xml.etree.ElementTree as ET
from PIL import Image

osm, tiledir, ref, tlat, tlon, glat, glon, out = sys.argv[1:9]
name = sys.argv[9] if len(sys.argv) > 9 else ''
T0 = (float(tlat), float(tlon)); G0 = (float(glat), float(glon))
Z = 15
cl = math.cos(math.radians(T0[0]))
def raw(lat, lon): return ((lon - T0[1]) * 111320 * cl / .9144, -(lat - T0[0]) * 110574 / .9144)
gx, gz = raw(*G0); d = math.hypot(gx, gz); F = (gx / d, gz / d); R = (-F[1], F[0])
def loc(lat, lon):
    x, z = raw(lat, lon); return (round(x * R[0] + z * R[1], 2), round(-(x * F[0] + z * F[1]), 2))
def unloc(lx, lz):   # local yards -> lat, lon
    x = lx * R[0] - lz * F[0]; z = lx * R[1] - lz * F[1]
    return (T0[0] - z * .9144 / 110574, T0[1] + x * .9144 / (111320 * cl))

BOX = {'x0': -130, 'x1': 130, 'z0': -230, 'z1': 60}   # yards around the hole
root = ET.parse(osm).getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.iter('node')}
polys = {'green': [], 'fringe': [], 'tee': [], 'bunker': [], 'fairway': [], 'path': []}
coast = []
inbox = lambda p: BOX['x0'] - 20 < p[0] < BOX['x1'] + 20 and BOX['z0'] - 20 < p[1] < BOX['z1'] + 20
greenId = None
for w in root.iter('way'):
    t = {k.get('k'): k.get('v') for k in w.iter('tag')}
    pts = [loc(*nodes[nd.get('ref')]) for nd in w.iter('nd') if nd.get('ref') in nodes]
    if not pts or not any(inbox(p) for p in pts): continue
    g = t.get('golf')
    if t.get('natural') == 'coastline': coast.append(pts); continue
    if g == 'green': polys['green'].append(pts)
    elif g == 'tee': polys['tee'].append(pts)
    elif g == 'bunker': polys['bunker'].append(pts)
    elif g == 'fairway': polys['fairway'].append(pts)
    elif g == 'cartpath': polys['path'].append(pts)
    elif not t and len(pts) > 8 and pts[0] == pts[-1]: polys['fringe'].append(pts)   # untagged ring around a green (collar)

# terrain: Terrarium tiles, elevation = R*256 + G + B/256 - 32768 metres
tiles = {}
def px(lat, lon):
    n = 2 ** Z; x = (lon + 180) / 360 * n; y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x * 256, y * 256
def elev(lat, lon):
    X, Y = px(lat, lon); X -= .5; Y -= .5
    ix, iy = int(math.floor(X)), int(math.floor(Y)); fx, fy = X - ix, Y - iy
    def at(i, j):
        tx, ty = i // 256, j // 256
        if (tx, ty) not in tiles:
            tiles[(tx, ty)] = Image.open(os.path.join(tiledir, f'{Z}_{tx}_{ty}.png')).convert('RGB').load()
        r, g, b = tiles[(tx, ty)][i % 256, j % 256]
        return r * 256 + g + b / 256 - 32768
    return (at(ix, iy) * (1 - fx) + at(ix + 1, iy) * fx) * (1 - fy) + (at(ix, iy + 1) * (1 - fx) + at(ix + 1, iy + 1) * fx) * fy
STEP = 2
nx = int((BOX['x1'] - BOX['x0']) / STEP) + 1; nz = int((BOX['z1'] - BOX['z0']) / STEP) + 1
grid = []
for j in range(nz):
    for i in range(nx):
        lat, lon = unloc(BOX['x0'] + i * STEP, BOX['z0'] + j * STEP)
        grid.append(round(elev(lat, lon) / .9144 * 100))   # centi-yards above sea level
# ocean: flood fill from a corner of the box that is open sea, with the coastline as the barrier (1-yard cells)
from PIL import ImageDraw
OW, OH = BOX['x1'] - BOX['x0'] + 1, BOX['z1'] - BOX['z0'] + 1
bar = Image.new('L', (OW, OH), 0); dr = ImageDraw.Draw(bar)
for c in coast: dr.line([(x - BOX['x0'], z - BOX['z0']) for x, z in c], fill=255, width=2)
seed = sys.argv[10] if len(sys.argv) > 10 else 'x1z0'
sx = OW - 1 if 'x1' in seed else 0; sz = 0 if 'z0' in seed else OH - 1
ImageDraw.floodfill(bar, (sx, sz), 128)
B = bar.load(); ocean = [[B[i, j] == 128 for i in range(OW)] for j in range(OH)]
for j in range(OH):   # the barrier line itself counts as ocean where it touches flooded cells
    for i in range(OW):
        if B[i, j] == 255 and any(0 <= i + a < OW and 0 <= j + b < OH and B[i + a, j + b] == 128 for a in (-1, 0, 1) for b in (-1, 0, 1)): ocean[j][i] = True
bits = bytearray((OW * OH + 7) // 8)
for j in range(OH):
    for i in range(OW):
        if ocean[j][i]: k = j * OW + i; bits[k >> 3] |= 1 << (k & 7)
import base64
# sea floor: ground inside the ocean drops below sea level, deeper away from shore
for j in range(nz):
    for i in range(nx):
        X, Zz = i * STEP, j * STEP
        if ocean[min(OH - 1, Zz)][min(OW - 1, X)]:
            dmin = 99
            for a in range(-6, 7):
                for b in range(-6, 7):
                    ii, jj = X + a * 2, Zz + b * 2
                    if 0 <= ii < OW and 0 <= jj < OH and not ocean[jj][ii]: dmin = min(dmin, math.hypot(a * 2, b * 2))
            grid[j * nx + i] = round(min(grid[j * nx + i] / 100, -0.8 - min(dmin, 12) * .25) * 100)
tee = loc(*T0); green = loc(*G0)
data = {'name': name, 'ref': ref, 'source': 'OpenStreetMap contributors (ODbL); terrain: AWS Terrain Tiles (USGS 3DEP and others)',
        'origin': [T0[0], T0[1]], 'forward': F, 'box': BOX, 'tee': tee, 'greenPin': green,
        'elev': {'x0': BOX['x0'], 'z0': BOX['z0'], 'step': STEP, 'nx': nx, 'nz': nz, 'cy': grid},
        'polys': polys, 'coast': coast, 'ocean': {'w': OW, 'h': OH, 'bits': base64.b64encode(bytes(bits)).decode()}}
json.dump(data, open(out, 'w'), separators=(',', ':'))
print('wrote', out, 'green at', green, 'polys', {k: len(v) for k, v in polys.items()}, 'coast ways', len(coast),
      'elev range yd', min(grid) / 100, max(grid) / 100, 'tee elev', grid[(int((0 - BOX['z0']) / STEP)) * nx + int((0 - BOX['x0']) / STEP)] / 100)
