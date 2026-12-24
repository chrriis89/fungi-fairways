#!/usr/bin/env python3
"""Bake the MakeHuman base body (CC0) into a compact file the game builds golfers from.

usage: build_avatar.py MAKEHUMAN_DATA_DIR OUT_DIR

Writes OUT_DIR/body.bin and OUT_DIR/body.json:
  * body mesh (the skin, without MakeHuman's helper geometry), as triangles
  * shape morphs: a young adult male base plus deltas for female, weight, muscle, height and three
    ethnic face/body shapes, all evaluated at mid-gender so they can be mixed freely
  * the default 163-bone skeleton: bone head/tail positions for the base and for every morph
  * skin weights (4 per vertex) and region masks used to paint lips and brows and to cut clothes and hair
  * the high-poly eyes, fitted to the base mesh the MakeHuman way (3 base vertices + offset)
Positions are metres, y up, the body facing +z, feet on y = 0.
"""
import json, os, struct, sys, math
import numpy as np

D, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)

# ---------- base mesh ----------
V, F, G = [], [], []   # F: (group, [vertex indices])
grp = None
for ln in open(f'{D}/3dobjs/base.obj'):
    if ln.startswith('v '): V.append([float(x) for x in ln.split()[1:4]])
    elif ln.startswith('g '): grp = ln.split()[1]
    elif ln.startswith('f '): F.append((grp, [int(t.split('/')[0]) - 1 for t in ln.split()[1:]]))
V = np.array(V)
NV = len(V)

def target(path):
    d = np.zeros((NV, 3))
    for ln in open(path):
        if ln[0] in '#\n': continue
        p = ln.split()
        d[int(p[0])] = [float(p[1]), float(p[2]), float(p[3])]
    return d

T = f'{D}/targets/macrodetails'
U = lambda g, m, w: target(f'{T}/universal-{g}-young-{m}muscle-{w}weight.target')
HGT = lambda g, h: target(f'{T}/height/{g}-young-averagemuscle-averageweight-{h}height.target')
ETH = lambda e, g: target(f'{T}/{e}-{g}-young.target')

def avg(f): return (f('male') + f('female')) / 2
base_m = U('male', 'average', 'average') + sum(ETH(e, 'male') for e in ('african', 'asian', 'caucasian')) / 3
base_f = U('female', 'average', 'average') + sum(ETH(e, 'female') for e in ('african', 'asian', 'caucasian')) / 3
eth_mix = avg(lambda g: sum(ETH(e, g) for e in ('african', 'asian', 'caucasian')) / 3)
morphs = {
    'female': base_f - base_m,
    'heavy': avg(lambda g: U(g, 'average', 'max') - U(g, 'average', 'average')),
    'thin': avg(lambda g: U(g, 'average', 'min') - U(g, 'average', 'average')),
    'muscle': avg(lambda g: U(g, 'max', 'average') - U(g, 'average', 'average')),
    'soft': avg(lambda g: U(g, 'min', 'average') - U(g, 'average', 'average')),
    'tall': avg(lambda g: HGT(g, 'max')),
    'short': avg(lambda g: HGT(g, 'min')),
    'african': avg(lambda g: ETH('african', g)) - eth_mix,
    'asian': avg(lambda g: ETH('asian', g)) - eth_mix,
    'caucasian': avg(lambda g: ETH('caucasian', g)) - eth_mix,
}
BASE = V + base_m

# ---------- which vertices and faces to keep ----------
body_faces = [f for g, f in F if g == 'body']
lash_faces = [f for g, f in F if g and 'eyelashes' in g]
keep = sorted({i for f in body_faces + lash_faces for i in f})
remap = {v: k for k, v in enumerate(keep)}
NK = len(keep)
def tris(faces):
    out = []
    for f in faces:
        f = [remap[i] for i in f]
        out += [f[0], f[1], f[2]] + ([f[0], f[2], f[3]] if len(f) == 4 else [])
    return out
body_tris, lash_tris = tris(body_faces), tris(lash_faces)

# ---------- skeleton ----------
sk = json.load(open(f'{D}/rigs/default.mhskel'))
J = {k: np.array(v) for k, v in sk['joints'].items()}
bones = sk['bones']
order, seen = [], set()
def visit(b):
    if b in seen: return
    p = bones[b]['parent']
    if p: visit(p)
    seen.add(b); order.append(b)
for b in sorted(bones): visit(b)
bidx = {b: i for i, b in enumerate(order)}
def joints(P):   # head and tail of every bone for vertex positions P
    out = []
    for b in order:
        out += list(P[J[bones[b]['head']]].mean(0)) + list(P[J[bones[b]['tail']]].mean(0))
    return np.array(out)

# ---------- skin weights ----------
W = json.load(open(f'{D}/rigs/default_weights.mhw'))['weights']
per = [[] for _ in range(NV)]
for b, lst in W.items():
    for v, w in lst: per[v].append((w, bidx[b]))
skin_i = np.zeros((NK, 4), np.uint8); skin_w = np.zeros((NK, 4), np.uint8)
for k, v in enumerate(keep):
    top = sorted(per[v], reverse=True)[:4] or [(1.0, bidx['spine01'])]
    s = sum(w for w, _ in top)
    q = [round(w / s * 255) for w, _ in top]; q[0] += 255 - sum(q)
    for j, (w, b) in enumerate(top): skin_i[k, j] = b; skin_w[k, j] = q[j]

# ---------- region masks (0-255 per kept vertex) ----------
def tmask(names, folder):
    m = np.zeros(NV)
    for n in names: m = np.maximum(m, np.linalg.norm(target(f'{D}/targets/{folder}/{n}.target'), axis=1))
    return m / (m.max() or 1)
lips = tmask(['mouth-lowerlip-volume-incr', 'mouth-upperlip-volume-incr'], 'mouth')
brows = tmask(['eyebrows-trans-up', 'eyebrows-angle-up'], 'eyebrows')
def boneW(prefixes):
    m = np.zeros(NV)
    for b, lst in W.items():
        if any(b.startswith(p) for p in prefixes):
            for v, w in lst: m[v] += w
    return np.clip(m, 0, 1)
head_w = boneW(['head', 'jaw', 'eye', 'levator', 'oris', 'orbicularis', 'risorius', 'temporalis', 'special0', 'tongue', 'muscle'])
neck_w = boneW(['neck'])
P = BASE
y = P[:, 1]
# scalp: head-weighted vertices above the brow line, not the face or ears' front
brow_y = P[np.argmax(brows), 1]
face_front = (P[:, 2] > P[:, 2][head_w > .9].max() - 0.9) & (y < brow_y + 0.55)
scalp = (head_w > .5) & (y > brow_y - 0.25) & ~face_front
scalp |= (head_w > .5) & (y > brow_y + 0.45)
ears = tmask(['l-ear-scale-incr', 'r-ear-scale-incr', 'l-ear-lobe-incr', 'r-ear-lobe-incr'], 'ears')
masks = {k: (np.clip(v, 0, 1) * 255).astype(np.uint8)[keep] for k, v in {'lips': lips, 'brows': brows, 'head': head_w, 'scalp': scalp.astype(float), 'neck': neck_w, 'ears': ears}.items()}

# garment regions from skin weights (per kept vertex, 0-255)
def region(prefixes): return (boneW(prefixes) * 255).astype(np.uint8)[keep]
for k, pre in {'torso': ['spine', 'breast', 'clavicle', 'pectoral', 'shoulder', 'root', 'pelvis'], 'upperarm': ['upperarm', 'shoulder'],
               'lowerarm': ['lowerarm'], 'hand': ['wrist', 'metacarpal', 'finger'], 'upperleg': ['upperleg'], 'lowerleg': ['lowerleg'],
               'foot': ['foot', 'toe'], 'pelvis': ['pelvis', 'root']}.items():
    masks['r_' + k] = region(pre)

# ---------- eyes, fitted to the base mesh ----------
def proxy(folder, name):
    obj_v, obj_t, obj_f = [], [], []
    for ln in open(f'{D}/{folder}/{name}.obj'):
        if ln.startswith('v '): obj_v.append([float(x) for x in ln.split()[1:4]])
        elif ln.startswith('vt '): obj_t.append([float(x) for x in ln.split()[1:3]])
        elif ln.startswith('f '): obj_f.append([[int(x) - 1 for x in t.split('/')[:2]] for t in ln.split()[1:]])
    refs, scale, mode = [], {}, None
    for ln in open(f'{D}/{folder}/{name}.mhclo'):
        p = ln.split()
        if not p or p[0] == '#': continue
        if p[0] in ('x_scale', 'y_scale', 'z_scale'): scale[p[0][0]] = (int(p[1]), int(p[2]), float(p[3]))
        elif p[0] == 'verts': mode = 'v'
        elif mode == 'v' and len(p) == 9: refs.append([int(p[0]), int(p[1]), int(p[2])] + [float(x) for x in p[3:]])
        elif mode == 'v' and len(p) == 1 and p[0].isdigit(): refs.append([int(p[0]), int(p[0]), int(p[0]), 1, 0, 0, 0, 0, 0])
        elif mode == 'v' and not p[0][0].isdigit(): mode = None
    # split vertices on uv seams
    verts, uv, idx, key = [], [], [], {}
    for f in obj_f:
        c = []
        for vi, ti in f:
            if (vi, ti) not in key: key[(vi, ti)] = len(verts); verts.append(vi); uv += obj_t[ti]
            c.append(key[(vi, ti)])
        idx += [c[0], c[1], c[2]] + ([c[0], c[2], c[3]] if len(c) == 4 else [])
    return {'refs': [refs[v] for v in verts], 'uv': uv, 'idx': idx, 'scale': scale}
eyes = proxy('eyes', 'high-poly/high-poly')
# eye refs point at base-mesh vertex numbers; keep them as they are, the game evaluates them on the full joint set below
eye_vs = sorted({r[i] for r in eyes['refs'] for i in range(3)} | {v for s in eyes['scale'].values() for v in s[:2]})

# ---------- write ----------
S = 0.1   # MakeHuman units are decimetres
floor = BASE[keep][:, 1].min()
def place(P, delta=False): return ((P[:, [0, 1, 2]] - ([0, 0, 0] if delta else [0, floor, 0])) * S)
blobs, meta = [], {'morphs': list(morphs), 'bones': [{'name': b, 'parent': bidx[bones[b]['parent']] if bones[b]['parent'] else -1} for b in order]}
off = 0
def add(name, arr, dtype):
    global off
    a = np.ascontiguousarray(arr, dtype=dtype).tobytes()
    pad = (-len(a)) % 4
    meta.setdefault('buf', {})[name] = [off, len(a), np.dtype(dtype).name]
    blobs.append(a + b'\0' * pad); off += len(a) + pad
Q = 1e-4   # positions quantised to 0.1 mm
add('base', np.round(place(BASE[keep]) / Q).reshape(-1), np.int16)
for k, d in morphs.items(): add('m_' + k, np.round(place(d[keep], True) / Q).reshape(-1), np.int16)
add('tris', body_tris, np.uint16); add('lash', lash_tris, np.uint16)
add('skinI', skin_i.reshape(-1), np.uint8); add('skinW', skin_w.reshape(-1), np.uint8)
for k, m in masks.items(): add('k_' + k, m, np.uint8)
# extra vertices the eyes hang from (may include helper vertices), with their morphs
add('eyeBase', place(BASE[eye_vs]).reshape(-1), np.float32)
for k, d in morphs.items(): add('eyeM_' + k, place(d[eye_vs], True).reshape(-1), np.float32)
ev = {v: i for i, v in enumerate(eye_vs)}
meta['eyes'] = {'refs': [[ev[r[0]], ev[r[1]], ev[r[2]]] + r[3:] for r in eyes['refs']], 'uv': eyes['uv'], 'idx': eyes['idx'],
                'scale': {k: [ev[a], ev[b], s] for k, (a, b, s) in eyes['scale'].items()}}
meta['joints'] = {'base': list(np.round(joints(BASE) - np.tile([0, floor, 0], len(order) * 2), 5) * S)}
for k, d in morphs.items(): meta['joints'][k] = list(np.round(joints(d), 5) * S)
meta['joints'] = {k: [round(float(x), 5) for x in v] for k, v in meta['joints'].items()}
meta['count'] = NK; meta['Q'] = Q
open(f'{OUT}/body.bin', 'wb').write(b''.join(blobs))
json.dump(meta, open(f'{OUT}/body.json', 'w'), separators=(',', ':'))
print('verts', NK, 'tris', len(body_tris) // 3, 'lash tris', len(lash_tris) // 3, 'bones', len(order), 'bin', off, 'bytes',
      'height m', round(float((BASE[keep][:, 1].max() - floor) * S), 3))
