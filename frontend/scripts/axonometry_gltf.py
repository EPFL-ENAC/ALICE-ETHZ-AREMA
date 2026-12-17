"""Build src/assets/axonometry.glb, the exploded 3D model of the axonometry, from its source drawing.

Page 1 of EPFL_AREMA_WEB_AXO_DEF.ai has one layer per building element (BE 1 .. BE 22), drawn
in a true isometric projection where every face is a filled polygon. An isometric drawing gives
the dimensions of a part exactly, but its position only up to a shift along the view axis
(1, 1, 1): each part gets one placement rule (in the footprint, on the floor, ridge centred...).

Usage, from frontend/ (needs numpy and the qpdf command):
  python3 scripts/axonometry_gltf.py [../data/work/EPFL_AREMA_WEB_AXO_DEF.ai]
"""

import json
import math
import re
import struct
import subprocess
import sys

import numpy as np

S = 243.59 / 9  # drawing points per metre: the footprint is 6 m x 9 m
X0, Y0 = 619.821, 1279.677  # page point (y down) of the foundation's back bottom corner
C30 = math.cos(math.pi / 6)
# Colour of each element's faces as drawn, by the axis of their normal (z, b, a, other):
# f the fill colour (#f0f0f0 by default), s the stroke colour (#cdcdcd), w white.
ROLES = {'be1': 'fff', 'be2': 'fss', 'be3': 'sfs', 'be4': 'sfs', 'be5': 'www', 'be6': 'www', 'be7': 'wwww',
         'be8': 'fss', 'be9': 'www', 'be10': 'wsw', 'be11': 'wssw', 'be12': 'sws', 'be13': 'www', 'be14': 'sfs',
         'be15': 'sws', 'be16': 'ssss', 'be17': 'sws', 'be18': 'www', 'be19': 'ssw', 'be20': 'wss', 'be21': 'wss',
         'be22': 'ssss'}
DASH = 6.927 / S, 2.969 / S  # the dashed lines' pattern, in metres


def read_faces(path):
    """{'be1': [face, ...], 'lines': [segment, ...]}: arrays of (u, q, r) = (a - b, b - z, a - z) in metres.

    World axes: a runs down-right on the page, b down-left, z up. Only filled one-piece paths are
    faces; the strokes are outlined into ring-shaped paths, which are skipped. The segments are the
    dashed lines' pieces.
    """
    pdf = subprocess.run(['qpdf', '--qdf', '--object-streams=disable', path, '-'],
                         capture_output=True, check=True).stdout.decode('latin1')
    page1 = pdf[:pdf.index('%% Page 2')]
    ocg = {m[1]: m[2] for m in re.finditer(r'\n(\d+) 0 obj\n<<\n  /Intent \d+ 0 R\n  /Name \(([^)]*)\)', pdf)}
    layer_of = {mc: ocg[obj] for mc, obj in re.findall(r'/(MC\d+) (\d+) 0 R', page1) if obj in ocg}
    i = pdf.index('stream\n', pdf.index('%% Contents for page 1')) + 7
    ops = re.findall(r'/\S+|[^\s/]+', pdf[i:pdf.index('endstream', i)])

    faces, args, stack, layer, path = {}, [], [], None, []
    ctm = (1, 0, 0, 1, 0, 0)
    for op in ops:
        try:
            args.append(float(op))
            continue
        except ValueError:
            if op.startswith('/'):
                args.append(op)
                continue
        if op == 'BDC' and args[-2] == '/OC':
            layer = layer_of[args[-1][1:]]
        elif op == 'EMC':
            layer = None
        elif op == 'q':
            stack.append(ctm)
        elif op == 'Q':
            ctm = stack.pop()
        elif op == 'cm':
            a, b, c, d, e, f = args[-6:]
            A, B, C, D, E, F = ctm
            ctm = (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)
        elif op in ('m', 'l', 'c', 'v', 'y', 're'):
            if op == 're':
                x, y, w, h = args[-4:]
                pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            else:
                pts = [args[-2:]]
            if op in ('m', 're'):
                path.append([])
            path[-1] += [(ctm[0] * x + ctm[2] * y + ctm[4], 1600 - (ctm[1] * x + ctm[3] * y + ctm[5]))
                         for x, y in pts]
        elif op in ('f', 'f*', 'S', 's', 'B', 'B*', 'b', 'b*', 'n'):
            if op in ('f', 'f*') and layer and layer.startswith('BE') and len(path) == 1 and len(path[0]) > 2:
                faces.setdefault('be' + layer[3:], []).append(to_uqr(path[0]))
            elif op == 'S' and layer == 'LIGNES':
                faces.setdefault('lines', []).append(to_uqr(path[0]))
            path = []
        args = []
    return faces


def to_uqr(points):
    xy = (np.array(points) - (X0, Y0)) / S
    u = xy[:, 0] / C30
    return np.stack([u, xy[:, 1] - u / 2, xy[:, 1] + u / 2], 1)


def lift(p, a=None, b=None, z=None):
    """3D point of a drawn point (u, q, r), given one of its coordinates."""
    u, q, r = p
    if a is not None:
        return np.array([a, a - u, a - r])
    if b is not None:
        return np.array([u + b, b, b - q])
    return np.array([r + z, q + z, z])


def box(pts, **fixed):
    """The axis-aligned box (a0, b0, z0, da, db, dz) drawn by these points, given a0, b0 or z0.

    A box's outline is a hexagon: its extents along u, q and r give da + db, db + dz and da + dz.
    """
    pts = np.concatenate(pts) if isinstance(pts, list) else pts
    (u0, q0, r0), (u1, q1, r1) = pts.min(0), pts.max(0)
    ru, rq, rr = u1 - u0, q1 - q0, r1 - r0
    da, db, dz = (ru + rr - rq) / 2, (ru + rq - rr) / 2, (rq + rr - ru) / 2
    # the box's extreme corners: u0 = a0 - b0 - db, q0 = b0 - z0 - dz, r0 = a0 - z0 - dz
    if 'a0' in fixed:
        a0 = fixed['a0']
        b0, z0 = a0 - db - u0, a0 - dz - r0
    elif 'b0' in fixed:
        b0 = fixed['b0']
        a0 = u0 + b0 + db
        z0 = a0 - dz - r0
    else:
        z0 = fixed['z0']
        a0 = r0 + z0 + dz
        b0 = a0 - db - u0
    return {'a0': a0, 'b0': b0, 'z0': z0, 'da': da, 'db': db, 'dz': dz}


# --- solids: a solid is a list of convex polygons of (a, b, z) points; a shape is a list of solids ---


class Solid(list):
    role = None  # its faces' colour (see ROLES), when not given by their normals


def paint(solids, role):
    for solid in solids:
        solid.role = role
    return solids


def hexa(p):
    """Solid from 8 corners: bottom 4 then top 4, in the same order."""
    q = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return [Solid([[tuple(p[i]) for i in f] for f in q])]


def prism(quad, v):
    """Quadrilateral swept along vector v."""
    return hexa(list(quad) + [np.add(p, v) for p in quad])


def cuboid(a0, b0, z0, da, db, dz):
    a1, b1, z1 = a0 + da, b0 + db, z0 + dz
    return hexa([(a0, b0, z0), (a1, b0, z0), (a1, b1, z0), (a0, b1, z0),
                 (a0, b0, z1), (a1, b0, z1), (a1, b1, z1), (a0, b1, z1)])


def cyl(ca, cb, r, z0, dz, n=24):
    ring = [(ca + r * math.cos(2 * math.pi * i / n), cb + r * math.sin(2 * math.pi * i / n))
            for i in range(n)]
    sides = [[(*ring[i], z0), (*ring[(i + 1) % n], z0), (*ring[(i + 1) % n], z0 + dz),
              (*ring[i], z0 + dz)] for i in range(n)]
    return [Solid(sides + [[(*p, z0) for p in ring], [(*p, z0 + dz) for p in ring]])]


def frame(k, bar, closed=False):
    """Door (or, closed, window) frame spanning a."""
    a0, b0, z0, da, db, dz = (k[n] for n in ('a0', 'b0', 'z0', 'da', 'db', 'dz'))
    out = (cuboid(a0, b0, z0, bar, db, dz) + cuboid(a0 + da - bar, b0, z0, bar, db, dz)
           + cuboid(a0 + bar, b0, z0 + dz - bar, da - 2 * bar, db, bar))
    return out + cuboid(a0 + bar, b0, z0, da - 2 * bar, db, bar) if closed else out


def wall(k, openings):
    """Wall spanning a, with openings (a_lo, a_hi, z_lo, z_hi)."""
    a0, b0, z0, da, db, dz = (k[n] for n in ('a0', 'b0', 'z0', 'da', 'db', 'dz'))
    out, a = [], a0
    for lo, hi, zl, zh in sorted(openings):
        out += cuboid(a, b0, z0, lo - a, db, dz) + cuboid(lo, b0, zh, hi - lo, db, z0 + dz - zh)
        if zl > z0 + 1e-6:
            out += cuboid(lo, b0, z0, hi - lo, db, zl - z0)
        a = hi
    return out + cuboid(a, b0, z0, a0 + da - a, db, dz)


def opening(faces, b):
    """(a_lo, a_hi, z_lo, z_hi) of an opening, from the faces drawn inside it, in a wall face at b."""
    p = np.concatenate(faces)
    edge = p[np.isclose(p[:, 0], p[:, 0].min(), atol=0.05)]  # the opening's left side, in the wall face
    return p[:, 0].min() + b, p[:, 0].max() + b, b - edge[:, 1].max(), b - edge[:, 1].min()


def edges(face):
    return np.roll(face, -1, 0) - face


def has(face, axis, eps=0.04):
    """Whether the face has an edge along a or b: along a, q = b - z is constant; along b, r = a - z."""
    d = edges(face)
    return bool(np.any((abs(d[:, 1 if axis == 'a' else 2]) < eps) & (abs(d[:, 0]) > eps)))


def gable_section(face, extrude, boards=1, ridge_a=3.0):
    """Roof or rafter: its gable-end face (at constant b) swept along b in boards, the ridge at a = ridge_a."""
    ridge = face[np.argsort(face[:, 1])[:2]]  # the two highest points: q = b - z is lowest
    b = ridge_a - ridge[:, 0].mean()
    quad, step = [lift(p, b=b) for p in face], np.array([0, extrude / boards, 0])
    return sum((prism([p + i * step for p in quad], step) for i in range(boards)), []), b


def build(F):
    shapes = {}
    for n in ('be1', 'be2', 'be21', 'be20', 'be8', 'be4', 'be14', 'be17', 'be3'):
        shapes[n] = cuboid(**box(F[n], a0=0))  # on the footprint, from its back corner at a = 0
    floor = box(F['be21'], a0=0)
    floor_z = floor['z0'] + floor['dz']

    # back wall claddings, on the footprint: horizontal lap boards, vertical boards
    k = box(F['be12'], a0=0)
    n = len(F['be12']) - 2  # the bevel strips between the boards, plus 1
    h = k['dz'] / n
    shapes['be12'] = []
    for i in range(n):
        lo, hi, a1, b1 = k['z0'] + i * h, k['z0'] + (i + 1) * h, k['a0'] + k['da'], k['b0'] + k['db']
        shapes['be12'] += hexa([(k['a0'], k['b0'], lo), (a1, k['b0'], lo), (a1, b1, lo), (k['a0'], b1, lo),
                                (k['a0'], k['b0'], hi), (a1, k['b0'], hi), (a1, k['b0'] + k['db'] / 3, hi),
                                (k['a0'], k['b0'] + k['db'] / 3, hi)])
    k = box(F['be15'], a0=0)
    n = len(F['be15']) - 2  # the joints between the boards, plus 1
    w, gap = k['da'] / n, 0.04
    shapes['be15'] = sum((cuboid(k['a0'] + i * w + gap / 2, k['b0'], k['z0'], w - gap, k['db'], k['dz'])
                          for i in range(n)), [])

    # interior: standing on the floor. The wall with a door (be6) and the panel (be19) would leave the
    # footprint there: they float, placed so that, as drawn, the wall is behind the door frame and the
    # panel, and the panel behind the boiler.
    shapes['be9'] = cuboid(**box(F['be9'], z0=floor_z))
    k = box(F['be18'], z0=floor_z)
    shapes['be18'] = frame(k, 0.6)
    reveals = {'be18': [(k['a0'] + 0.6, k['a0'] + k['da'] - 0.6, k['b0'], k['b0'] + k['db'], k['z0'],
                         k['z0'] + k['dz'] - 0.6)]}
    shapes['be19'] = cuboid(**box(F['be19'], a0=-0.6))
    k = box(F['be6'], a0=-1.5)
    door = next(f for f in F['be6'] if len(f) == 8)  # the wall's face, around the door
    inner = door[(door[:, 0] > door[:, 0].min() + 0.05) & (door[:, 0] < door[:, 0].max() - 0.05)]
    b = k['b0'] + k['db']
    door = (inner[:, 0].min() + b, inner[:, 0].max() + b, k['z0'], b - inner[:, 1].min())
    shapes['be6'] = wall(k, [door])
    reveals['be6'] = [(door[0], door[1], k['b0'], b, door[2], door[3])]
    f = F['be10']  # steps: risers 0-9, sides 10-19, treads 20-29, all spanning the same a
    a0 = box(f, z0=floor_z)['a0']
    shapes['be10'] = sum((cuboid(**box([f[i], f[10 + i], f[20 + i]], a0=a0)) for i in range(10)), [])
    f = F['be22']  # boiler (2), radiator (4-17, 19, 20), pipe (0, 1, 18)
    p = f[2]
    radius = (p[:, 0].max() - p[:, 0].min()) / (2 * math.sqrt(2))
    height = p[:, 2].max() - p[:, 2].min() - 2 * radius
    shapes['be22'] = paint(cyl(p[:, 2].min() + floor_z + height + radius, p[:, 1].min() + floor_z + height + radius,
                         radius, floor_z, height), 'w')
    k = box([f[i] for i in range(4, 21) if i != 18], z0=floor_z)
    n = len(f[5:14]) + 1  # columns, between the 9 fins drawn
    shapes['be22'] += sum((cuboid(k['a0'], k['b0'] + (i + 0.2) * k['db'] / n, k['z0'], k['da'], 0.6 * k['db'] / n,
                                  k['dz']) for i in range(n)), [])
    for i in (0, 1, 18):  # pipe from the radiator to the boiler, in the radiator's front plane
        p = np.array([lift(q, a=k['a0'] + k['da']) for q in f[i]])
        lo = p.min(0)
        shapes['be22'] += cuboid(*lo, *np.maximum(p.max(0) - lo, 0.08))

    # front, pulled out along +b: wall with two windows, their frames, railing and awning
    f = F['be13']
    k = box([f[0], f[1], f[15]], a0=0)
    b = k['b0'] + k['db']
    holes = [opening([f[2], f[3]], b), opening([f[4], f[5]], b)]
    shapes['be13'] = wall(k, holes)
    reveals['be13'] = [(lo, hi, k['b0'], b, zl, zh) for lo, hi, zl, zh in holes]
    for idx, hole in zip(([6, 7, 8, 9, 10], [11, 12, 13, 14]), sorted(holes)):
        k = box([f[i] for i in idx], a0=hole[0])
        shapes['be13'] += frame(k, 0.5, closed=True)
        reveals['be13'].append((k['a0'] + 0.5, k['a0'] + k['da'] - 0.5, k['b0'], k['b0'] + k['db'],
                                k['z0'] + 0.5, k['z0'] + k['dz'] - 0.5))

    k = box(F['be5'], a0=0)
    a0, b0, z0, da, db, dz = (k[n] for n in ('a0', 'b0', 'z0', 'da', 'db', 'dz'))
    t, b1 = 0.09, b0 + db - 0.09  # bar section, front rail
    rails = []
    for z in (z0, z0 + dz - t):
        rails += cuboid(a0, b1, z, da, t, t) + cuboid(a0, b0, z, t, db, t) + cuboid(a0 + da - t, b0, z, t, db, t)
    n = round(da / 0.282)
    rails += sum((cuboid(a0 + i * (da - t) / n, b1, z0, t, t, dz) for i in range(n + 1)), [])
    for a in (a0, a0 + da - t):
        rails += sum((cuboid(a, b0 + i * (db - t) / 3, z0, t, t, dz) for i in range(3)), [])
    shapes['be5'] = rails

    f = F['be16']  # striped awning: plate (0), white stripes (4 points), valance scallops (6 points)
    top, low = f[0][:2], f[0][2:]  # the plate's back (higher) and front edges, along a
    b_top, b_low = 3 - top[:, 0].mean(), 3 - low[:, 0].mean()  # centred on a = 3
    z_top, z_low = b_top - top[:, 1].mean(), b_low - low[:, 1].mean()
    down = np.array([0, z_low - z_top, b_top - b_low])  # normal to the slope, downwards
    down *= 0.05 / np.linalg.norm(down)
    a0, a1 = top[:, 0].min() + b_top, top[:, 0].max() + b_top
    n = 2 * len([g for g in f[1:] if len(g) == 4]) + 1
    shapes['be16'] = []
    for i in range(n):
        lo, hi = a0 + i * (a1 - a0) / n, a0 + (i + 1) * (a1 - a0) / n
        shapes['be16'] += paint(prism([(lo, b_low, z_low), (hi, b_low, z_low), (hi, b_top, z_top),
                                       (lo, b_top, z_top)], down), 'sw'[i % 2])  # grey stripe first
    for end in (g for g in f if len(g) == 6):
        lo, hi = end[:, 0].min() + b_low, end[:, 0].max() + b_low
        shapes['be16'] += cuboid(lo, b_low - 0.03, z_low - np.ptp(end[:, 1]), hi - lo, 0.03, np.ptp(end[:, 1]))

    # roof and its structure, sections taken from their gable-end faces, the ridge centred over the house
    f = F['be11']
    length = max(np.ptp(g[:, 1]) for g in f if has(g, 'a') and has(g, 'b'))  # the ridge top: q = b - z
    shapes['be11'] = []
    for g in (g for g in f if has(g, 'a') and not has(g, 'b') and np.ptp(g[:, 0]) > 3):
        ridge_u = g[np.argsort(g[:, 1])[:2], 0].mean()
        boards = 53 if g[:, 0].max() > ridge_u + 1 else 28  # 52 board lines drawn on the slope down a, 27 up
        shapes['be11'] += gable_section(g, -length, boards)[0]
    f = F['be7']
    sides = [g for g in f if has(g, 'a') and not has(g, 'b') and np.ptp(g[:, 0]) > 3]
    width = min(abs(d[0]) for g in f if has(g, 'b') and not has(g, 'a') for d in edges(g)
                if abs(d[2]) < 0.04 and abs(d[0]) > 0.04)  # a b-edge of a rafter's top
    depth = max(abs(d[1]) for g in sides for d in edges(g) if abs(d[0]) < 0.04)  # a z-edge of a rafter's end
    shapes['be7'], pts = [], []
    for g in sides:
        solid, b = gable_section(g, -width)
        shapes['be7'] += solid
        pts += [lift(p, b=b) for p in g]
    pts = np.array(pts)
    for g in (g for g in f if has(g, 'a') and has(g, 'b') and np.ptp(g[:, 1]) > 8):  # ridge beam, purlin tops
        # the top's highest-r corner touches a rafter point with the same r = a - z
        z = pts[np.argmin(abs(pts[:, 0] - pts[:, 2] - g[:, 2].max())), 2]
        top = np.array([lift(p, z=z) for p in g])
        (a0, b0, _), (a1, b1, _) = top.min(0), top.max(0)
        shapes['be7'] += cuboid(a0, b0, z - depth, a1 - a0, b1 - b0, depth)

    # dashed lines: up the footprint's corners, and along b at its front edge a = da
    fp, lines, groups = box(F['be1'], a0=0), [], {}
    for g in F['lines']:
        vertical = abs(g[1, 0] - g[0, 0]) < 0.01  # u = a - b is constant
        groups.setdefault((vertical, round(g[0, 0 if vertical else 2], 1)), []).append(g)
    for (vertical, key), segments in groups.items():
        g = np.concatenate(segments)
        if vertical:  # at the corner (a, b) of the footprint with a - b = u
            a = next(a for a in (0, fp['da']) for b in (0, fp['db']) if abs(a - b - key) < 0.1)
            ends = [lift(p, a=a) for p in g[[g[:, 1].argmin(), g[:, 1].argmax()]]]
        else:
            ends = [lift(p, a=fp['da']) for p in g[[g[:, 0].argmin(), g[:, 0].argmax()]]]
        length = np.linalg.norm(ends[1] - ends[0])
        d = (ends[1] - ends[0]) / length
        t = 0
        while t < length:
            lines.append((ends[0] + t * d, ends[0] + min(t + DASH[0], length) * d))
            t += sum(DASH)
    return shapes, reveals, lines


# --- glTF ---


def face_role(name, poly, n, reveals, eps=0.01):
    """f, s or w: the colour of a face (see ROLES); a face inside an opening is a reveal, in stroke colour."""
    c = np.mean(poly, axis=0)
    if abs(n[1]) < 0.9 and any(lo - eps <= c[0] <= hi + eps and b0 - eps <= c[1] <= b1 + eps and zl - eps <= c[2] <= zh + eps
                               for lo, hi, b0, b1, zl, zh in reveals.get(name, [])):
        return 's'
    axis = int(np.argmax(abs(n)))
    return (ROLES[name] + ROLES[name][-1])[2 - axis if abs(n[axis]) > 0.9 else 3]


def mesh_data(name, solids, reveals):
    """{role: (positions, normals, indices)}: flat-shaded triangles, faces turned outwards (solids are convex)."""
    out = {}
    for solid in solids:
        centre = np.mean([p for poly in solid for p in poly], axis=0)
        for poly in solid:
            pts = np.array(poly, float)
            n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
            if np.linalg.norm(n) < 1e-9:
                n = np.cross(pts[2] - pts[0], pts[3] - pts[0])
            if np.dot(n, pts.mean(axis=0) - centre) < 0:
                pts, n = pts[::-1], -n
            n = n / (np.linalg.norm(n) or 1)
            pos, nrm, idx = out.setdefault(solid.role or face_role(name, pts, n, reveals), ([], [], []))
            start = len(pos)
            pos += [to_gltf(p) for p in pts]
            nrm += [to_gltf(n)] * len(pts)
            # to_gltf() is a reflection, which turns counter-clockwise into clockwise: reverse back
            for i in range(1, len(pts) - 1):
                idx += [start, start + i + 1, start + i]
    return {role: (np.array(p, np.float32), np.array(n, np.float32), np.array(i, np.uint32))
            for role, (p, n, i) in out.items()}


def to_gltf(p):
    """World (a, b, z) z-up, mirrored so that the isometric view matches the drawing -> glTF y-up."""
    return (p[1], p[2], -p[0])


def write_glb(path, shapes, reveals, lines):
    """One node per element and face colour, named be<n>-<role>, extras {be, role}; and the dashed lines."""
    gltf = {'asset': {'version': '2.0', 'generator': 'scripts/axonometry_gltf.py'},
            'scene': 0, 'scenes': [{'nodes': []}], 'nodes': [], 'meshes': [], 'accessors': [], 'bufferViews': [],
            'buffers': [], 'materials': [{'name': role, 'pbrMetallicRoughness': {
                'baseColorFactor': [v, v, v, 1], 'metallicFactor': 0, 'roughnessFactor': 1}}
                for role, v in (('f', 0.871), ('s', 0.604), ('w', 1), ('lines', 0))]}  # linear #f0f0f0, #cdcdcd
    blob = b''

    def accessor(data, target, kind):
        nonlocal blob
        blob += b'\0' * (-len(blob) % 4)
        gltf['bufferViews'].append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': data.nbytes,
                                    'target': target})
        blob += data.tobytes()
        acc = {'bufferView': len(gltf['bufferViews']) - 1, 'componentType': 5126 if kind == 'VEC3' else 5125,
               'count': len(data), 'type': kind}
        if target == 34962:
            acc.update(min=data.min(0).tolist(), max=data.max(0).tolist())
        gltf['accessors'].append(acc)
        return len(gltf['accessors']) - 1

    def node(name, primitive, extras):
        gltf['meshes'].append({'name': name, 'primitives': [primitive]})
        gltf['nodes'].append({'name': name, 'mesh': len(gltf['meshes']) - 1, 'extras': extras})
        gltf['scenes'][0]['nodes'].append(len(gltf['nodes']) - 1)

    for name, solids in sorted(shapes.items(), key=lambda x: int(x[0][2:])):
        for role, (pos, nrm, idx) in mesh_data(name, solids, reveals).items():
            node(f'{name}-{role}', {'attributes': {'POSITION': accessor(pos, 34962, 'VEC3'),
                                                   'NORMAL': accessor(nrm, 34962, 'VEC3')},
                                    'indices': accessor(idx, 34963, 'SCALAR'), 'material': 'fsw'.index(role)},
                 {'be': name, 'role': role})
    pos = np.array([to_gltf(p) for seg in lines for p in seg], np.float32)
    node('lines', {'attributes': {'POSITION': accessor(pos, 34962, 'VEC3')}, 'mode': 1, 'material': 3},
         {'role': 'lines'})

    blob += b'\0' * (-len(blob) % 4)
    gltf['buffers'].append({'byteLength': len(blob)})
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A) + js)
        f.write(struct.pack('<II', len(blob), 0x004E4942) + blob)


if __name__ == '__main__':
    write_glb('src/assets/axonometry.glb',
              *build(read_faces(sys.argv[1] if len(sys.argv) > 1 else '../data/work/EPFL_AREMA_WEB_AXO_DEF.ai')))
