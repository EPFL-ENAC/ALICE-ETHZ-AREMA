"""Build src/assets/axonometry.glb, an exploded 3D look-alike of src/assets/axonometry.svg.

The SVG is a flat isometric drawing, so the 3D shapes are modelled by hand: each building
element (be1..be22, the classes used in the SVG) gets an enclosing box fitted to its 2D
bounding box in the drawing, which a simple shape (slab, gable roof, stairs...) fills.
Dimensions are guesses: it is a schematic, not building data.

Usage: python3 scripts/axonometry_gltf.py   (numpy only; run from frontend/)
"""

import json
import math
import struct

import numpy as np

# Bounding boxes [xmin, ymin, xmax, ymax] of each be class in the SVG user units,
# from `inkscape src/assets/axonometry.svg --query-all`.
BBOX = {
    'be1': [385, 1468, 855, 1827],  # foundation
    'be2': [385, 1204, 855, 1494],  # ground slab
    'be3': [875, 744, 1077, 1078],  # back wall, insulation (black)
    'be4': [875, 1299, 1080, 1544],  # basement wall
    'be5': [17, 1389, 238, 1572],  # balcony railing
    'be6': [457, 927, 590, 1154],  # interior panel (black)
    'be7': [345, 166, 877, 502],  # roof structure (rafters, purlins)
    'be8': [385, 368, 855, 658],  # ceiling slab (black)
    'be9': [792, 954, 824, 1208],  # post
    'be10': [525, 1170, 669, 1350],  # stairs
    'be11': [347, 0, 873, 333],  # roof covering
    'be12': [953, 708, 1141, 1034],  # back wall, horizontal boarding
    'be13': [108, 1122, 421, 1459],  # front wall with windows
    'be14': [938, 1263, 1142, 1508],  # basement wall
    'be15': [1016, 672, 1204, 998],  # back wall, vertical cladding
    'be16': [0, 997, 299, 1220],  # awning
    'be17': [797, 795, 990, 1123],  # back wall, structure (white)
    'be18': [603, 977, 701, 1197],  # interior door frame
    'be19': [559, 806, 767, 1126],  # interior portal frame
    'be20': [385, 512, 855, 793],  # ceiling lining
    'be21': [385, 1090, 855, 1368],  # floor finish
    'be22': [444, 1112, 542, 1225],  # boiler and heat exchanger
}
DARK = {'be1', 'be2', 'be3', 'be4', 'be6', 'be8', 'be14'}  # drawn black in the SVG

# Isometric projection of world point (a, b, z) in metres; a runs down-right on screen,
# b down-left, z up. X0 is the screen x of the footprint's back corner (a = b = 0).
X0 = 572.0
S = 36.3  # svg units per metre
C, H = S * math.cos(math.pi / 6), S * 0.5


def fit(bbox, y0, **fixed):
    """Solve the box (a0, b0, z0, da, db, dz) whose projection has this bbox, two values fixed."""
    names = ['a0', 'b0', 'z0', 'da', 'db', 'dz']
    #       a0  b0  z0  da  db  dz      projected extreme
    rows = [[C, -C, 0, 0, -C, 0],  # x min: corner (a0, b0+db)
            [C, -C, 0, C, 0, 0],  # x max: corner (a0+da, b0)
            [H, H, -S, 0, 0, -S],  # y min: top of corner (a0, b0)
            [H, H, -S, H, H, 0]]  # y max: bottom of corner (a0+da, b0+db)
    rhs = np.array([bbox[0] - X0, bbox[2] - X0, bbox[1] - y0, bbox[3] - y0], float)
    m = np.array(rows, float)
    free = [i for i, n in enumerate(names) if n not in fixed]
    for i, n in enumerate(names):
        if n in fixed:
            rhs -= m[:, i] * fixed[n]
    sol = np.linalg.solve(m[:, free], rhs)
    out = dict(fixed)
    out.update({names[i]: float(v) for i, v in zip(free, sol)})
    return out


# Screen y of the origin, so that the foundation's bottom sits at z = 0.
b1 = fit(BBOX['be1'], 0, a0=0, b0=0)
Y0 = -b1['z0'] * S


def box(name, **fixed):
    return fit(BBOX[name], Y0, **fixed)


FLOOR = box('be21', a0=0, b0=0)
FLOOR_Z = FLOOR['z0'] + FLOOR['dz']
BOX = {
    'be1': box('be1', a0=0, b0=0),
    'be2': box('be2', a0=0, b0=0),
    'be21': FLOOR,
    'be20': box('be20', a0=0, b0=0),
    'be8': box('be8', a0=0, b0=0),
    'be7': box('be7', a0=-0.4, b0=-0.4),
    'be11': box('be11', a0=-0.4, b0=-0.4),
    # back wall layers, pulled out along -b
    'be17': box('be17', a0=0, db=0.25),
    'be3': box('be3', a0=0, db=0.2),
    'be12': box('be12', a0=0, db=0.05),
    'be15': box('be15', a0=0, db=0.05),
    'be4': box('be4', a0=0, db=0.4),
    'be14': box('be14', a0=0.8, db=0.4),
    # front side, pulled out along +b
    'be13': box('be13', a0=0, db=0.3),
    'be16': box('be16', a0=0, db=1.2),
    'be5': box('be5', a0=1.0, db=1.0),
    # interior, standing on the floor
    'be6': box('be6', z0=FLOOR_Z, da=0.15),
    'be9': box('be9', z0=FLOOR_Z, da=0.25),
    'be10': box('be10', z0=FLOOR_Z, da=1.0),
    'be18': box('be18', z0=FLOOR_Z, db=0.25),
    'be19': box('be19', z0=FLOOR_Z, db=0.3),
    'be22': box('be22', z0=FLOOR_Z, db=0.6),
}
# A gable's highest screen point is its ridge at mid a, not the box corner at a0: the box
# fit misses H * da / 2 of height, i.e. da / 4 in metres.
for name in ('be7', 'be11'):
    BOX[name]['dz'] += BOX[name]['da'] / 4


# --- shapes are lists of solids; a solid is a list of convex polygons of (a, b, z) points ---


def hexa(p):
    """Solid from 8 corners: bottom 4 then top 4, in the same order."""
    q = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return [[[p[i] for i in f] for f in q]]


def cuboid(a0, b0, z0, da, db, dz):
    a1, b1, z1 = a0 + da, b0 + db, z0 + dz
    return hexa([(a0, b0, z0), (a1, b0, z0), (a1, b1, z0), (a0, b1, z0),
                 (a0, b0, z1), (a1, b0, z1), (a1, b1, z1), (a0, b1, z1)])


def cyl(ca, cb, r, z0, dz, n=16):
    ring = [(ca + r * math.cos(2 * math.pi * i / n), cb + r * math.sin(2 * math.pi * i / n))
            for i in range(n)]
    sides = [[(*ring[i], z0), (*ring[(i + 1) % n], z0), (*ring[(i + 1) % n], z0 + dz),
              (*ring[i], z0 + dz)] for i in range(n)]
    return [sides + [[(*p, z0) for p in ring], [(*p, z0 + dz) for p in ring]]]


def pitched(a0, a1, b0, db, z_lo, z_hi, t):
    """Slab of thickness t sloping from a0 (height z_lo) to a1 (height z_hi), along b."""
    b1 = b0 + db
    return hexa([(a0, b0, z_lo - t), (a1, b0, z_hi - t), (a1, b1, z_hi - t), (a0, b1, z_lo - t),
                 (a0, b0, z_lo), (a1, b0, z_hi), (a1, b1, z_hi), (a0, b1, z_lo)])


def gable(k, t, ridge_drop=0.0):
    """Two roof planes, ridge along b at mid a."""
    am, top = k['a0'] + k['da'] / 2, k['z0'] + k['dz'] - ridge_drop
    eave = k['z0'] + t
    return (pitched(k['a0'], am, k['b0'], k['db'], eave, top, t)
            + pitched(k['a0'] + k['da'], am, k['b0'], k['db'], eave, top, t))


def frame(k, post, along='a'):
    """Portal frame: two posts and a lintel, spanning a (or b)."""
    a0, b0, z0, da, db, dz = (k[n] for n in ('a0', 'b0', 'z0', 'da', 'db', 'dz'))
    if along == 'a':
        return (cuboid(a0, b0, z0, post, db, dz) + cuboid(a0 + da - post, b0, z0, post, db, dz)
                + cuboid(a0, b0, z0 + dz - post, da, db, post))
    return (cuboid(a0, b0, z0, da, post, dz) + cuboid(a0, b0 + db - post, z0, da, post, dz)
            + cuboid(a0, b0, z0 + dz - post, da, db, post))


def shapes(name, k):
    a0, b0, z0, da, db, dz = (k[n] for n in ('a0', 'b0', 'z0', 'da', 'db', 'dz'))
    if name == 'be11':
        return gable(k, 0.25)
    if name == 'be7':  # pairs of rafters along b, purlins along b at the eaves
        out = []
        n = 9
        for i in range(n):
            bi = b0 + 0.3 + i * (db - 0.75) / (n - 1)
            out += gable(dict(k, b0=bi, db=0.15), 0.3, ridge_drop=0.4)
        for side in (a0, a0 + da - 0.2):
            out += cuboid(side, b0, z0, 0.2, db, 0.2)
        return out
    if name == 'be10':  # steps climbing towards -b
        n, run = 12, db / 12
        return sum((cuboid(a0, b0 + db - (i + 1) * run, z0, da, run, dz * (i + 1) / n)
                    for i in range(n)), [])
    if name == 'be5':  # rails and bars along a, returns along b
        out = cuboid(a0, b0 + db - 0.05, z0 + dz - 0.06, da, 0.05, 0.06)
        out += cuboid(a0, b0 + db - 0.05, z0, da, 0.05, 0.06)
        for i in range(int(da / 0.12) + 1):
            out += cuboid(a0 + i * (da - 0.03) / int(da / 0.12), b0 + db - 0.05, z0, 0.03, 0.03, dz)
        for side in (a0, a0 + da - 0.05):
            out += cuboid(side, b0, z0 + dz - 0.06, 0.05, db, 0.06)
        return out
    if name == 'be16':  # striped awning: slats sloping down towards +b
        out = []
        n = 18
        for i in range(n):
            ai = a0 + i * da / n
            out += hexa([(ai, b0, z0 + dz - 0.05), (ai + da / n * 0.6, b0, z0 + dz - 0.05),
                         (ai + da / n * 0.6, b0 + db, z0 + dz * 0.35 - 0.05),
                         (ai, b0 + db, z0 + dz * 0.35 - 0.05),
                         (ai, b0, z0 + dz), (ai + da / n * 0.6, b0, z0 + dz),
                         (ai + da / n * 0.6, b0 + db, z0 + dz * 0.35), (ai, b0 + db, z0 + dz * 0.35)])
        return out
    if name == 'be13':  # wall with two window frames standing proud of it
        out = cuboid(a0 + da * 0.35, b0, z0, da * 0.65, db * 0.5, dz)
        for wa in (0.0, 0.17):
            out += frame(dict(k, a0=a0 + da * wa, b0=b0 + db * 0.5, z0=z0 + dz * 0.15, da=da * 0.13,
                              db=db * 0.5, dz=dz * 0.55), 0.12)
        return out
    if name in ('be18', 'be19'):
        return frame(k, 0.25 if name == 'be19' else 0.15)
    if name == 'be22':  # boiler and a small heat exchanger
        r = min(da, db) * 0.3
        return (cyl(a0 + da * 0.65, b0 + db * 0.35, r, z0, dz)
                + cuboid(a0, b0 + db * 0.6, z0 + dz * 0.3, da * 0.3, db * 0.4, dz * 0.4))
    if name in ('be4', 'be14'):  # stepped wall block
        return cuboid(a0, b0, z0, da * 0.5, db, dz) + cuboid(a0 + da * 0.5, b0, z0, da * 0.5, db, dz * 0.7)
    return cuboid(a0, b0, z0, da, db, dz)


# --- glTF ---


def mesh_data(polys):
    """Flat-shaded triangles of one convex solid, polygons turned to face outwards."""
    centre = np.mean([p for poly in polys for p in poly], axis=0)
    pos, nrm, idx = [], [], []
    for poly in polys:
        pts = np.array(poly, float)
        n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        if np.linalg.norm(n) < 1e-9:
            n = np.cross(pts[2] - pts[0], pts[3] - pts[0])
        if np.dot(n, pts.mean(axis=0) - centre) < 0:
            pts, n = pts[::-1], -n
        n = n / (np.linalg.norm(n) or 1)
        start = len(pos)
        for p in pts:
            pos.append(to_gltf(p))
            nrm.append(to_gltf(n))
        # to_gltf() is a reflection, which turns counter-clockwise into clockwise: reverse back
        for i in range(1, len(pts) - 1):
            idx += [start, start + i + 1, start + i]
    return np.array(pos, np.float32), np.array(nrm, np.float32), np.array(idx, np.uint32)


def to_gltf(p):
    """World (a, b, z) z-up, mirrored so that the isometric view matches the drawing -> glTF y-up."""
    return (p[1], p[2], -p[0])


def write_glb(path, elements):
    gltf = {'asset': {'version': '2.0', 'generator': 'scripts/axonometry_gltf.py'},
            'scene': 0, 'scenes': [{'nodes': []}], 'nodes': [], 'meshes': [], 'materials': [],
            'accessors': [], 'bufferViews': [], 'buffers': []}
    blob = b''

    def view(data, target):
        nonlocal blob
        blob += b'\0' * (-len(blob) % 4)
        gltf['bufferViews'].append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data),
                                    'target': target})
        blob += data
        return len(gltf['bufferViews']) - 1

    for name, solids in elements:
        pos, nrm, idx = [], [], []
        for polys in solids:
            p, n, i = mesh_data(polys)
            idx.append(i + sum(len(x) for x in pos))
            pos.append(p)
            nrm.append(n)
        pos, nrm, idx = np.concatenate(pos), np.concatenate(nrm), np.concatenate(idx)
        acc = len(gltf['accessors'])
        gltf['accessors'] += [
            {'bufferView': view(pos.tobytes(), 34962), 'componentType': 5126, 'count': len(pos),
             'type': 'VEC3', 'min': pos.min(0).tolist(), 'max': pos.max(0).tolist()},
            {'bufferView': view(nrm.tobytes(), 34962), 'componentType': 5126, 'count': len(nrm),
             'type': 'VEC3'},
            {'bufferView': view(idx.tobytes(), 34963), 'componentType': 5125, 'count': len(idx),
             'type': 'SCALAR'},
        ]
        grey = 0.08 if name in DARK else 0.9
        gltf['materials'].append({'name': name, 'pbrMetallicRoughness': {
            'baseColorFactor': [grey, grey, grey, 1], 'metallicFactor': 0, 'roughnessFactor': 0.9}})
        gltf['meshes'].append({'name': name, 'primitives': [{
            'attributes': {'POSITION': acc, 'NORMAL': acc + 1}, 'indices': acc + 2,
            'material': len(gltf['materials']) - 1}]})
        gltf['nodes'].append({'name': name, 'mesh': len(gltf['meshes']) - 1})
        gltf['scenes'][0]['nodes'].append(len(gltf['nodes']) - 1)

    blob += b'\0' * (-len(blob) % 4)
    gltf['buffers'].append({'byteLength': len(blob)})
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
        f.write(struct.pack('<II', len(blob), 0x004E4942) + blob)


if __name__ == '__main__':
    elements = [(n, shapes(n, k)) for n, k in sorted(BOX.items(), key=lambda x: int(x[0][2:]))]
    for n, k in sorted(BOX.items(), key=lambda x: int(x[0][2:])):
        print(n, {key: round(v, 2) for key, v in k.items()})
    write_glb('src/assets/axonometry.glb', elements)
