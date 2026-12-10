#!/usr/bin/env python3
"""Correct a map-built hole with features traced from a satellite screenshot (e.g. a golf GPS app).

Usage: apply_overlay.py tools/overlays/NAME.json

The overlay gives two calibration points in screenshot pixels (the tee and the green pin), and
polygons (or {"ellipse": [cx, cy, rx, ry]}) in the same pixels:
  fairway  replaces the hole's own fairway (other holes' fairways stay)
  trees    tree clusters: deep ground filled with mushrooms (e.g. an island in a fairway)
  rough    first cut; with an overlay, everything else that isn't fairway/tee/green is woods
  woods    true: fill the woods with mushrooms
"""
import sys, json, math, random

ov = json.load(open(sys.argv[1])); M = json.load(open(ov['hole']))
(p0, p1), (l0, l1) = ov['calib']['photo'], (M['tee'], M['greenPin'])
# similarity transform photo px -> local yards from the two calibration points
pv, lv = complex(p1[0] - p0[0], p1[1] - p0[1]), complex(l1[0] - l0[0], l1[1] - l0[1])
k = lv / pv
def loc(p):
    q = complex(p[0] - p0[0], p[1] - p0[1]) * k + complex(*l0)
    return [round(q.real, 2), round(q.imag, 2)]
def shape(s):
    if isinstance(s, dict):
        cx, cy, rx, ry = s['ellipse']
        return [loc((cx + rx * math.cos(a * math.pi / 18), cy + ry * math.sin(a * math.pi / 18))) for a in range(36)]
    return [loc(p) for p in s]
def pip(poly, x, z):
    inside = False
    for i in range(len(poly)):
        (xi, zi), (xj, zj) = poly[i], poly[i - 1]
        if (zi > z) != (zj > z) and x < (xj - xi) * (z - zi) / (zj - zi) + xi: inside = not inside
    return inside
P = M['polys']
line = M['line']
own = lambda poly: any(pip(poly, x, z) for x, z in line[1:-1]) or any(pip(poly, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(line, line[1:]))
P['fairway'] = [f for f in P['fairway'] if not own(f)] + [shape(s) for s in ov.get('fairway', [])]
P['trees'] = [shape(s) for s in ov.get('trees', [])]
P['rough'] = [shape(s) for s in ov.get('rough', [])]
M['roughPolys'] = True
if ov.get('woods'):
    B = M['box']; rnd = random.Random(7); spots = []
    play = lambda x, z, m: any(pip(q, x + dx, z + dz) for kind in ('fairway', 'rough', 'green', 'tee', 'bunker', 'water') for q in P[kind] for dx, dz in ((0, 0), (m, 0), (-m, 0), (0, m), (0, -m)))
    for x in range(B['x0'] + 4, B['x1'] - 3, 10):
        for z in range(B['z0'] + 4, B['z1'] - 3, 10):
            X, Z = x + rnd.uniform(-3.5, 3.5), z + rnd.uniform(-3.5, 3.5)
            if math.hypot(X, Z) > 14 and not play(X, Z, 5): spots.append([round(X, 1), round(Z, 1)])
    for t in P['trees']:   # pack the tree clusters
        xs, zs = [p[0] for p in t], [p[1] for p in t]
        for _ in range(400):
            X, Z = rnd.uniform(min(xs), max(xs)), rnd.uniform(min(zs), max(zs))
            if pip(t, X, Z) and all(math.hypot(X - a, Z - b) > 5.5 for a, b in spots): spots.append([round(X, 1), round(Z, 1)])
    M['spots'] = spots
M['overlay'] = ov.get('source', '')
json.dump(M, open(ov['hole'], 'w'), separators=(',', ':'))
print('fairway', len(P['fairway']), 'rough', len(P['rough']), 'trees', len(P['trees']), 'spots', len(M.get('spots', [])),
      'fairway pts', [shape(s)[0] for s in ov.get('fairway', [])], 'tree centre', [loc(s['ellipse'][:2]) for s in ov.get('trees', []) if isinstance(s, dict)])
