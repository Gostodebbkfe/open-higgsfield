"""Bryan — procedural 3D character (mesh + rig + materials).

Design source: referencesbryan-approved-style.png (approved visual reference).
Everything here is real geometry: no sprites, no billboards, no images on planes.
The builder returns named meshes with their skin binding, so the same data feeds
the GLB export and the software previews.

The face is anchored to the *actual* head surface: `probe()` measures the skull
mesh at build time, so eyes, brows, nose and mouth always sit on the skin instead
of floating in front of it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .mesh import (
    Mesh,
    _orient_outward,
    _surface,
    aim_quat,
    box,
    capsule_between,
    extrude,
    merge,
    normalize,
    quad_strip,
    revolve,
    smoothstep,
    superellipsoid,
    tube_pointlist,
)
from .render import Material, MaterialLib
from .rig import Joint, Skeleton, Skin, chain_weights, rigid_weights

# --------------------------------------------------------------------------- #
# proportions
# --------------------------------------------------------------------------- #
P = {
    # semi-chibi proportions taken off the approved sheet:
    # head+hair ~29% of height, torso ~38%, legs ~31%
    "ankle_y": 0.085,
    "knee_y": 0.265,
    "crotch_y": 0.520,
    "hip_y": 0.590,
    "hem_y": 0.618,
    "chest_y": 0.920,
    "shoulder_y": 1.030,
    "neck_y": 1.072,
    "elbow_y": 0.790,
    "wrist_y": 0.588,
    "head_c": np.array([0.0, 1.330, 0.010]),
    "head_r": np.array([0.168, 0.205, 0.180]),
    "leg_x": 0.086,
    "arm_x": 0.180,
}
HEAD_C = P["head_c"]
HEAD_R = P["head_r"]

# filled by build_bryan() from the real mesh ---------------------------------- #
A = {
    "eye": np.array([0.062, 1.432, 0.138]),
    "brow": np.array([0.062, 1.482, 0.158]),
    "nose": np.array([0.0, 1.388, 0.152]),
    "mouth": np.array([0.0, 1.318, 0.142]),
    "ear": np.array([0.143, 1.402, -0.008]),
}


def materials() -> MaterialLib:
    lib = MaterialLib()
    lib.add(
        Material("skin", "#d4845a", 0.55),
        Material("skin_hot", "#c06a40", 0.58),
        Material("ear_inner", "#a95b3d", 0.68),
        Material("lip", "#a05a45", 0.5),
        Material("lip_inner", "#7e3c2c", 0.28),
        Material("lash", "#241713", 0.46),
        Material("hair", "#2c1d15", 0.5),
        Material("hair_hi", "#503523", 0.48),
        Material("hair_deep", "#1b120e", 0.58),
        Material("brow", "#3b271b", 0.68),
        Material("brow_deep", "#1a0f09", 0.92, specular=0.05),
        Material("shoe_dark", "#2b2c35", 0.62),
        Material("eye_white", "#f7f2e8", 0.3),
        Material("iris", "#3a2111", 0.30),
        Material("pupil", "#0c0806", 0.2),
        Material("eye_shine", "#ffffff", 0.05, emissive="#ffffff", emissive_strength=0.6),
        Material("mouth_dark", "#3a1613", 0.62),
        Material("teeth", "#f2ece0", 0.33),
        Material("tongue", "#8c4034", 0.40),
        Material("hoodie", "#23303f", 0.84),
        Material("hoodie_dark", "#18222e", 0.87),
        Material("hoodie_band", "#2a3749", 0.9),
        Material("string", "#d9d7ce", 0.72),
        Material("pants", "#8a7046", 0.85),
        Material("pants_dark", "#6e5834", 0.87),
        Material("pants_band", "#6a5330", 0.9),
        Material("shoe_black", "#e8e3d6", 0.66),   # upper: claro (referência)
        Material("shoe_white", "#f8f5ec", 0.52),   # bico/entressola
        Material("sole", "#f4f0e3", 0.50),
        Material("metal", "#9aa0a6", 0.35, metallic=0.9),
    )
    return lib


# --------------------------------------------------------------------------- #
# skeleton (anchors come from the mesh)
# --------------------------------------------------------------------------- #
def skeleton() -> Skeleton:
    eye, brow, mouth = A["eye"], A["brow"], A["mouth"]
    J = [
        Joint("root", (0.0, 0.0, 0.0), None),
        Joint("hips", (0.0, P["hip_y"], 0.0), "root"),
        Joint("spine", (0.0, 0.720, 0.0), "hips"),
        Joint("chest", (0.0, 0.880, 0.0), "spine"),
        Joint("neck", (0.0, P["neck_y"], 0.0), "chest"),
        Joint("head", (0.0, 1.170, 0.0), "neck"),
        Joint("jaw", (0.0, float(A["mouth"][1]) + 0.052, -0.042), "head"),
        Joint("eye.L", tuple(eye), "head", category="face"),
        Joint("eye.R", tuple(eye * np.array([-1, 1, 1])), "head", category="face"),
        Joint("lid_up.L", tuple(eye), "head", category="face"),
        Joint("lid_up.R", tuple(eye * np.array([-1, 1, 1])), "head", category="face"),
        Joint("lid_low.L", tuple(eye), "head", category="face"),
        Joint("lid_low.R", tuple(eye * np.array([-1, 1, 1])), "head", category="face"),
        Joint("brow.L", tuple(brow), "head", category="face"),
        Joint("brow.R", tuple(brow * np.array([-1, 1, 1])), "head", category="face"),
        Joint("mouth_corner.L", (0.036, mouth[1] + 0.002, mouth[2] - 0.010), "head", category="face"),
        Joint("mouth_corner.R", (-0.036, mouth[1] + 0.002, mouth[2] - 0.010), "head", category="face"),
        Joint("mouth_up", (0.0, mouth[1] + 0.012, mouth[2]), "head", category="face"),
        Joint("mouth_lo", (0.0, mouth[1] - 0.012, mouth[2]), "jaw", category="face"),
        Joint("shoulder.R", (0.052, P["shoulder_y"] - 0.012, 0.0), "chest"),
        Joint("upperarm.R", (P["arm_x"] * 0.58, P["shoulder_y"], 0.0), "shoulder.R"),
        Joint("forearm.R", (P["arm_x"] * 0.92, P["elbow_y"], 0.014), "upperarm.R"),
        Joint("hand.R", (P["arm_x"] * 1.05, P["wrist_y"], 0.022), "forearm.R"),
        Joint("shoulder.L", (-0.052, P["shoulder_y"] - 0.012, 0.0), "chest"),
        Joint("upperarm.L", (-P["arm_x"] * 0.58, P["shoulder_y"], 0.0), "shoulder.L"),
        Joint("forearm.L", (-P["arm_x"] * 0.92, P["elbow_y"], 0.014), "upperarm.L"),
        Joint("hand.L", (-P["arm_x"] * 1.05, P["wrist_y"], 0.022), "forearm.L"),
        Joint("thigh.R", (P["leg_x"], P["hip_y"], 0.0), "hips"),
        Joint("shin.R", (P["leg_x"] + 0.002, P["knee_y"], 0.008), "thigh.R"),
        Joint("foot.R", (P["leg_x"] + 0.002, P["ankle_y"], 0.012), "shin.R"),
        Joint("toe.R", (P["leg_x"] + 0.002, 0.042, 0.120), "foot.R"),
        Joint("thigh.L", (-P["leg_x"], P["hip_y"], 0.0), "hips"),
        Joint("shin.L", (-P["leg_x"] - 0.002, P["knee_y"], 0.008), "thigh.L"),
        Joint("foot.L", (-P["leg_x"] - 0.002, P["ankle_y"], 0.012), "shin.L"),
        Joint("toe.L", (-P["leg_x"] - 0.002, 0.042, 0.120), "foot.L"),
    ]
    # finger chains: 3 phalanges per digit, parenting hand -> f1_1 -> f1_2 -> f1_3
    for side in ("R", "L"):
        _, segs = hand_layout(side)
        heads = {}
        order = []
        for bone, p0, p1, _r0, _r1 in segs:
            heads[bone] = p0
            order.append(bone)
        for bone, p0, _p1, _r0, _r1 in segs:
            digit = bone.split(".")[0]
            k = int(digit[-1])
            if k == 1:
                parent = f"hand.{side}"
            else:
                parent = f"{digit[:-1]}{k - 1}.{side}"
            J.append(Joint(bone, tuple(heads[bone]), parent, category="hand"))
    return Skeleton(J)


@dataclass
class Part:
    mesh: Mesh
    bones: list
    custom: object = None
    power: float = 4.0


def side_sign(side):
    return 1.0 if side == "R" else -1.0


def probe_surface(mesh: Mesh, x, y, rad=0.018):
    """Front-of-face depth at (x, y) — measured, never guessed."""
    v = mesh.verts
    m = (np.abs(v[:, 0] - x) < rad) & (np.abs(v[:, 1] - y) < rad) & (v[:, 2] > 0.0)
    if not m.any():
        m = (np.abs(v[:, 0] - x) < rad * 3) & (np.abs(v[:, 1] - y) < rad * 3) & (v[:, 2] > 0)
    return float(v[m, 2].max()) if m.any() else 0.15


# --------------------------------------------------------------------------- #
# head
# --------------------------------------------------------------------------- #
def _head_warp(v):
    """Local-space shaping of the head blob (v centred on HEAD_C)."""
    r = HEAD_R
    p = v.copy()
    u = p / r
    x, y, z = u[:, 0], u[:, 1], u[:, 2]
    t = np.clip(-y, 0, 1)                       # 0 crown .. 1 chin
    front = np.clip(z, 0.0, 1.0)
    # jaw: strong taper to a small chin
    p[:, 0] *= 1.0 - 0.40 * t**1.55
    p[:, 2] *= 1.0 - 0.18 * t**2.0
    # chin pushed forward, small ball
    p[:, 2] += 0.020 * front * np.clip((-y - 0.34) / 0.5, 0, 1) ** 1.5
    # cheekbones
    cheek = np.exp(-(((y + 0.22) / 0.24) ** 2 + ((np.abs(x) - 0.58) / 0.30) ** 2))
    p[:, 2] += 0.014 * cheek * front
    # flat facial plane
    p[:, 2] -= 0.014 * front * np.clip((y + 0.02) / 0.5, 0, 1) * smoothstep(0.0, 0.85, front)
    # muzzle (nose/mouth plane) sits slightly forward
    muz = np.exp(-(((y + 0.42) / 0.24) ** 2 + (x / 0.42) ** 2))
    p[:, 2] += 0.011 * muz * front
    # brow ridge
    brow = np.exp(-(((y - 0.30) / 0.11) ** 2 + ((np.abs(x) - 0.40) / 0.44) ** 2))
    p[:, 2] += 0.007 * brow * front
    # eye sockets: recess so the eyeballs sit in the face, not on it
    socket = np.exp(-(((y + 0.02) / 0.19) ** 2 + ((np.abs(x) - 0.50) / 0.26) ** 2))
    p[:, 2] -= 0.020 * socket * smoothstep(0.05, 0.6, front)
    # squared jaw corners
    corner = np.exp(-(((y + 0.50) / 0.20) ** 2 + ((np.abs(x) - 0.50) / 0.26) ** 2))
    p[:, 0] += np.sign(p[:, 0]) * 0.008 * corner
    # cranium: fuller at the back and top
    p[:, 2] -= 0.010 * np.clip(-z, 0, 1)
    p[:, 1] += 0.010 * np.clip(y, 0, 1) ** 2
    return p


def head_mesh():
    return superellipsoid(
        HEAD_R[0], HEAD_R[1], HEAD_R[2],
        u=26, v=20, e1=0.86, e2=0.84, center=HEAD_C, mat="skin", smooth=False, warp=_head_warp,
    )


def ear_mesh(side):
    s = side_sign(side)
    e = A["ear"]
    outer = superellipsoid(0.019, 0.050, 0.036, u=13, v=9, e1=0.84, e2=0.72, mat="skin", smooth=True)
    outer = outer.rotate((0, 0, 1), -12).rotate((0, 1, 0), 16).translate(s * e[0], e[1], e[2])
    inner = superellipsoid(0.008, 0.030, 0.019, u=11, v=8, e1=0.86, e2=0.82, mat="ear_inner", smooth=True)
    inner = inner.rotate((0, 0, 1), -12).rotate((0, 1, 0), 16).translate(s * (e[0] + 0.008), e[1], e[2])
    return merge(outer, inner, name="ear")


def nose_mesh():
    n = A["nose"]
    base = superellipsoid(0.019, 0.023, 0.017, u=12, v=9, e1=0.76, e2=0.76, mat="skin", smooth=True)
    base = base.rotate((1, 0, 0), 6).translate(0.0, n[1], n[2] + 0.001)
    tip = superellipsoid(0.014, 0.011, 0.014, u=10, v=8, e1=0.72, e2=0.72, mat="skin_hot", smooth=True)
    tip = tip.translate(0.0, n[1] - 0.008, n[2] + 0.010)
    nos = merge(
        superellipsoid(0.005, 0.004, 0.004, u=8, v=6, e1=0.9, e2=0.9, mat="mouth_dark", smooth=True).translate(0.010, n[1] - 0.014, n[2] + 0.012),
        superellipsoid(0.005, 0.004, 0.004, u=8, v=6, e1=0.9, e2=0.9, mat="mouth_dark", smooth=True).translate(-0.010, n[1] - 0.014, n[2] + 0.012),
    )
    return merge(base, tip, nos, name="nose")


def make_surface_probe(mesh: Mesh):
    """z(x, y) of the front of the face, by ray-casting down +Z."""
    A_ = mesh.verts[mesh.tris[:, 0]]
    B_ = mesh.verts[mesh.tris[:, 1]]
    C_ = mesh.verts[mesh.tris[:, 2]]
    den = (B_[:, 0] - A_[:, 0]) * (C_[:, 1] - A_[:, 1]) - (C_[:, 0] - A_[:, 0]) * (B_[:, 1] - A_[:, 1])
    ok = np.abs(den) > 1e-12

    def probe(x, y):
        w0 = ((B_[:, 0] - x) * (C_[:, 1] - y) - (C_[:, 0] - x) * (B_[:, 1] - y)) / den
        w1 = ((C_[:, 0] - x) * (A_[:, 1] - y) - (A_[:, 0] - x) * (C_[:, 1] - y)) / den
        w2 = 1.0 - w0 - w1
        m = ok & (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
        if not m.any():
            return None
        z = w0[m] * A_[m, 2] + w1[m] * B_[m, 2] + w2[m] * C_[m, 2]
        return float(z.max())

    return probe


PROBE = None


def face_z(x, y):
    z = PROBE(x, y) if PROBE is not None else None
    if z is None:
        z = probe_surface(_HEAD_MESH_CACHE[0], x, y, rad=0.03)
    return z


def almond(n, w, h, pinch=0.42, cx=0.0, cy=0.0):
    """Almond (lens) outline: pinched at the corners, like an eye opening."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        c = math.cos(a)
        s_ = math.sin(a)
        pts.append((cx + w * c, cy + h * s_ * (pinch + (1 - pinch) * abs(s_))))
    return np.array(pts)


def brow_outline(w, h, side=1, n=14):
    """Angular tapered brow bar: thin low inner end, thick middle, sharp outer tip."""
    top, bot = [], []
    for i in range(n):
        u = -1.0 + 2.0 * i / (n - 1)
        # centre line rises slightly toward the outer end, with a soft peak at 60%
        cy = (-0.16 + 0.34 * (u + 1) / 2 - 0.10 * math.exp(-((u - 0.25) / 0.55) ** 2)) * h
        th = (0.50 + 0.50 * math.exp(-((u - 0.18) / 0.66) ** 2)) * h
        if abs(u) > 0.86:
            th *= max(0.18, 1.0 - (abs(u) - 0.86) / 0.14 * 0.75)
        top.append((u * w, cy + th * 0.5))
        bot.append((u * w, cy - th * 0.5))
    pts = top + bot[::-1]
    return np.array([(x * side, y) for x, y in pts])


def face_disc(center, outline, offset, bulge=0.0, rings=4, mat="skin", smooth=True, shift=(0.0, 0.0)):
    """Disc conforming to the face surface, with an arbitrary outline."""
    cx, cy = center[0] + shift[0], center[1] + shift[1]
    n = len(outline)
    verts = []
    rows = []
    verts.append((cx, cy, face_z(cx, cy) + offset + bulge))
    idx = 1
    for r_i in range(1, rings + 1):
        r = r_i / rings
        row = []
        for i in range(n):
            ox, oy = outline[i]
            x = cx + ox * r
            y = cy + oy * r
            z = face_z(x, y) + offset + bulge * (1.0 - r * r) * 0.85
            verts.append((x, y, z))
            row.append(idx)
            idx += 1
        rows.append(row + [row[0]])
    tris = []
    for i in range(n):
        tris.append((0, rows[0][i], rows[0][i + 1]))
    for j in range(len(rows) - 1):
        for i in range(n):
            a, b = rows[j][i], rows[j][i + 1]
            c, d = rows[j + 1][i + 1], rows[j + 1][i]
            tris += [(a, b, c), (a, c, d)]
    return Mesh(np.array(verts), np.array(tris, np.int32), [mat] * len(tris), np.array([smooth] * len(tris)), "disc")


def face_band(center, lower, upper, offset, mat="skin", n=20, off_fn=None):
    """Quad strip between two curves (used for eyelids)."""
    cx = center[0]
    verts, rows = [], []
    idx = 0
    for i in range(n + 1):
        u = i / n
        x = lower[0] + (lower[1] - lower[0]) * u
        y_lo = lower[2](u)
        y_hi = upper[2](u)
        col = []
        for j in range(5):
            v = j / 4
            y = y_lo + (y_hi - y_lo) * v
            off = offset if off_fn is None else off_fn(u, v)
            verts.append((x, y, face_z(x, y) + off))
            col.append(idx)
            idx += 1
        rows.append(col)
    tris = []
    for i in range(n):
        for j in range(3):
            a, b = rows[i][j], rows[i][j + 1]
            c, d = rows[i + 1][j + 1], rows[i + 1][j]
            tris += [(a, b, c), (a, c, d)]
    return Mesh(np.array(verts), np.array(tris, np.int32), [mat] * len(tris), np.array([True] * len(tris)), "band")


def eye_meshes(side):
    """Flat-style cartoon eye: sclera decal + iris dome + pupil + catchlight."""
    s = side_sign(side)
    e = A["eye"]
    cx, cy = s * e[0], e[1]
    w, h = 0.0430, 0.0280
    def lid_y(x):
        t = np.clip(np.abs((np.asarray(x, float) - cx) / 0.0480), 0.0, 1.0)
        return cy + 0.0035 + 0.0090 * (1.0 - t * t)

    def clip(mesh, back=0.0004):
        """Trim a decal along the lid edge so nothing shows above the lash."""
        v = mesh.verts.copy()
        v[:, 1] = np.minimum(v[:, 1], lid_y(v[:, 0]) - back)
        return Mesh(v, mesh.tris, mesh.mats, mesh.smooth, mesh.name)

    sclera = face_disc((cx, cy), almond(30, w, h), 0.0062 * FS, bulge=0.0018, rings=4, mat="eye_white")
    iris = face_disc((cx - s * 0.0015, cy - 0.0010), almond(26, 0.0206, 0.0214, pinch=0.86), 0.0092 * FS,
                     bulge=0.0020, rings=3, mat="iris")
    pupil = face_disc((cx - s * 0.0015, cy - 0.0010), almond(22, 0.0106, 0.0110, pinch=0.9), 0.0112 * FS,
                      bulge=0.0012, rings=2, mat="pupil")
    shine = face_disc((cx - s * 0.0015 + s * 0.0068, cy + 0.0060), almond(14, 0.0039, 0.0041, pinch=0.95), 0.0128 * FS,
                      bulge=0.0008, rings=2, mat="eye_shine")
    shine2 = face_disc((cx - s * 0.0015 - s * 0.0062, cy - 0.0064), almond(12, 0.0019, 0.0020, pinch=0.95), 0.0126 * FS,
                       bulge=0.0006, rings=2, mat="eye_shine")
    iris, pupil, shine, shine2 = (clip(m) for m in (iris, pupil, shine, shine2))
    return merge(clip(sclera), iris, pupil, shine, shine2, name="eye")


def lid_meshes(side):
    """Upper lid (skin band + dark lash line) and lower lid, conforming to the face."""
    s = side_sign(side)
    e = A["eye"]
    cx, cy = s * e[0], e[1]
    w, h = 0.0480, 0.0315
    x0, x1 = cx - w, cx + w

    def top_curve(u):
        x = (u - 0.5) * 2.0                      # -1..1
        return cy + 0.0035 + 0.0090 * (1 - x * x)

    def lid_top(u):
        x = (u - 0.5) * 2.0
        return cy + 0.0245 - 0.007 * (x * x)

    upper_skin = face_band((cx, cy), (x0, x1, top_curve), (x0, x1, lid_top), 0.0064 * FS, mat="skin")

    # lash: thin line riding the lid edge, thinning out towards both corners
    def lash_thick(u):
        x = (u - 0.5) * 2.0
        return 0.0034 * max(0.0, 1.0 - abs(x) ** 2.0) ** 0.60

    lx0, lx1 = cx - 0.0448, cx + 0.0448          # stop just before the eye corners
    lash = face_band((cx, cy), (lx0, lx1, lambda u: top_curve(u) - lash_thick(u) - 0.0004),
                     (lx0, lx1, lambda u: top_curve(u) + lash_thick(u) * 0.30 + 0.0004),
                     0.0096 * FS, mat="lash", n=28)
    upper = merge(upper_skin, lash, name="lid_up")

    def low_band_top(u):
        x = (u - 0.5) * 2.0
        return cy - 0.0215 + 0.004 * (x * x)

    def low_band_bot(u):
        x = (u - 0.5) * 2.0
        return cy - 0.052 + 0.010 * (x * x)

    low = face_band((cx, cy), (cx - w, cx + w, low_band_bot), (cx - w, cx + w, low_band_top), 0.0060 * FS, mat="skin")
    return upper, low


def brow_mesh(side):
    s = side_sign(side)
    b = A["brow"]
    poly = brow_outline(0.0272, 0.0128, side=s)
    m = face_disc((s * b[0], b[1]), poly, 0.0082 * FS, bulge=0.0014, rings=3, mat="brow", smooth=False)
    # slight tilt about the brow's own anchor (outer end a touch higher)
    ang = s * 3.0
    m = m.translate(-s * b[0], -b[1], 0).rotate((0, 0, 1), ang).translate(s * b[0], b[1], 0)
    return m


def mouth_meshes():
    """Lip band + dark mouth backing plate, both conforming to the face.

    The backing plate is wider than the lip opening but slightly *behind* the
    lip surface, so a closed mouth hides it and an open mouth reveals a dark
    interior instead of lit skin or a hollow lip tube.
    """
    m = A["mouth"]
    cx, cy = m[0], m[1]
    n = 26
    outer = almond(n, 0.0320, 0.0092, pinch=0.55)
    inner = almond(n, 0.0240, 0.0019, pinch=0.66)
    verts, tris = [], []
    # lips: outer ring on the skin -> gently raised ring -> inner edge (nearly flush)
    for pts, off in ((outer, 0.0012), (outer * 0.86, 0.0019), (inner, 0.0006)):
        for (ox, oy) in pts:
            x, y = cx + ox, cy + oy
            verts.append((x, y, face_z(x, y) + off))
    for j2 in range(2):
        a0, b0 = j2 * n, (j2 + 1) * n
        for i2 in range(n):
            k2 = (i2 + 1) % n
            tris += [(a0 + i2, a0 + k2, b0 + k2), (a0 + i2, b0 + k2, b0 + i2)]
    mats = ["skin"] * n + ["lip_inner"] * n + ["lip"] * n
    lips = Mesh(np.array(verts), np.array(tris, np.int32), mats,
                np.array([True] * len(tris)), "lips")

    # backing plate: dark, wider than the opening, just below the lip surface
    plate_pts = almond(n, 0.0272, 0.0070, pinch=0.70)
    pv, rows = [], []
    for scale, dz in ((1.00, 0.0002), (0.55, 0.0006), (0.0, 0.0008)):
        if scale == 0.0:
            pv.append((cx, cy, face_z(cx, cy) + dz))
            rows.append([len(pv) - 1])
            continue
        row = []
        for (ox, oy) in plate_pts:
            x, y = cx + ox * scale, cy + oy * scale
            row.append(len(pv))
            pv.append((x, y, face_z(x, y) + dz))
        rows.append(row)
    pt = []
    for a, b in ((rows[0], rows[1]), (rows[1], rows[2])):
        for i2 in range(n):
            k2 = (i2 + 1) % n
            if len(b) == 1:
                pt.append((a[i2], a[k2], b[0]))
            else:
                pt += [(a[i2], a[k2], b[k2]), (a[i2], b[k2], b[i2])]
    plate = Mesh(np.array(pv), np.array(pt, np.int32), ["mouth_dark"] * len(pt),
                 np.array([True] * len(pt)), "mouth_plate")
    return lips, plate

# --------------------------------------------------------------------------- #
# hair
# --------------------------------------------------------------------------- #
def hairline_t(az):
    """Height of the hairline at azimuth `az` (0 = front, pi = back), in head radii."""
    a = math.degrees(az) % 360.0
    front = 1.0 - min(abs(((a + 180) % 360) - 180) / 90.0, 1.0)
    back = 1.0 - min(abs(a - 180) / 90.0, 1.0)
    t = -0.13 + 0.74 * front**1.5 - 0.46 * back**1.05
    t -= 0.03 * math.exp(-((a / 24.0) ** 2))
    # choppy fringe: the rim dips into spikes across the forehead
    t -= 0.045 * front**1.4 * (0.5 + 0.5 * math.sin(math.radians(a * 7.0 + 20.0)))
    return t


def skull_dir(az, el):
    return np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])


def skull_point(az, el, k=1.0):
    return HEAD_C + HEAD_R * skull_dir(az, el) * k


def _sp(x, e):
    return math.copysign(abs(x) ** e, x) if abs(x) > 1e-12 else 0.0


def head_param_point(az, t, offset=0.0):
    """Exact point on the head's superellipsoid at azimuth `az`, height t=y/ry."""
    e1, e2 = 0.86, 0.84
    sv = _sp(abs(t), 1.0 / e1)
    sv = math.copysign(sv, t)
    cv = math.sqrt(max(1.0 - sv * sv, 0.0))
    u = math.pi * 0.5 - az
    c = _sp(math.cos(u), e2)
    s_ = _sp(math.sin(u), e2)
    local = HEAD_R * np.array([_sp(cv, e1) * c, _sp(sv, e1), _sp(cv, e1) * s_])
    w = _head_warp(local[None, :])[0]
    n = normalize(local / (HEAD_R**2))
    return HEAD_C + w + n * offset


def skull_surface(az, t, offset=0.0):
    return head_param_point(az, t, offset)


def hair_cap():
    """Shell that hides the scalp: hugs the warped skull from the hairline up."""
    def fn(u, v):
        az = u * 2 * math.pi
        t0 = hairline_t(az)
        t = t0 + (1.0 - t0) * (1.0 - (1.0 - v) ** 1.55)
        t = min(t, 0.995)
        return skull_surface(az, t, 0.020)

    def fn_inner(u, v):
        az = u * 2 * math.pi
        t0 = hairline_t(az)
        t = t0 + (1.0 - t0) * (1.0 - (1.0 - v) ** 1.55)
        t = min(t, 0.995)
        return skull_surface(az, t, -0.004)

    cap = _surface(fn, 36, 10, "hair", True, close_u=True, pole_top=True)
    inner = _surface(fn_inner, 36, 10, "hair_deep", True, close_u=True, pole_top=True)
    rim = quad_strip(cap.verts[:36], inner.verts[:36], mat="hair_deep", smooth=False)
    return merge(cap, inner, rim, name="hair_cap")


def hair_clump(az_deg, el_deg, length, width, thick, bend, mat="hair", lift=1.0, twist=0.0):
    hsc = HEAD_R[0] / 0.143
    length, width, thick = length * hsc, width * hsc, thick * hsc
    az, el = math.radians(az_deg), math.radians(el_deg)
    base = skull_surface(az, math.sin(el), 0.014)
    d = skull_dir(az, el)
    nrm = normalize(d / HEAD_R)
    up = np.array([0.0, 1.0, 0.0])
    grow = normalize(nrm * 0.62 + up * (0.38 * lift) + np.array([0, 0.10, 0]))
    tip = base + grow * length + up * (bend * length)
    ctrl = base + grow * (length * 0.55) + up * (bend * length * 0.30)
    ts = [0.0, 0.30, 0.58, 0.84, 1.0]
    wf = [1.0, 1.07, 0.86, 0.44, 0.04]
    tf = [1.0, 1.0, 0.92, 0.52, 0.05]
    pts = [(1 - t) ** 2 * base + 2 * (1 - t) * t * ctrl + t**2 * tip for t in ts]
    tans = []
    for i in range(len(pts)):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        tans.append(normalize(tg))
    side = normalize(np.cross(tans[0], up))
    if np.linalg.norm(side) < 0.2:
        side = normalize(np.cross(tans[0], np.array([0.0, 0.0, 1.0])))
    rings = []
    for i, (p, tg, w, th) in enumerate(zip(pts, tans, wf, tf)):
        side = normalize(side - np.dot(side, tg) * tg)
        front = normalize(np.cross(side, tg))
        ww = width * 0.5 * w
        tt = thick * 0.5 * th
        ang = twist * i
        sx = side * math.cos(ang) + front * math.sin(ang)
        fz = front * math.cos(ang) - side * math.sin(ang)
        rings.append([p - sx * ww - fz * tt, p + sx * ww - fz * tt, p + sx * ww + fz * tt, p - sx * ww + fz * tt])
    verts = np.array([v for ring in rings for v in ring] + [tip])
    tip_i = len(verts) - 1
    tris, mats = [(0, 2, 1), (0, 3, 2)], ["hair_deep", "hair_deep"]
    nf = ["hair_deep", mat, mat, "hair_deep"]
    for i in range(len(rings) - 1):
        a, b = i * 4, (i + 1) * 4
        for k in range(4):
            k2 = (k + 1) % 4
            tris += [(a + k, a + k2, b + k2), (a + k, b + k2, b + k)]
            mats += [nf[k], nf[k]]
    last = (len(rings) - 1) * 4
    for k in range(4):
        k2 = (k + 1) % 4
        tris.append((last + k, last + k2, tip_i))
        mats.append(nf[k])
    m = Mesh(verts, np.array(tris, np.int32), mats, np.array([False] * len(tris)), "clump")
    return _orient_outward(m)


def _hair_layers():
    """(az, el, length, width, thick, bend, mat, lift, twist) — layered locks."""
    out = []
    # crown layer: big angular chunks sweeping up and back
    crown = [(0, 78, 0.105, 0.130, 0.070, 0.46, "hair_hi", 1.05, 0.14),
             (38, 74, 0.100, 0.125, 0.068, 0.44, "hair", 1.05, -0.12),
             (-38, 74, 0.100, 0.125, 0.068, 0.44, "hair_hi", 1.05, -0.12),
             (76, 68, 0.094, 0.120, 0.066, 0.38, "hair", 0.95, 0.12),
             (-76, 68, 0.094, 0.120, 0.066, 0.38, "hair_hi", 0.95, 0.12),
             (114, 62, 0.090, 0.118, 0.066, 0.30, "hair_hi", 0.88, 0.0),
             (-114, 62, 0.090, 0.118, 0.066, 0.30, "hair", 0.88, 0.0),
             (152, 56, 0.086, 0.120, 0.068, 0.22, "hair", 0.82, 0.0),
             (-152, 56, 0.086, 0.120, 0.068, 0.22, "hair_hi", 0.82, 0.0),
             (180, 52, 0.082, 0.122, 0.070, 0.18, "hair", 0.78, 0.0)]
    out += crown
    # second crown tier, smaller chips filling the silhouette
    tier2 = [(20, 88, 0.070, 0.090, 0.055, 0.52, "hair_hi", 1.15, 0.18),
             (-20, 88, 0.070, 0.090, 0.055, 0.52, "hair", 1.15, -0.18),
             (58, 84, 0.068, 0.088, 0.052, 0.44, "hair", 1.1, 0.14),
             (-58, 84, 0.068, 0.088, 0.052, 0.44, "hair_hi", 1.1, -0.14),
             (100, 78, 0.064, 0.086, 0.052, 0.34, "hair_hi", 1.0, 0.1),
             (-100, 78, 0.064, 0.086, 0.052, 0.34, "hair", 1.0, 0.1),
             (140, 72, 0.062, 0.088, 0.054, 0.26, "hair", 0.92, 0.0),
             (-140, 72, 0.062, 0.088, 0.054, 0.26, "hair_hi", 0.92, 0.0)]
    out += tier2
    # mid layer: fans outward around the skull
    mid = [(18, 44, 0.086, 0.112, 0.056, 0.26, "hair", 0.60, 0.22),
           (-18, 44, 0.086, 0.112, 0.056, 0.26, "hair_hi", 0.60, -0.22),
           (58, 42, 0.082, 0.106, 0.054, 0.22, "hair_hi", 0.55, 0.24),
           (-58, 42, 0.082, 0.106, 0.054, 0.22, "hair", 0.55, -0.24),
           (100, 38, 0.078, 0.104, 0.056, 0.16, "hair", 0.48, 0.12),
           (-100, 38, 0.078, 0.104, 0.056, 0.16, "hair_hi", 0.48, -0.12),
           (142, 34, 0.074, 0.106, 0.058, 0.10, "hair_hi", 0.42, 0.0),
           (-142, 34, 0.074, 0.106, 0.058, 0.10, "hair", 0.42, 0.0),
           (180, 32, 0.072, 0.108, 0.058, 0.06, "hair", 0.38, 0.0)]
    out += mid
    # bangs: hang down over the forehead (kept clear of the brows)
    bangs = [(0, 58, 0.054, 0.104, 0.046, -0.10, "hair", -1.92, 0.16),
             (24, 60, 0.052, 0.096, 0.044, -0.09, "hair_hi", -1.88, 0.13),
             (-24, 60, 0.052, 0.096, 0.044, -0.09, "hair", -1.88, -0.13),
             (48, 55, 0.050, 0.092, 0.042, -0.10, "hair", -1.74, 0.10),
             (-48, 55, 0.050, 0.092, 0.042, -0.10, "hair_hi", -1.74, -0.10),
             (70, 47, 0.048, 0.084, 0.040, -0.12, "hair_hi", -1.64, 0.09),
             (-70, 47, 0.048, 0.084, 0.040, -0.12, "hair", -1.64, -0.09)]
    out += bangs
    # sideburns + nape
    side = [(84, -4, 0.050, 0.062, 0.036, -0.55, "hair", 0.15, 0.0),
            (-84, -4, 0.050, 0.062, 0.036, -0.55, "hair", 0.15, 0.0),
            (112, -12, 0.056, 0.082, 0.044, -0.62, "hair_hi", 0.10, 0.0),
            (-112, -12, 0.056, 0.082, 0.044, -0.62, "hair", 0.10, 0.0),
            (146, -20, 0.058, 0.094, 0.048, -0.62, "hair", 0.08, 0.0),
            (-146, -20, 0.058, 0.094, 0.048, -0.62, "hair_hi", 0.08, 0.0),
            (180, -24, 0.056, 0.092, 0.048, -0.60, "hair", 0.05, 0.0)]
    out += side
    return out


def hair_meshes():
    parts = [hair_cap()]
    for c in _hair_layers():
        parts.append(hair_clump(*c))
    return merge(*parts, name="hair")


# --------------------------------------------------------------------------- #
# body
# --------------------------------------------------------------------------- #
def torso_mesh():
    m = superellipsoid(0.186, 0.238, 0.136, u=22, v=15, e1=0.66, e2=0.62, mat="hoodie", smooth=True)
    v = m.verts.copy()
    y = v[:, 1]
    t = np.clip((y + 0.238) / 0.476, 0, 1)
    v[:, 0] *= 1.0 - 0.055 * (1 - t) ** 1.5
    v[:, 2] *= 1.0 - 0.045 * (1 - t) ** 1.6
    v[:, 0] *= 1.0 + 0.075 * np.exp(-(((t - 0.90) / 0.14) ** 2))
    v[:, 2] += 0.012 * np.clip(v[:, 2], 0, None) * np.clip(t - 0.30, 0, 1)
    m = Mesh(v, m.tris, m.mats, m.smooth, "torso").translate(0, 0.845, 0)
    parts = [m]
    # ribbed hem band, straight-walled so it follows the sweater
    band = superellipsoid(0.186, 0.017, 0.136, u=24, v=4, e1=0.22, e2=0.62, mat="hoodie_band", smooth=True)
    parts.append(band.translate(0, P["hem_y"], 0))
    # hood bunched behind the neck
    hood = superellipsoid(0.146, 0.116, 0.100, u=20, v=13, e1=0.66, e2=0.7, mat="hoodie_dark", smooth=True)
    hv = hood.verts.copy()
    hv[:, 1] *= 1.0 + 0.10 * np.clip(-hv[:, 2] / 0.100, 0, 1)
    hood = Mesh(hv, hood.tris, hood.mats, hood.smooth, "hood").rotate((1, 0, 0), -12).translate(0, 0.995, -0.098)
    parts.append(hood)
    collar = revolve([(0.050, -0.030), (0.070, -0.014), (0.076, 0.012), (0.062, 0.034)], seg=22, mat="hoodie_dark", smooth=True)
    collar = collar.scale(1.20, 1.0, 0.90).rotate((1, 0, 0), 4).translate(0, 1.062, -0.004)
    parts.append(collar)
    pocket = extrude(
        [(-0.096, 0.0), (0.096, 0.0), (0.106, 0.100), (-0.106, 0.100)],
        0.020, mat="hoodie_dark", smooth=False, bevel=0.008,
    )
    pocket = pocket.rotate((1, 0, 0), -5).translate(0, 0.672, 0.116)
    parts.append(pocket)
    rim = tube_pointlist([np.array([-0.104, 0.676, 0.135]), np.array([0.0, 0.668, 0.146]),
                          np.array([0.104, 0.676, 0.135])], [0.0060, 0.0064, 0.0060], 7,
                         mat="hoodie_band", smooth=True)
    parts.append(rim)
    for sx in (-1, 1):
        pts = [np.array([sx * 0.026, 1.032, 0.070]), np.array([sx * 0.030, 0.982, 0.098]),
               np.array([sx * 0.033, 0.918, 0.108]), np.array([sx * 0.034, 0.858, 0.110])]
        parts.append(tube_pointlist(pts, [0.0046, 0.0044, 0.0042, 0.0040], 7, mat="string", smooth=True))
        parts.append(capsule_between(np.array([sx * 0.034, 0.858, 0.110]),
                                     np.array([sx * 0.034, 0.836, 0.110]), 0.0058, 0.0050,
                                     seg=8, mat="string", smooth=True))
        parts.append(box((0.008, 0.020, 0.008), center=(sx * 0.030, 1.048, 0.084), mat="string", bevel=0.003))
    return merge(*parts, name="hoodie")


def arm_meshes(side):
    s = side_sign(side)
    sh = np.array([s * P["arm_x"] * 0.58, P["shoulder_y"], 0.0])
    el = np.array([s * P["arm_x"] * 0.92, P["elbow_y"], 0.014])
    wr = np.array([s * P["arm_x"] * 1.05, P["wrist_y"], 0.022])
    cap = superellipsoid(0.060, 0.054, 0.062, u=14, v=10, e1=0.8, e2=0.8, mat="hoodie", smooth=True)
    cap = cap.translate(sh[0] + s * 0.004, sh[1] + 0.004, 0.002)
    pts = [sh + np.array([s * 0.010, 0.020, 0.0]), sh + np.array([s * 0.020, -0.080, 0.004]), el,
           (el + wr) * 0.5, wr]
    radii = [0.074, 0.066, 0.056, 0.050, 0.046]
    sleeve = tube_pointlist(pts, radii, 13, mat="hoodie", smooth=True)
    cuff = revolve([(0.045, -0.015), (0.048, 0.0), (0.045, 0.015)], seg=13, mat="hoodie_band", smooth=True)
    d = normalize(wr - el)
    cuff = cuff.transform(aim_quat(d)).translate(*(wr - d * 0.008))
    arm = merge(cap, sleeve, cuff, name="arm")
    # small outward spread so the arms read free of the torso in silhouette
    arm = arm.translate(-sh[0], -sh[1], 0).rotate((0, 0, 1), s * 7.0).translate(sh[0], sh[1], 0)
    return arm


def hand_layout(side):
    """Relaxed hand hanging by the thigh: palm faces the leg, fingers spread
    front->back (index in front, pinky behind) and hang downwards.

    Returns (palm_box, segments) with segments = [(bone, p0, p1, r0, r1)].
    """
    s = side_sign(side)
    wx = s * P["arm_x"] * 1.05
    wy = P["wrist_y"]
    wz = 0.022
    palm = (np.array([wx, wy - 0.052, wz + 0.004]), (0.050, 0.108, 0.090))
    segs = []
    knuckle_y = wy - 0.072
    # index, middle, ring, pinky (front -> back)
    spreads = [0.030, 0.010, -0.010, -0.029]
    lens = [[0.032, 0.024, 0.018], [0.034, 0.026, 0.019], [0.032, 0.024, 0.018], [0.026, 0.019, 0.015]]
    rads = [[0.0094, 0.0086, 0.0074], [0.0098, 0.0088, 0.0076], [0.0092, 0.0084, 0.0072], [0.0084, 0.0076, 0.0066]]
    # relaxed rest curl: each phalanx tips further forward (+z) and a touch inward,
    # so a hanging hand never looks like a rake. Rigid phalanges, gentle arc.
    curl0 = [11.0, 9.0, 14.0, 20.0]         # deg from vertical, first phalanx
    curlstep = [12.0, 10.0, 14.0, 17.0]     # extra tilt per joint
    for fi in range(4):
        spread = spreads[fi]
        p = np.array([wx + s * 0.002, knuckle_y - abs(spread) * 0.16, wz + 0.004 + spread])
        for k in range(3):
            th = math.radians(curl0[fi] + curlstep[fi] * k)
            d = normalize(np.array([s * (0.030 - abs(spread) * 0.30), -math.cos(th), math.sin(th)]))
            q = p + d * lens[fi][k]
            segs.append((f"f{fi + 1}{k + 1}.{side}", p.copy(), q.copy(), rads[fi][k], rads[fi][k] * 0.90))
            p = q
    # thumb: from the front-inner edge of the palm, down and forward
    tp = np.array([wx - s * 0.006, wy - 0.040, wz + 0.030])
    tlens = [0.030, 0.024, 0.016]
    trads = [0.0112, 0.0100, 0.0086]
    tcurl = [26.0, 42.0, 56.0]              # from vertical, toward +z (grip direction)
    for k in range(3):
        th = math.radians(tcurl[k])
        td = normalize(np.array([-s * 0.16, -math.cos(th), math.sin(th)]))
        q = tp + td * tlens[k]
        segs.append((f"t{k + 1}.{side}", tp.copy(), q.copy(), trads[k], trads[k] * 0.88))
        tp = q
    return palm, segs


def palm_mesh(side):
    palm, _ = hand_layout(side)
    c, (w, h, d) = palm
    m = superellipsoid(w * 0.5, h * 0.5, d * 0.5, u=14, v=10, e1=0.55, e2=0.55, mat="skin", smooth=True)
    m = m.translate(*c)
    # knuckle wedge so the fingers grow out of the palm instead of hanging off it
    wedge = superellipsoid(w * 0.46, 0.030, d * 0.44, u=14, v=8, e1=0.5, e2=0.5, mat="skin", smooth=True)
    m = merge(m, wedge.translate(c[0], c[1] - h * 0.46, c[2] + 0.002), name="palm")
    # wrist cuff end of the sleeve
    s = side_sign(side)
    cuff = revolve([(0.045, -0.010), (0.049, 0.002), (0.045, 0.014)], seg=22, mat="hoodie_band", smooth=True)
    cuff = cuff.scale(1.0, 1.0, 1.12).translate(s * P["arm_x"] * 1.05, P["wrist_y"] + 0.002, 0.020)
    return merge(m, cuff, name="palm")


def finger_meshes(side):
    """[(mesh, bone)] — one tapered segment per phalanx."""
    _, segs = hand_layout(side)
    out = []
    for bone, p0, p1, r0, r1 in segs:
        m = capsule_between(p0, p1, r0, r1, seg=9, mat="skin", smooth=True, caps=True)
        out.append((m, bone))
    return out


def hips_mesh():
    m = superellipsoid(0.158, 0.120, 0.110, u=20, v=13, e1=0.62, e2=0.64, mat="pants", smooth=True)
    m = m.translate(0, 0.612, -0.004)
    waist = superellipsoid(0.152, 0.020, 0.113, u=22, v=4, e1=0.22, e2=0.64, mat="pants_dark", smooth=True)
    waist = waist.translate(0, 0.690, 0)
    return merge(m, waist, name="hips")


def leg_meshes(side):
    s = side_sign(side)
    x = s * P["leg_x"]
    pts = [
        np.array([x, 0.640, 0.000]),
        np.array([x + s * 0.001, 0.470, 0.004]),
        np.array([x + s * 0.002, P["knee_y"], 0.010]),
        np.array([x + s * 0.002, 0.190, 0.012]),
        np.array([x + s * 0.002, 0.130, 0.012]),
    ]
    radii = [0.104, 0.100, 0.090, 0.080, 0.074]
    leg = tube_pointlist(pts, radii, 14, mat="pants", smooth=True)
    # cargo pocket on the outer thigh
    pocket = box((0.022, 0.100, 0.086), center=(s * (P["leg_x"] + 0.076), 0.540, 0.006), mat="pants_dark", bevel=0.010)
    flap = box((0.024, 0.020, 0.092), center=(s * (P["leg_x"] + 0.077), 0.594, 0.006), mat="pants_dark", bevel=0.005)
    cuff = revolve([(0.062, -0.018), (0.066, 0.0), (0.062, 0.018)], seg=14, mat="pants_band", smooth=True)
    cuff = cuff.translate(x + s * 0.002, 0.160, 0.012)
    return merge(leg, pocket, flap, cuff, name="leg")


def _prism_xz(poly_xz, y0, y1, mat, smooth=False, bevel=0.0):
    """Extrude a polygon defined in the XZ plane between two heights."""
    poly = np.asarray(poly_xz, float)
    if _signed_area2(poly[:, [0, 1]]) < 0:
        poly = poly[::-1]
    n = len(poly)
    bottom = np.column_stack([poly, np.full(n, y0)])
    top = np.column_stack([poly, np.full(n, y1)])
    verts = np.vstack([bottom, top])
    tris = []
    for i in range(n):
        j = (i + 1) % n
        tris += [(i, j, n + j), (i, n + j, n + i)]
    cx, cz = poly[:, 0].mean(), poly[:, 1].mean()
    verts = np.vstack([verts, [cx, y0, cz], [cx, y1, cz]])
    cb, ct = 2 * n, 2 * n + 1
    for i in range(n):
        j = (i + 1) % n
        tris += [(cb, j, i), (ct, n + i, n + j)]
    m = Mesh(verts, np.array(tris, np.int32), [mat] * len(tris), np.array([smooth] * len(tris)), "prism")
    return _orient_outward(m)


def _signed_area2(poly):
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def shoe_meshes(side):
    """Black/white high-top: footprint sole, tapered upper, white toe and laces."""
    s = side_sign(side)
    x = s * (P["leg_x"] + 0.002)
    # footprint in local XZ, heel at -Z, toe at +Z
    fp = [
        (-0.044, -0.078), (0.044, -0.078), (0.052, -0.040), (0.054, 0.030),
        (0.046, 0.105), (0.028, 0.140), (-0.028, 0.140), (-0.046, 0.105),
        (-0.054, 0.030), (-0.052, -0.040),
    ]
    fp = [(px, pz + 0.030) for px, pz in fp]
    parts = []
    outsole = _prism_xz([(px * 1.02, pz * 1.01) for px, pz in fp], 0.0, 0.017, mat="shoe_dark", smooth=False)
    parts.append(outsole.translate(x, 0, 0))
    mid = _prism_xz(fp, 0.017, 0.036, mat="sole", smooth=False)
    parts.append(mid.translate(x, 0, 0))
    stripe = _prism_xz([(px * 0.975, pz) for px, pz in fp], 0.036, 0.046, mat="shoe_white", smooth=False)
    parts.append(stripe.translate(x, 0, 0))
    # upper: rounded wedge, toe box lowered
    upper = superellipsoid(0.050, 0.062, 0.118, u=18, v=13, e1=0.5, e2=0.46, mat="shoe_black", smooth=True)
    uv = upper.verts.copy()
    zt = np.clip((uv[:, 2] + 0.118) / 0.236, 0, 1)         # 0 heel -> 1 toe
    uv[:, 1] = uv[:, 1] * (0.78 + 0.22 * (1 - zt) ** 0.8) - 0.014 * zt**2
    uv[:, 0] *= 1.0 - 0.10 * zt**2
    upper = Mesh(uv, upper.tris, upper.mats, upper.smooth, "upper")
    # white toe panel by face position (no extra geometry)
    face_z = upper.verts[upper.tris].mean(axis=1)[:, 2]
    mats = list(upper.mats)
    for i, z in enumerate(face_z):
        if z > 0.124:
            mats[i] = "shoe_white"
    upper = Mesh(upper.verts, upper.tris, mats, upper.smooth, "upper").translate(x, 0.058, 0.036)
    parts.append(upper)
    # lateral accent panel (breaks the off-white mass, references the side stripe)
    side = box((0.005, 0.026, 0.078), center=(x + s * 0.049, 0.058, 0.050),
               mat="shoe_dark", bevel=0.003)
    parts.append(side.rotate((1, 0, 0), 6))
    # ankle collar (low top)
    collar = revolve([(0.048, 0.0), (0.053, 0.026), (0.049, 0.050)], seg=20, mat="shoe_dark", smooth=True)
    collar = collar.scale(1.05, 1.0, 0.92).translate(x, 0.086, -0.030)
    parts.append(collar)
    # tongue
    tongue = box((0.034, 0.056, 0.014), center=(x, 0.104, 0.022), mat="shoe_dark", bevel=0.004)
    parts.append(tongue)
    # lace panel sunk into the instep, then the laces across it
    panel = box((0.046, 0.014, 0.092), center=(x, 0.104, 0.030), mat="shoe_dark", bevel=0.003)
    parts.append(panel.rotate((1, 0, 0), 10))
    for i in range(4):
        t = i / 3.0
        lc = box((0.050, 0.007, 0.008), center=(x, 0.112 + t * 0.016, 0.070 - t * 0.032),
                 mat="shoe_white", bevel=0.002)
        parts.append(lc.rotate((1, 0, 0), 10))
    for sx in (-1, 1):
        for i in range(4):
            t = i / 3.0
            parts.append(superellipsoid(0.0045, 0.0045, 0.0045, u=8, v=6, e1=0.9, e2=0.9,
                                        mat="shoe_dark", smooth=True).translate(
                x + sx * 0.025, 0.110 + t * 0.016, 0.066 - t * 0.032))
    # heel patch
    heel = box((0.052, 0.030, 0.010), center=(x, 0.062, -0.086), mat="shoe_dark", bevel=0.003)
    parts.append(heel)
    m = merge(*parts, name="shoe")
    # keep the sole exactly on the floor plane
    return m.translate(0, 0.004 - float(m.verts[:, 1].min()), 0)


# --------------------------------------------------------------------------- #
# assembly
# --------------------------------------------------------------------------- #
_HEAD_MESH_CACHE = [None]


def set_anchors(head: Mesh):
    """Face anchors, expressed in head radii so a bigger head keeps the layout."""
    global PROBE
    _HEAD_MESH_CACHE[0] = head
    PROBE = make_surface_probe(head)
    hc, hr = HEAD_C, HEAD_R
    ex, ey = 0.066 * (hr[0] / 0.143), hc[1] - 0.002
    ez = probe_surface(head, ex, ey)
    A["eye"] = np.array([ex, ey, ez - 0.024])
    bx, by = 0.072 * (hr[0] / 0.143), ey + 0.0262 * (hr[1] / 0.174)
    bz = probe_surface(head, bx, by)
    A["brow"] = np.array([bx, by, bz + 0.001])
    ny = ey - 0.070 * (hr[1] / 0.174)
    nz = probe_surface(head, 0.0, ny)
    A["nose"] = np.array([0.0, ny, nz - 0.008])
    my = ey - 0.124 * (hr[1] / 0.174)
    mz = probe_surface(head, 0.0, my)
    A["mouth"] = np.array([0.0, my, mz - 0.002])
    A["ear"] = np.array([0.134 * (hr[0] / 0.143), ey - 0.038 * (hr[1] / 0.174),
                         -0.014 * (hr[2] / 0.151)])


FS = HEAD_R[0] / 0.143          # face decal scale (keeps eyes/brows proportional)


def face_scale(mesh, ax, ay):
    """Scale a face decal about its own anchor so it grows with the head."""
    return mesh.translate(-ax, -ay, 0.0).scale(FS, FS, 1.0).translate(ax, ay, 0.0)


def build_bryan():
    head = head_mesh()
    set_anchors(head)
    skel = skeleton()
    lib = materials()
    parts: list[Part] = []

    def head_custom(sk: Skeleton):
        v = head.verts
        y, z = v[:, 1], v[:, 2]
        my = float(A["mouth"][1])
        f = smoothstep(my + 0.022, my - 0.034, y) * smoothstep(-0.03, 0.05, z)
        w_jaw = np.clip(f, 0, 1) * 0.8
        W = np.zeros((len(v), 2))
        W[:, 0] = 1.0 - w_jaw
        W[:, 1] = w_jaw
        return ["head", "jaw"], W

    parts.append(Part(head, ["head", "jaw"], custom=head_custom))
    for side in ("R", "L"):
        parts.append(Part(ear_mesh(side), ["head"]))
        ex_, ey_ = float(A["eye"][0]) * side_sign(side), float(A["eye"][1])
        parts.append(Part(face_scale(eye_meshes(side), ex_, ey_), [f"eye.{side}"]))
        up, low = lid_meshes(side)
        parts.append(Part(face_scale(up, ex_, ey_), [f"lid_up.{side}"]))
        parts.append(Part(face_scale(low, ex_, ey_), [f"lid_low.{side}"]))
        bx_ = float(A["brow"][0]) * side_sign(side)
        parts.append(Part(face_scale(brow_mesh(side), bx_, float(A["brow"][1])), [f"brow.{side}"]))
    parts.append(Part(face_scale(nose_mesh(), 0.0, float(A["nose"][1])), ["head"]))

    lips, plate = mouth_meshes()
    mouth = A["mouth"]

    def mouth_custom(sk: Skeleton):
        v = lips.verts
        y, x = v[:, 1], v[:, 0]
        lo = smoothstep(mouth[1] + 0.003, mouth[1] - 0.008, y)
        corner = smoothstep(0.024, 0.040, np.abs(x)) * 0.8
        W = np.zeros((len(v), 4))
        W[:, 0] = np.maximum((1 - lo) * (1 - corner) + 0.15 * corner * (1 - lo), 0.1)
        W[:, 1] = lo * (1 - corner)
        W[:, 2] = corner * (x > 0) * 0.85
        W[:, 3] = corner * (x < 0) * 0.85
        return ["head", "jaw", "mouth_corner.L", "mouth_corner.R"], W

    my_ = float(mouth[1])
    lips, plate = (face_scale(m, 0.0, my_) for m in (lips, plate))
    parts.append(Part(lips, ["head", "jaw", "mouth_corner.L", "mouth_corner.R"], custom=mouth_custom))

    def plate_custom(sk: Skeleton):
        v = plate.verts
        lo = smoothstep(mouth[1] + 0.002, mouth[1] - 0.004, v[:, 1])
        W = np.zeros((len(v), 2))
        W[:, 0] = 1.0 - lo
        W[:, 1] = lo
        return ["head", "jaw"], W

    parts.append(Part(plate, ["head", "jaw"], custom=plate_custom))
    parts.append(Part(hair_meshes(), ["head"]))

    parts.append(Part(torso_mesh(), ["hips", "spine", "chest"]))
    parts.append(Part(hips_mesh(), ["hips"]))
    for side in ("R", "L"):
        parts.append(Part(arm_meshes(side), [f"upperarm.{side}", f"forearm.{side}", f"shoulder.{side}"]))
        parts.append(Part(palm_mesh(side), [f"hand.{side}"]))
        for fm, bone in finger_meshes(side):
            parts.append(Part(fm, [bone]))
        parts.append(Part(leg_meshes(side), [f"thigh.{side}", f"shin.{side}"]))
        parts.append(Part(shoe_meshes(side), [f"foot.{side}"]))
    neck = revolve([(0.052, 0.0), (0.056, 0.05), (0.052, 0.12)], seg=14, mat="skin", smooth=True)
    neck = neck.translate(0, 1.000, -0.004)
    parts.append(Part(neck, ["neck", "head", "chest"]))
    return parts, skel, lib


def skin_slots(part: Part, skel: Skeleton):
    if part.custom is not None:
        return part.custom(skel)
    if len(part.bones) == 1:
        return list(part.bones), rigid_weights(part.mesh.verts, part.bones)
    return list(part.bones), chain_weights(part.mesh.verts, skel, part.bones, power=part.power)


def skinned_meshes(parts, skel, posed=True):
    out = []
    for p in parts:
        slots, W = skin_slots(p, skel)
        out.append(Skin(p.mesh, skel, slots, W).deformed())
    return out


def build_character_mesh(parts, skel):
    return merge(*skinned_meshes(parts, skel), name="bryan")
