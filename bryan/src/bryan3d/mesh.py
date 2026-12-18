"""Tiny procedural mesh toolkit used to build Bryan and the bedroom.

Everything is plain numpy: vertices are (N,3) float64, triangles are (M,3)
int32, and every triangle carries a material name plus a flat/smooth flag.
The same Mesh objects feed the GLB exporter and the software renderer, so what
you see in the previews is exactly the geometry that ships in the assets.

World convention: Y up, +Z forward (the character faces +Z), +X to his right.
Units are metres, stylised scale (~1.7 m for a four-heads-tall cartoon boy).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


# --------------------------------------------------------------------------- #
# math helpers
# --------------------------------------------------------------------------- #
def normalize(v, axis=-1):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=axis, keepdims=True)
    return v / np.maximum(n, 1e-12)


def rot_x(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]], float)


def rot_y(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]], float)


def rot_z(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)


def translate(x, y=None, z=None):
    if y is None:
        x, y, z = x
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def scale(x, y=None, z=None):
    if y is None:
        x, y, z = x
    m = np.eye(4)
    m[0, 0], m[1, 1], m[2, 2] = x, y, z
    return m


def axis_angle(axis, deg):
    """Rotation matrix around an arbitrary axis (Rodrigues)."""
    axis = normalize(np.asarray(axis, float))
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    x, y, z = axis
    m = np.array(
        [
            [c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
            [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
            [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)],
        ]
    )
    out = np.eye(4)
    out[:3, :3] = m
    return out


def aim_quat(direction, up=(0, 1, 0)):
    """Rotation matrix taking +Y onto `direction` (used for spikes/bones)."""
    y = normalize(np.asarray(direction, float))
    up = np.asarray(up, float)
    if abs(np.dot(y, normalize(up))) > 0.999:
        up = np.array([0, 0, 1.0])
    x = normalize(np.cross(up, y))
    z = np.cross(y, x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2] = x, y, z
    return m


def smoothstep(e0, e1, x):
    """Classic smoothstep; e1 may be smaller than e0 for a descending ramp."""
    span = e1 - e0
    if abs(span) < 1e-9:
        return np.asarray(x >= e0, dtype=float)
    t = np.clip((x - e0) / span, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# --------------------------------------------------------------------------- #
# mesh container
# --------------------------------------------------------------------------- #
@dataclass
class Mesh:
    verts: np.ndarray
    tris: np.ndarray
    mats: list
    smooth: np.ndarray
    name: str = ""

    def __post_init__(self):
        self.verts = np.asarray(self.verts, float).reshape(-1, 3)
        self.tris = np.asarray(self.tris, np.int32).reshape(-1, 3)
        self.mats = list(self.mats)
        if len(self.mats) < len(self.tris):
            fill = self.mats[-1] if self.mats else "default"
            self.mats = self.mats + [fill] * (len(self.tris) - len(self.mats))
        self.smooth = np.asarray(self.smooth, bool).reshape(-1)
        if len(self.smooth) != len(self.tris):
            self.smooth = np.full(len(self.tris), bool(self.smooth[0]) if len(self.smooth) else False)

    # -- basics ------------------------------------------------------------ #
    def copy(self):
        return Mesh(self.verts.copy(), self.tris.copy(), list(self.mats), self.smooth.copy(), self.name)

    def tri_count(self):
        return len(self.tris)

    def transform(self, m):
        m = np.asarray(m, float)
        v = np.hstack([self.verts, np.ones((len(self.verts), 1))]) @ m.T
        out = self.copy()
        out.verts = v[:, :3]
        if np.linalg.det(m[:3, :3]) < 0:
            out.tris = out.tris[:, ::-1].copy()
        return out

    def translate(self, x, y=None, z=None):
        return self.transform(translate(x, y, z))

    def rotate(self, axis, deg):
        return self.transform(axis_angle(axis, deg))

    def scale(self, x, y=None, z=None):
        return self.transform(scale(x, y, z))

    def mirror_x(self):
        return self.transform(scale(-1, 1, 1))

    def set_material(self, name):
        out = self.copy()
        out.mats = [name] * len(out.tris)
        return out


def merge(*meshes, name="merged"):
    verts, tris, mats, smooth = [], [], [], []
    off = 0
    for m in meshes:
        if m is None:
            continue
        verts.append(m.verts)
        tris.append(m.tris + off)
        mats.extend(m.mats)
        smooth.append(m.smooth)
        off += len(m.verts)
    if not verts:
        return Mesh(np.zeros((0, 3)), np.zeros((0, 3), np.int32), [], np.zeros(0, bool), name)
    return Mesh(
        np.vstack(verts),
        np.vstack(tris),
        mats,
        np.concatenate(smooth),
        name,
    )


# --------------------------------------------------------------------------- #
# primitive builders
# --------------------------------------------------------------------------- #
def _quad_grid(rows):
    """rows: list of index rows -> triangles for a quad patch."""
    tris = []
    for j in range(len(rows) - 1):
        top, bot = rows[j], rows[j + 1]
        for i in range(len(top) - 1):
            a, b = top[i], top[i + 1]
            c, d = bot[i + 1], bot[i]
            tris.append((a, b, c))
            tris.append((a, c, d))
    return tris


def _orient_outward(mesh):
    """Flip triangles so face normals point away from the centroid (convex-ish)."""
    if len(mesh.tris) == 0:
        return mesh
    c = mesh.verts.mean(axis=0)
    fn = np.cross(mesh.verts[mesh.tris[:, 1]] - mesh.verts[mesh.tris[:, 0]],
                  mesh.verts[mesh.tris[:, 2]] - mesh.verts[mesh.tris[:, 0]])
    fc = mesh.verts[mesh.tris].mean(axis=1)
    flip = np.einsum("ij,ij->i", fn, fc - c) < 0
    out = mesh.copy()
    out.tris[flip] = out.tris[flip][:, ::-1]
    return out


def box(size=(1, 1, 1), center=(0, 0, 0), mat="default", smooth=False, bevel=0.0):
    """Axis-aligned box; `bevel` chamfers every edge (fraction of the smallest half-side)."""
    sx, sy, sz = (s * 0.5 for s in size)
    b = max(0.0, min(bevel, min(sx, sy, sz) * 0.9))
    if b <= 1e-6:
        v = np.array(
            [
                (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
                (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz),
            ]
        )
        f = [
            (0, 3, 2), (0, 2, 1),
            (4, 5, 6), (4, 6, 7),
            (0, 1, 5), (0, 5, 4),
            (3, 7, 6), (3, 6, 2),
            (0, 4, 7), (0, 7, 3),
            (1, 2, 6), (1, 6, 5),
        ]
        m = Mesh(v, f, [mat] * len(f), np.array([smooth] * len(f)))
        return _orient_outward(m).translate(*center)
    inner = np.array([sx - b, sy - b, sz - b])
    signs = np.array([[1 if (c >> k) & 1 else -1 for k in (2, 1, 0)] for c in range(8)], float)
    v = np.zeros((24, 3))
    for c in range(8):
        for k in range(3):
            off = np.zeros(3)
            off[k] = b * signs[c][k]
            v[c * 3 + k] = signs[c] * inner + off
    f = []
    for c in range(8):
        f.append((c * 3, c * 3 + 1, c * 3 + 2))
    # 12 edge quads
    for c in range(8):
        for c2 in range(c + 1, 8):
            diff = np.where(signs[c] != signs[c2])[0]
            if len(diff) != 1:
                continue
            a = int(diff[0])
            p, q = (a + 1) % 3, (a + 2) % 3
            quad = [c * 3 + p, c * 3 + q, c2 * 3 + q, c2 * 3 + p]
            f.append((quad[0], quad[1], quad[2]))
            f.append((quad[0], quad[2], quad[3]))
    # 6 face quads
    for a in range(3):
        for sgn in (-1, 1):
            idxs = [c * 3 + a for c in range(8) if signs[c][a] == sgn]
            pts = v[idxs]
            cen = pts.mean(axis=0)
            u, w = (a + 1) % 3, (a + 2) % 3
            order = np.argsort(np.arctan2(pts[:, w] - cen[w], pts[:, u] - cen[u]))
            q4 = [idxs[i] for i in order]
            f.append((q4[0], q4[1], q4[2]))
            f.append((q4[0], q4[2], q4[3]))
    m = Mesh(v, np.array(f, np.int32), [mat] * len(f), np.array([smooth] * len(f)))
    return _orient_outward(m).translate(*center)


def _surface(fn, nu, nv, mat, smooth, close_u=True, pole_bottom=False, pole_top=False, name=""):
    """Parametric surface patch. fn(u,v), u,v in [0,1]; u wraps when close_u."""
    if close_u:
        us = np.linspace(0.0, 1.0, max(nu, 3), endpoint=False)
    else:
        us = np.linspace(0.0, 1.0, max(nu, 1) + 1)
    if pole_bottom and pole_top:
        vs = np.linspace(0.0, 1.0, max(nv, 2) + 2)[1:-1]
    elif pole_bottom:
        vs = np.linspace(0.0, 1.0, max(nv, 1) + 1)[1:]
    elif pole_top:
        vs = np.linspace(0.0, 1.0, max(nv, 1) + 1)[:-1]
    else:
        vs = np.linspace(0.0, 1.0, max(nv, 1) + 1)
    verts, rows, idx = [], [], 0
    pole0 = None
    if pole_bottom:
        verts.append(fn(0.0, 0.0))
        pole0 = 0
        idx = 1
    for vv in vs:
        row = []
        for uu in us:
            verts.append(fn(uu, vv))
            row.append(idx)
            idx += 1
        if close_u:
            row.append(row[0])
        rows.append(row)
    tris = _quad_grid(rows) if rows else []
    if pole_bottom:
        for i in range(len(rows[0]) - 1):
            tris.append((pole0, rows[0][i], rows[0][i + 1]))
    if pole_top:
        verts.append(fn(0.0, 1.0))
        top = idx
        for i in range(len(rows[-1]) - 1):
            tris.append((top, rows[-1][i + 1], rows[-1][i]))
    return Mesh(np.array(verts), np.array(tris, np.int32), [mat] * len(tris), np.array([smooth] * len(tris)), name)


def superellipsoid(
    rx, ry, rz, u=14, v=9, e1=0.45, e2=0.45, center=(0, 0, 0), mat="default", smooth=True, warp=None, name=""
):
    """Rounded-box / sphere blend. e=1 -> sphere, e->0 -> box."""

    def fn(uu, vv):
        uu = uu * 2 * math.pi
        vv = -math.pi / 2 + vv * math.pi
        cv, sv = math.cos(vv), math.sin(vv)
        cu, su = math.cos(uu), math.sin(uu)
        x = rx * _sp(cv, e1) * _sp(cu, e2)
        y = ry * _sp(sv, e1)
        z = rz * _sp(cv, e1) * _sp(su, e2)
        return (x, y, z)

    m = _surface(fn, u, v, mat, smooth, close_u=True, pole_bottom=True, pole_top=True, name=name)
    if warp is not None:
        m = m.copy()
        m.verts = np.asarray(warp(m.verts), float)
    return m.translate(*center)


def _sp(x, e):
    return math.copysign(abs(x) ** e, x) if abs(x) > 1e-12 else 0.0


def _axis_center(axis, h):
    if axis == "Y":
        return (0.0, h, 0.0)
    if axis == "X":
        return (h, 0.0, 0.0)
    return (0.0, 0.0, h)


def revolve(profile, seg=14, axis="Y", mat="default", smooth=True, cap_bottom=False, cap_top=False, name=""):
    """Lathe a (radius, height) profile. profile is ordered along the axis."""
    prof = np.asarray(profile, float)
    verts, rows, idx = [], [], 0
    pole_first = prof[0, 0] < 1e-6
    pole_last = prof[-1, 0] < 1e-6
    pole0 = None
    if pole_first:
        verts.append(_axis_center(axis, prof[0, 1]))
        pole0 = 0
        idx = 1
        prof = prof[1:]
    angle = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    for r, h in prof:
        row = []
        for a in angle:
            if axis == "Y":
                verts.append((r * math.cos(a), h, r * math.sin(a)))
            elif axis == "X":
                verts.append((h, r * math.cos(a), r * math.sin(a)))
            else:
                verts.append((r * math.cos(a), r * math.sin(a), h))
            row.append(idx)
            idx += 1
        row.append(row[0])
        rows.append(row)
    tris = _quad_grid(rows)
    if pole_first:
        for i in range(seg):
            tris.append((pole0, rows[0][i], rows[0][i + 1]))
    if pole_last:
        verts.append(_axis_center(axis, prof[-1, 1]))
        top = idx
        idx += 1
        for i in range(seg):
            tris.append((top, rows[-1][i + 1], rows[-1][i]))
    else:
        if cap_top:
            verts.append(_axis_center(axis, prof[-1, 1]))
            c = idx
            idx += 1
            for i in range(seg):
                tris.append((c, rows[-1][i], rows[-1][i + 1]))
    if cap_bottom and not pole_first:
        verts.append(_axis_center(axis, prof[0, 1]))
        c = idx
        idx += 1
        for i in range(seg):
            tris.append((c, rows[0][i + 1], rows[0][i]))
    m = Mesh(np.array(verts), np.array(tris, np.int32), [mat] * len(tris), np.array([smooth] * len(tris)), name)
    return _orient_outward(m)


def cylinder(r_bottom, r_top, height, seg=10, center=(0, 0, 0), mat="default", smooth=False, caps=True, name=""):
    prof = [(r_bottom, -height / 2), (r_top, height / 2)]
    return revolve(prof, seg, "Y", mat, smooth, cap_bottom=caps and r_bottom > 0, cap_top=caps and r_top > 0, name=name).translate(*center)


def capsule_between(p0, p1, r0, r1=None, seg=10, mat="default", smooth=True, caps=True, name=""):
    """Capsule/tapered tube between two points."""
    p0 = np.asarray(p0, float)
    p1 = np.asarray(p1, float)
    r1 = r0 if r1 is None else r1
    d = p1 - p0
    L = np.linalg.norm(d)
    seg_rings = max(2, int(L / max(min(r0, r1), 1e-3) / 1.6) + 1)
    prof = []
    for i in range(seg_rings + 1):
        t = i / seg_rings
        prof.append((r0 + (r1 - r0) * t, t * L))
    m = revolve(prof, seg, "Y", mat, smooth, cap_bottom=caps, cap_top=caps, name=name)
    m = m.transform(aim_quat(d / max(L, 1e-9)))
    return m.translate(*p0)


def tube_pointlist(points, radii, seg=8, mat="default", smooth=True, caps=True, name=""):
    """Tube through a polyline using parallel-transport frames."""
    pts = np.asarray(points, float)
    radii = np.broadcast_to(np.asarray(radii, float), (len(pts),))
    tangents = []
    for i in range(len(pts)):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == len(pts) - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tangents.append(normalize(t))
    tangents = np.array(tangents)
    # initial frame
    ref = np.array([0.0, 0.0, 1.0])
    if abs(np.dot(ref, tangents[0])) > 0.9:
        ref = np.array([1.0, 0.0, 0.0])
    up = normalize(np.cross(ref, tangents[0]))
    right = normalize(np.cross(tangents[0], up))
    verts, rows, idx = [], [], 0
    for i, (p, t, r) in enumerate(zip(pts, tangents, radii)):
        # parallel transport
        if i > 0:
            up = normalize(up - np.dot(up, t) * t)
            right = normalize(np.cross(t, up))
        row = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            v = p + up * (math.cos(a) * r) + right * (math.sin(a) * r)
            verts.append(v)
            row.append(idx)
            idx += 1
        row.append(row[0])
        rows.append(row)
    tris = _quad_grid(rows)
    if caps:
        for row_i, flip in ((0, False), (len(rows) - 1, True)):
            c = len(verts)
            verts.append(pts[row_i])
            for k in range(seg):
                a, b = rows[row_i][k], rows[row_i][k + 1]
                tris.append((c, b, a) if not flip else (c, a, b))
    m = Mesh(np.array(verts), np.array(tris, np.int32), [mat] * len(tris), np.array([smooth] * len(tris)), name)
    return _orient_outward(m)


def extrude(poly2d, thickness, mat="default", smooth=False, bevel=0.0, name=""):
    """Extrude a 2D polygon (list of (x,y)) along +Z, centred on z=0."""
    poly = np.asarray(poly2d, float)
    n = len(poly)
    if abs(_signed_area(poly)) < 1e-9:
        raise ValueError("degenerate polygon")
    if _signed_area(poly) < 0:
        poly = poly[::-1]
    half = thickness * 0.5
    if bevel <= 0:
        verts = np.vstack([np.column_stack([poly, np.full(n, -half)]), np.column_stack([poly, np.full(n, half)])])
        tris = []
        for i in range(n):
            j = (i + 1) % n
            tris.append((i, j, n + j))
            tris.append((i, n + j, n + i))
        # caps via fan (polygons are kept convex-ish)
        cx = poly.mean(axis=0)
        verts = np.vstack([verts, [cx[0], cx[1], half], [cx[0], cx[1], -half]])
        cf, cb = 2 * n, 2 * n + 1
        for i in range(n):
            j = (i + 1) % n
            tris.append((cf, n + i, n + j))
            tris.append((cb, j, i))
    else:
        b = min(bevel, abs(half) * 0.9)
        # inner offset polygon
        centre = poly.mean(axis=0)
        inner2 = poly + (normalize(centre - poly) * b)[:, :]
        verts = np.vstack(
            [
                np.column_stack([poly, np.full(n, -half)]),
                np.column_stack([inner2, np.full(n, -half + b)]),
                np.column_stack([inner2, np.full(n, half - b)]),
                np.column_stack([poly, np.full(n, half)]),
            ]
        )
        tris = []
        for ring in (0, 1, 2):
            for i in range(n):
                j = (i + 1) % n
                a, bb = ring * n + i, ring * n + j
                c, d = (ring + 1) * n + j, (ring + 1) * n + i
                tris.append((a, bb, c))
                tris.append((a, c, d))
        cx = poly.mean(axis=0)
        verts = np.vstack([verts, [cx[0], cx[1], half], [cx[0], cx[1], -half]])
        cf, cb = 4 * n, 4 * n + 1
        for i in range(n):
            j = (i + 1) % n
            tris.append((cf, 3 * n + i, 3 * n + j))
            tris.append((cb, j, i))
    return Mesh(np.array(verts), np.array(tris, np.int32), [mat] * len(tris), np.array([smooth] * len(tris)), name)


def _signed_area(poly):
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def quad_strip(points_top, points_bottom, mat="default", smooth=False, name=""):
    """Bridge two equal-length polylines into a ribbon."""
    top = np.asarray(points_top, float)
    bot = np.asarray(points_bottom, float)
    n = len(top)
    verts = np.vstack([top, bot])
    tris = []
    for i in range(n - 1):
        tris.append((i, i + 1, n + i + 1))
        tris.append((i, n + i + 1, n + i))
    return Mesh(verts, np.array(tris, np.int32), [mat] * len(tris), np.array([smooth] * len(tris)), name)


def plane(w, h, nu=1, nv=1, mat="default", smooth=False, warp=None, name=""):
    def fn(uu, vv):
        return ((uu - 0.5) * w, (vv - 0.5) * h, 0.0)

    m = _surface(fn, nu, nv, mat, smooth, close_u=False, name=name)
    if warp is not None:
        m.verts = np.asarray(warp(m.verts), float)
    return m


def sphere_patch(r, u0, u1, v0, v1, nu=10, nv=8, mat="default", smooth=True, center=(0, 0, 0), name=""):
    """Spherical band, angles in radians (u around Y, v from -pi/2..pi/2)."""

    def fn(uu, vv):
        u = u0 + (u1 - u0) * uu
        v = v0 + (v1 - v0) * vv
        return (r * math.cos(v) * math.sin(u), r * math.sin(v), r * math.cos(v) * math.cos(u))

    m = _surface(fn, nu, nv, mat, smooth, close_u=False, name=name)
    return m.translate(*center)


def face_normals(verts, tris):
    a = verts[tris[:, 0]]
    b = verts[tris[:, 1]]
    c = verts[tris[:, 2]]
    return normalize(np.cross(b - a, c - a))


def vertex_normals(verts, tris):
    n = np.zeros_like(verts)
    fn = np.cross(verts[tris[:, 1]] - verts[tris[:, 0]], verts[tris[:, 2]] - verts[tris[:, 0]])
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    return normalize(n)
