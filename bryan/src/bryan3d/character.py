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
    """Ponto na superfície do crânio (usado pelo cabelo)."""
    return head_param_point(az, t, offset)


def hair_meshes():
    """Cabelo definitivo do Bryan (construção nova, ver ``hair2.py``).

    Um único malha com peso no osso ``head``: casca base + cortina de franja +
    coroa (bloco e cachos) + mechas grandes sobrepostas. A antiga estrutura de
    48 tufos em cunha foi removida.
    """
    from . import hair2          # import local: hair2 usa os helpers deste módulo
    return hair2.hair_meshes()


# --------------------------------------------------------------------------- #
# body
# --------------------------------------------------------------------------- #
SKIRT_TOP = 0.700      # onde a blusa deixa de afinar
HEM_X = 0.186          # meia-largura da barra (cobre o quadril)
HEM_Z = 0.130          # meia-profundidade da barra
FLARE_TOP = 0.720      # a barra abre do cós para baixo
FLARE_BOT = 0.655
HEM_BOTTOM = 0.607     # fundo do corpo (a barra passa um pouco dele)


def _hoodie_radial(y):
    """Fatores radiais (x e z) do corpo do moletom em `y`, já com a saia reta da barra.

    A partir de ``SKIRT_TOP`` o corpo não afina mais: ele desce praticamente reto
    até a barra, como um moletom caindo por cima do cós da calça.
    """
    ry, e1 = 0.238, 0.66
    ray = min(max((y - 0.845) / ry, -1.0), 1.0)
    sv = math.copysign(abs(ray) ** (1.0 / e1), ray)
    f = math.sqrt(max(1.0 - sv * sv, 0.0)) ** e1
    y0 = SKIRT_TOP - 0.845
    sv0 = math.copysign(abs(y0 / ry) ** (1.0 / e1), y0)
    f0 = math.sqrt(max(1.0 - sv0 * sv0, 0.0)) ** e1
    f = max(f, f0)          # daqui para baixo a blusa desce reta (cilindro)
    tt = min(max(((y - 0.845) + ry) / (2.0 * ry), 0.0), 1.0)
    wx = (1.0 - 0.055 * (1 - tt) ** 1.5) * (1.0 + 0.075 * math.exp(-(((tt - 0.90) / 0.14) ** 2)))
    wz = 1.0 - 0.045 * (1 - tt) ** 1.6
    flare = 1.0 + 0.055 * smoothstep(0.700, 0.612, y)
    return f * wx * flare, f * wz * flare


def _hoodie_section(y, k=1.0, seg=44):
    """Seção horizontal do corpo do moletom em `y` (mesma matemática de torso_mesh)."""
    e2 = 0.62
    fx, fz = _hoodie_radial(y)
    pts = []
    for i in range(seg):
        u = 2.0 * math.pi * i / seg
        cu = math.copysign(abs(math.cos(u)) ** e2, math.cos(u))
        su = math.copysign(abs(math.sin(u)) ** e2, math.sin(u))
        pts.append((0.186 * fx * cu * k, y, 0.136 * fz * su * k))
    return np.array(pts, float)


def hoodie_hem_band(seg=44):
    """Borda enrolada da barra: nasce no fim do corpo e vira para dentro.

    É fina de propósito — nada de aba sobrando embaixo da blusa. A parte de cima
    fica escondida dentro da malha do corpo; só aparece o rolinho da borda.
    """
    rings = [
        (0.6130, 0.997),     # dentro do corpo (escondido)
        (0.6105, 1.002),
        (0.6075, 1.004),     # rolinho da borda
        (0.6040, 0.995),
        (0.6015, 0.965),
        (0.6005, 0.920),     # vira para dentro e fecha
    ]
    verts = [_hoodie_section(y, k, seg) for y, k in rings]
    verts = np.vstack(verts)
    tris = []
    for r in range(len(rings) - 1):
        a0, b0 = r * seg, (r + 1) * seg
        for i in range(seg):
            j = (i + 1) % seg
            tris += [(a0 + i, a0 + j, b0 + j), (a0 + i, b0 + j, b0 + i)]
    m = Mesh(verts, np.array(tris, np.int32), ["hoodie_band"] * len(tris),
             np.array([False] * len(tris)), "hem_band")
    return _orient_outward(m)


def torso_weights(mesh):
    """Pesos do moletom: a barra fica presa ao quadril (como o cós da calça).

    Sem isso a barra é puxada pelo ``spine`` quando o tronco gira: ela rasga na
    junção com a calça, que é rígida no quadril. Aqui os 9 cm de baixo do corpo
    vão para 100% ``hips`` e a mistura normal (hips/spine/chest) volta a valer
    acima do cós.
    """
    slots = ["hips", "spine", "chest"]

    def custom(sk: Skeleton):
        W = chain_weights(mesh.verts, sk, slots, power=4.0)
        w = smoothstep(0.735, 0.640, mesh.verts[:, 1])      # 1 na barra, 0 no cós
        W[:, 0] = W[:, 0] * (1.0 - w) + w
        W[:, 1] *= (1.0 - w)
        W[:, 2] *= (1.0 - w)
        W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-9)
        return slots, W

    return custom


def torso_mesh():
    m = superellipsoid(0.186, 0.238, 0.136, u=22, v=15, e1=0.66, e2=0.62, mat="hoodie", smooth=True)
    v = m.verts.copy()
    y = v[:, 1]
    t = np.clip((y + 0.238) / 0.476, 0, 1)
    # saia reta na barra: em vez de afinar como um ovo, a blusa desce reta
    ray = np.clip(v[:, 1] / 0.238, -1, 1)
    sv = np.sign(ray) * np.abs(ray) ** (1.0 / 0.66)
    f = np.sqrt(np.clip(1 - sv * sv, 0, 1)) ** 0.66
    y0 = SKIRT_TOP - 0.845
    sv0 = math.copysign(abs(y0 / 0.238) ** (1.0 / 0.66), y0)
    f0 = math.sqrt(max(1 - sv0 * sv0, 0)) ** 0.66
    f_eff = np.maximum(f, f0)   # saia reta: não afina abaixo de SKIRT_TOP
    grow = f_eff / np.maximum(f, 1e-6)
    v[:, 0] *= grow
    v[:, 2] *= grow
    v[:, 0] *= 1.0 - 0.055 * (1 - t) ** 1.5
    v[:, 2] *= 1.0 - 0.045 * (1 - t) ** 1.6
    v[:, 0] *= 1.0 + 0.075 * np.exp(-(((t - 0.90) / 0.14) ** 2))
    v[:, 2] += 0.012 * np.clip(v[:, 2], 0, None) * np.clip(t - 0.30, 0, 1)
    # a barra abre até HEM_X/HEM_Z: cobre o quadril como uma peça só, sem aba extra
    yw = v[:, 1] + 0.845
    wf = smoothstep(FLARE_TOP, FLARE_BOT, yw)
    gx = f_eff * (1.0 - 0.055 * (1 - t) ** 1.5) * (1.0 + 0.075 * np.exp(-(((t - 0.90) / 0.14) ** 2)))
    gz = f_eff * (1.0 - 0.045 * (1 - t) ** 1.6)
    hx = (1.0 - wf) + wf * (HEM_X / 0.186) / np.maximum(gx, 1e-6)
    hz = (1.0 - wf) + wf * (HEM_Z / 0.136) / np.maximum(gz, 1e-6)
    v[:, 0] *= hx
    v[:, 2] *= hz
    m = Mesh(v, m.tris, m.mats, m.smooth, "torso").translate(0, 0.845, 0)
    # barra nervurada pintada na própria malha (nenhuma peça extra embaixo da blusa)
    fmats = list(m.mats)
    fc = m.verts[m.tris].mean(axis=1)
    for i, cy_ in enumerate(fc[:, 1]):
        if cy_ < 0.630:            # limite cai exatamente sobre um anel da malha (linha reta)
            fmats[i] = "hoodie_band"
    m = Mesh(m.verts, m.tris, fmats, m.smooth, "torso")
    parts = [m]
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
    m = merge(leg, pocket, flap, cuff, name="leg")
    # o topo da coxa afina um pouco: assim ele fica dentro da barra do moletom
    lv = m.verts.copy()
    k = 1.0 - 0.085 * smoothstep(0.600, 0.645, lv[:, 1])
    lv[:, 0] = x + (lv[:, 0] - x) * k
    lv[:, 2] = 0.002 + (lv[:, 2] - 0.002) * k
    return Mesh(lv, m.tris, m.mats, m.smooth, m.name)


def _loft_xz(rings, mat, smooth=False):
    """Loft de polígonos no plano XZ. ``rings`` = [(poly (n,2), y), ...] de baixo p/ cima."""
    n = len(rings[0][0])
    verts = []
    for poly, y in rings:
        for px, pz in poly:
            verts.append((float(px), float(y), float(pz)))
    verts = np.array(verts, float)
    tris = []
    R = len(rings)
    for r in range(R - 1):
        a0, b0 = r * n, (r + 1) * n
        for i in range(n):
            j = (i + 1) % n
            tris += [(a0 + i, a0 + j, b0 + j), (a0 + i, b0 + j, b0 + i)]
    for side in (0, R - 1):
        poly, y = rings[side]
        base = side * n
        cx = float(np.mean(poly[:, 0]))
        cz = float(np.mean(poly[:, 1]))
        verts = np.vstack([verts, [cx, float(y), cz]])
        c = len(verts) - 1
        for i in range(n):
            j = (i + 1) % n
            tris.append((c, base + j, base + i) if side == 0 else (c, base + i, base + j))
    m = Mesh(verts, np.array(tris, np.int32), [mat] * len(tris),
             np.array([smooth] * len(tris)), "loft")
    return _orient_outward(m)


def _prism_xz(poly_xz, y0, y1, mat, smooth=False, bevel=0.0, scale=1.0, center=(0.0, 0.030)):
    """Sólido com a planta definida em XZ, de ``y0`` até ``y1``.

    ``bevel`` arredonda as bordas (anel menor em cima e embaixo), ``scale``
    encolhe a planta em torno de ``center``. É o que dá à sola uma silhueta
    arredondada em vez de um tijolo.
    """
    poly = np.asarray(poly_xz, float)
    if _signed_area2(poly) < 0:
        poly = poly[::-1]
    c0, c1 = float(center[0]), float(center[1])

    def sp(k):
        return np.column_stack([c0 + (poly[:, 0] - c0) * k, c1 + (poly[:, 1] - c1) * k])

    b = float(bevel)
    if b > 1e-6:
        extent = max(float(np.abs(poly[:, 0] - c0).max()), float(np.abs(poly[:, 1] - c1).max()), 1e-6)
        kk = max(0.05, 1.0 - b / extent)
        rings = [(sp(scale * kk), y0), (sp(scale), y0 + b),
                 (sp(scale), y1 - b), (sp(scale * kk), y1)]
    else:
        rings = [(sp(scale), y0), (sp(scale), y1)]
    return _loft_xz(rings, mat, smooth)


def _signed_area2(poly):
    x, y = poly[:, 0], poly[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def shoe_meshes(side):
    """Cream sneaker: proper horizontal sole stack, tapered upper, dark accents.

    The sole layers are real horizontal slabs (outsole, midsole, welt) sitting
    under the upper; the upper, collar, tongue and lace panel are built as one
    group so they can be seated on top of the sole without a seam.
    """
    s = side_sign(side)
    x = s * (P["leg_x"] + 0.002)
    # footprint in local XZ, heel at -Z, toe at +Z
    fp = [
        (-0.044, -0.078), (0.044, -0.078), (0.052, -0.040), (0.054, 0.030),
        (0.047, 0.100), (0.030, 0.126), (-0.030, 0.126), (-0.047, 0.100),
        (-0.054, 0.030), (-0.052, -0.040),
    ]
    fp = [(px, pz + 0.030) for px, pz in fp]
    sole_parts = []
    outsole = _prism_xz(fp, 0.000, 0.017, mat="shoe_dark", bevel=0.004, scale=1.02)
    sole_parts.append(outsole.translate(x, 0, 0))
    mid = _prism_xz(fp, 0.017, 0.038, mat="sole", bevel=0.004, scale=1.0)
    sole_parts.append(mid.translate(x, 0, 0))
    welt = _prism_xz(fp, 0.036, 0.056, mat="shoe_white", bevel=0.004, scale=0.975)
    sole_parts.append(welt.translate(x, 0, 0))

    # ---- upper group (seated on the sole) ---------------------------------- #
    LIFT = 0.047
    up = []
    # upper: rounded wedge, toe box lowered
    upper = superellipsoid(0.050, 0.062, 0.118, u=20, v=15, e1=0.5, e2=0.46, mat="shoe_black", smooth=True)
    uv = upper.verts.copy()
    zt = np.clip((uv[:, 2] + 0.118) / 0.236, 0, 1)         # 0 heel -> 1 toe
    uv[:, 1] = uv[:, 1] * (0.78 + 0.22 * (1 - zt) ** 0.8) - 0.014 * zt**2
    uv[:, 0] *= 1.0 - 0.10 * zt**2
    upper = Mesh(uv, upper.tris, upper.mats, upper.smooth, "upper")

    _lo_verts = upper.verts.copy()        # cabedal em coordenadas locais (antes de assentar)

    def _surf_y(lx, lz, pad=0.0, band=0.012):
        """Altura do topo do cabedal num ponto (x, z) local (só a metade de cima)."""
        d = np.hypot(_lo_verts[:, 0] - lx, _lo_verts[:, 2] - lz)
        sel = d < max(band, float(d.min()) + 1e-6)
        return float(_lo_verts[sel, 1].max()) + pad

    # ---- painéis por material (sem geometria extra: nada flutua) ------------ #
    # Os cortes seguem os meridianos e os anéis da malha, então a divisa entre
    # as cores fica reta (antes ela cortava faces no meio e serrilhava).
    fc = upper.verts[upper.tris].mean(axis=1)
    mats = list(upper.mats)
    for i, (cx_, cy_, cz_) in enumerate(fc):
        ang = math.atan2(abs(cx_), cz_)           # 0 = bico, pi/2 = lateral
        if ang < 0.62 and cy_ > 0.010:
            mats[i] = "shoe_dark"                  # peito do pé / língua
        elif cy_ > 0.028 and cz_ < 0.0:
            mats[i] = "shoe_dark"                  # gola do tornozelo
    upper = Mesh(upper.verts, upper.tris, mats, upper.smooth, "upper").translate(x, 0.058, 0.036)
    up.append(upper)

    # lateral accent panel
    up.append(box((0.005, 0.026, 0.078), center=(x + s * 0.049, 0.058, 0.050),
                  mat="shoe_dark", bevel=0.003).rotate((1, 0, 0), 6))

    # cadarços: tiras deitadas sobre o peito do pé (seguem a superfície)
    for i in range(4):
        t = i / 3.0
        lz = -0.030 + t * 0.090
        ly = _surf_y(0.0, lz) + 0.058 + 0.002      # +0.058 = centro do cabedal
        up.append(box((0.046, 0.006, 0.008), center=(x, ly, lz + 0.036),
                      mat="shoe_white", bevel=0.002))

    # heel patch
    up.append(box((0.052, 0.030, 0.010), center=(x, 0.062, -0.086), mat="shoe_dark", bevel=0.003))

    body = merge(*up, name="upper_group").translate(0, LIFT, 0)
    m = merge(*sole_parts, body, name="shoe")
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

    torso = torso_mesh()
    parts.append(Part(torso, ["hips", "spine", "chest"], custom=torso_weights(torso)))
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
