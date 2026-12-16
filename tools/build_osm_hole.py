#!/usr/bin/env python3
"""Build playable holes for Fungi Fairways from OpenStreetMap golf data and terrain tiles.

Usage:
  build_osm_hole.py [--course NAME] [--pars P1,P2,..] [--yards Y1,Y2,..] MAP.osm TILE_DIR OUT_DIR REF [REF ...]

--course  only use hole lines inside the leisure=golf_course area with this name (for maps that
          hold several courses); without it a hole line needs dist:blue to be picked
--inland  no ocean: every mapped lake stays a water hazard, even near sea level (e.g. Portland)
--pars, --yards  scorecard values for holes 1..18 when the map lines don't carry par / dist tags

MAP.osm   OpenStreetMap XML covering the course (api.openstreetmap.org/api/0.6/map?bbox=...)
TILE_DIR  cache for Terrarium elevation tiles (zoom 15); missing tiles are downloaded from
          elevation-tiles-prod.s3.amazonaws.com (AWS Terrain Tiles)
REF       hole numbers to build, e.g. 1 2 3; each needs an OSM golf=hole line (tee -> green)

Each hole is written to OUT_DIR/holeREF.json in yards, rotated so the tee faces -z with the
start of the hole line (the tee) at the origin and the end of the line (the green) straight ahead.
"""
import sys, math, json, os, base64, subprocess, xml.etree.ElementTree as ET
from PIL import Image, ImageDraw

args = sys.argv[1:]; opts = {}
while args and args[0].startswith('--'):
    if args[0] == '--inland': opts['inland'] = True; args = args[1:]
    else: opts[args[0][2:]] = args[1]; args = args[2:]
osm, tiledir, outdir, refs = args[0], args[1], args[2], args[3:]
PARS = [int(v) for v in opts['pars'].split(',')] if 'pars' in opts else None
YARDS = opts['yards'].split(',') if 'yards' in opts else None
Z = 15
os.makedirs(tiledir, exist_ok=True); os.makedirs(outdir, exist_ok=True)

root = ET.parse(osm).getroot()
nodes, ntags = {}, {}
for n in root.iter('node'):
    nodes[n.get('id')] = (float(n.get('lat')), float(n.get('lon')))
    t = {k.get('k'): k.get('v') for k in n.iter('tag')}
    if t: ntags[n.get('id')] = t
ways = {}
for w in root.iter('way'):
    ways[w.get('id')] = ({k.get('k'): k.get('v') for k in w.iter('tag')}, [nd.get('ref') for nd in w.iter('nd') if nd.get('ref') in nodes])

def join_rings(segs):   # join multipolygon member ways end to end into closed rings
    segs = [s[:] for s in segs if len(s) > 1]; rings = []
    while segs:
        ring = segs.pop(0)
        changed = True
        while ring[0] != ring[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == ring[-1]: ring += s[1:]
                elif s[-1] == ring[-1]: ring += s[-2::-1]
                elif s[-1] == ring[0]: ring = s[:-1] + ring
                elif s[0] == ring[0]: ring = s[::-1][:-1] + ring
                else: continue
                segs.pop(i); changed = True; break
        rings.append(ring)
    return rings

# golf areas from plain ways and from multipolygon relations (outer rings)
KIND = {'green': 'green', 'tee': 'tee', 'bunker': 'bunker', 'fairway': 'fairway', 'cartpath': 'path', 'path': 'path',
        'water_hazard': 'water', 'lateral_water_hazard': 'water'}
areas = []          # (kind, [node ids])
rel_members = set()
for rel in root.iter('relation'):
    t = {k.get('k'): k.get('v') for k in rel.iter('tag')}
    outers = [m.get('ref') for m in rel.iter('member') if m.get('type') == 'way' and m.get('role') in ('outer', '')]
    for m in rel.iter('member'):
        if m.get('type') == 'way': rel_members.add(m.get('ref'))
    kinds = [KIND[g] for g in (t.get('golf') or '').split(';') if g in KIND]
    if not kinds and t.get('natural') == 'water': kinds = ['water']
    if kinds:
        for ring in join_rings([ways[w][1] for w in outers if w in ways]): areas.append((kinds[0], ring))
for wid, (t, nds) in ways.items():
    k = KIND.get(t.get('golf')) or ('water' if t.get('natural') == 'water' else None)
    if k: areas.append((k, nds))
untagged_rings = [nds for wid, (t, nds) in ways.items() if not t and wid not in rel_members and len(nds) > 8 and nds[0] == nds[-1]]
coast = [] if opts.get('inland') else [nds for t, nds in ways.values() if t.get('natural') == 'coastline']
trees = [nodes[i] for i, t in ntags.items() if t.get('natural') == 'tree']
woods = [nds for t, nds in ways.values() if t.get('natural') == 'wood' or t.get('landuse') == 'forest']

def tile_pixels(tx, ty):
    f = os.path.join(tiledir, f'{Z}_{tx}_{ty}.png')
    if not os.path.exists(f):
        subprocess.run(['curl', '-s', '--fail', '--max-time', '60', '-o', f, f'https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{Z}/{tx}/{ty}.png'], check=True)
    return Image.open(f).convert('RGB').load()
tiles = {}
def elev_m(lat, lon):
    n = 2 ** Z; X = (lon + 180) / 360 * n * 256 - .5; Y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * 256 - .5
    ix, iy = int(math.floor(X)), int(math.floor(Y)); fx, fy = X - ix, Y - iy
    def at(i, j):
        key = (i // 256, j // 256)
        if key not in tiles: tiles[key] = tile_pixels(*key)
        r, g, b = tiles[key][i % 256, j % 256]
        return r * 256 + g + b / 256 - 32768
    return (at(ix, iy) * (1 - fx) + at(ix + 1, iy) * fx) * (1 - fy) + (at(ix, iy + 1) * (1 - fx) + at(ix + 1, iy + 1) * fx) * fy

def pip(poly, x, z):
    inside = False
    for i in range(len(poly)):
        (xi, zi), (xj, zj) = poly[i], poly[i - 1]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi) + xi: inside = not inside
    return inside

course_rings = []   # outline of the named course, as (lat, lon) rings
if 'course' in opts:
    for rel in root.iter('relation'):
        t = {k.get('k'): k.get('v') for k in rel.iter('tag')}
        if t.get('leisure') == 'golf_course' and t.get('name') == opts['course']:
            outers = [m.get('ref') for m in rel.iter('member') if m.get('type') == 'way' and m.get('role') in ('outer', '')]
            course_rings += [[nodes[i] for i in r] for r in join_rings([ways[w][1] for w in outers if w in ways])]
    for t, nds in ways.values():
        if t.get('leisure') == 'golf_course' and t.get('name') == opts['course']: course_rings.append([nodes[i] for i in nds])
    if not course_rings: raise SystemExit(f"no golf course named {opts['course']}")
def in_course(nds):
    lat, lon = nodes[nds[len(nds) // 2]]
    return any(pip(r, lat, lon) for r in course_rings)

def build(ref):
    hole = [(t, nds) for t, nds in ways.values() if t.get('golf') == 'hole' and t.get('ref') == ref and (in_course(nds) if course_rings else 'dist:blue' in t)]
    if not hole: raise SystemExit(f'no golf=hole line with ref {ref}')
    htags, hnds = hole[0]
    T0, G0 = nodes[hnds[0]], nodes[hnds[-1]]
    cl = math.cos(math.radians(T0[0]))
    raw = lambda lat, lon: ((lon - T0[1]) * 111320 * cl / .9144, -(lat - T0[0]) * 110574 / .9144)
    gx, gz = raw(*G0); d = math.hypot(gx, gz); F = (gx / d, gz / d); R = (-F[1], F[0])
    def loc(p):
        x, z = raw(*p); return (round(x * R[0] + z * R[1], 2), round(-(x * F[0] + z * F[1]), 2))
    def unloc(lx, lz):
        x = lx * R[0] - lz * F[0]; z = lx * R[1] - lz * F[1]
        return (T0[0] - z * .9144 / 110574, T0[1] + x * .9144 / (111320 * cl))
    line = [loc(nodes[i]) for i in hnds]
    B = {'x0': math.floor(min(p[0] for p in line) - 75), 'x1': math.ceil(max(p[0] for p in line) + 75),
         'z0': math.floor(min(p[1] for p in line) - 55), 'z1': 45}
    near = lambda p, m=20: B['x0'] - m < p[0] < B['x1'] + m and B['z0'] - m < p[1] < B['z1'] + m
    polys = {'green': [], 'fringe': [], 'tee': [], 'bunker': [], 'fairway': [], 'path': [], 'water': []}
    for kind, nds in areas:
        pts = [loc(nodes[i]) for i in nds]
        if pts and any(near(p) for p in pts): polys[kind].append(pts)
    for nds in untagged_rings:   # an untagged ring around a green is its collar (fringe)
        pts = [loc(nodes[i]) for i in nds]
        if any(near(p) for p in pts) and any(pip(pts, sum(x for x, _ in g) / len(g), sum(z for _, z in g) / len(g)) for g in polys['green']):
            polys['fringe'].append(pts)
    # elevation, 2-yard grid, centi-yards above sea level
    STEP = 2
    nx = (B['x1'] - B['x0']) // STEP + 1; nz = (B['z1'] - B['z0']) // STEP + 1
    grid = [round(elev_m(*unloc(B['x0'] + i * STEP, B['z0'] + j * STEP)) / .9144 * 100) for j in range(nz) for i in range(nx)]
    # ocean: flood fill from the sea side of every coastline segment (OSM coastlines keep land on their left)
    OW, OH = B['x1'] - B['x0'] + 1, B['z1'] - B['z0'] + 1
    bar = Image.new('L', (OW, OH), 0); dr = ImageDraw.Draw(bar)
    coast_local = []
    for nds in coast:
        pts = [loc(nodes[i]) for i in nds]
        if any(near(p, 400) for p in pts):
            coast_local.append(pts); dr.line([(x - B['x0'], z - B['z0']) for x, z in pts], fill=255, width=2)
    for nds in coast:
        for a, b in zip(nds, nds[1:]):
            (la, oa), (lb, ob) = nodes[a], nodes[b]
            de, dn = (ob - oa) * 111320 * cl, (lb - la) * 110574; L = math.hypot(de, dn) or 1
            se, sn = dn / L * 3.5, -de / L * 3.5   # 3.5 m to the right of the direction of travel = sea
            p = loc(((la + lb) / 2 + sn / 110574, (oa + ob) / 2 + se / (111320 * cl)))
            i, j = round(p[0] - B['x0']), round(p[1] - B['z0'])
            if 0 <= i < OW and 0 <= j < OH and bar.getpixel((i, j)) == 0: ImageDraw.floodfill(bar, (i, j), 128)
    # mapped water at sea level (bays, coves) is part of the ocean; anything higher stays a water hazard
    keep = []
    for pts in polys['water']:
        hs = [grid[j * nx + i] / 100 for j in range(0, nz, 3) for i in range(0, nx, 3) if pip(pts, B['x0'] + i * STEP, B['z0'] + j * STEP)]
        if not hs: continue   # entirely outside this hole's area
        if not opts.get('inland') and sorted(hs)[len(hs) // 2] < 3: dr.polygon([(x - B['x0'], z - B['z0']) for x, z in pts], fill=128)
        else: keep.append(pts)
    polys['water'] = keep
    Bp = bar.load()
    ocean = [[Bp[i, j] == 128 or (Bp[i, j] == 255 and any(0 <= i + a < OW and 0 <= j + b < OH and Bp[i + a, j + b] == 128 for a in (-1, 0, 1) for b in (-1, 0, 1))) for i in range(OW)] for j in range(OH)]
    bits = bytearray((OW * OH + 7) // 8)
    for j in range(OH):
        for i in range(OW):
            if ocean[j][i]: k = j * OW + i; bits[k >> 3] |= 1 << (k & 7)
    for j in range(nz):   # sea floor drops away from the shore
        for i in range(nx):
            X, Zc = min(OW - 1, i * STEP), min(OH - 1, j * STEP)
            if ocean[Zc][X]:
                dmin = 99
                for a in range(-6, 7):
                    for b in range(-6, 7):
                        ii, jj = X + a * 2, Zc + b * 2
                        if 0 <= ii < OW and 0 <= jj < OH and not ocean[jj][ii]: dmin = min(dmin, math.hypot(a * 2, b * 2))
                grid[j * nx + i] = round(min(grid[j * nx + i] / 100, -.8 - min(dmin, 12) * .25) * 100)
    # mushroom spots: mapped trees and points inside mapped woods
    spots = [loc(t) for t in trees if near(loc(t), 0)]
    import random; rnd = random.Random(int(ref))
    for nds in woods:
        pts = [loc(nodes[i]) for i in nds]
        if not any(near(p, 0) for p in pts): continue
        xs, zs = [p[0] for p in pts], [p[1] for p in pts]
        for _ in range(60):
            x, z = rnd.uniform(min(xs), max(xs)), rnd.uniform(min(zs), max(zs))
            if pip(pts, x, z) and near((x, z), 0): spots.append((round(x, 1), round(z, 1)))
    par = PARS[int(ref) - 1] if PARS else int(htags.get('par', 4))
    dist = {k[5:]: v for k, v in htags.items() if k.startswith('dist:')}
    if YARDS: dist = {'blue': YARDS[int(ref) - 1]}   # the engine shows dist.blue as the hole's length
    data = {'ref': int(ref), 'par': par, 'dist': dist,
            'source': 'OpenStreetMap contributors (ODbL); terrain: AWS Terrain Tiles (USGS 3DEP and others)',
            'origin': list(T0), 'forward': F, 'box': B, 'tee': line[0], 'greenPin': line[-1], 'line': line,
            'elev': {'x0': B['x0'], 'z0': B['z0'], 'step': STEP, 'nx': nx, 'nz': nz, 'cy': grid},
            'polys': polys, 'coast': coast_local, 'spots': spots,
            'ocean': {'w': OW, 'h': OH, 'bits': base64.b64encode(bytes(bits)).decode()}}
    out = os.path.join(outdir, f'hole{ref}.json')
    json.dump(data, open(out, 'w'), separators=(',', ':'))
    nocean = sum(bin(x).count('1') for x in bits)
    print(f'hole {ref}: par {par}, {round(math.dist(line[0], line[-1]))} yd straight, box {OW}x{OH}, polys',
          {k: len(v) for k, v in polys.items()}, f'ocean {100 * nocean // (OW * OH)}%, spots {len(spots)}, {os.path.getsize(out) // 1024} KB')

for r in refs: build(r)
