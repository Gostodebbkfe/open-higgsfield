"""A small software renderer: z-buffer rasteriser + vectorised PBR-ish shading.

Why a custom renderer: the sandbox has no GPU and no Blender, but the assets must
be inspected in-engine quality. This renders the *same* geometry that is exported
to GLB, with three-point cinematic lighting, shadow maps, bloom, filmic tone
mapping and colour grading — enough to judge silhouette, materials and mood.

Coordinates: right-handed, Y up, camera looks down -Z in view space.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .mesh import Mesh, normalize


# --------------------------------------------------------------------------- #
# colour helpers
# --------------------------------------------------------------------------- #
def srgb_to_linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


@dataclass
class Material:
    name: str
    color: str | tuple = "#808080"
    roughness: float = 0.75
    metallic: float = 0.0
    emissive: str | tuple | None = None
    emissive_strength: float = 0.0
    specular: float = 0.5

    def rgb(self):
        c = hex_to_rgb(self.color) if isinstance(self.color, str) else self.color
        return srgb_to_linear(c)

    def emit(self):
        if self.emissive is None:
            return np.zeros(3)
        c = hex_to_rgb(self.emissive) if isinstance(self.emissive, str) else self.emissive
        return srgb_to_linear(c) * self.emissive_strength


class MaterialLib(dict):
    def add(self, *mats):
        for m in mats:
            self[m.name] = m
        return self


# --------------------------------------------------------------------------- #
# scene
# --------------------------------------------------------------------------- #
@dataclass
class Object:
    mesh: Mesh
    transform: np.ndarray = field(default_factory=lambda: np.eye(4))
    name: str = ""


@dataclass
class Sun:
    direction: tuple = (0.3, -1.0, -0.2)   # direction the light travels
    color: tuple = (1.0, 1.0, 1.0)
    intensity: float = 3.0
    shadows: bool = True
    shadow_center: tuple = (0.0, 1.0, 0.0)
    shadow_extent: float = 5.0
    shadow_res: int = 1800
    shadow_bias: float = 0.0025

    def __post_init__(self):
        self.color = np.asarray(self.color, float)


@dataclass
class PointLight:
    position: tuple = (0, 2, 0)
    color: tuple = (1.0, 1.0, 1.0)
    intensity: float = 4.0
    range: float = 6.0
    shadows: bool = True
    shadow_dir: tuple = (0, 0, 1)     # where the shadow camera looks
    shadow_fov: float = 120.0
    shadow_res: int = 900
    shadow_bias: float = 0.012
    up: tuple = (0, 1, 0)

    def __post_init__(self):
        self.color = np.asarray(self.color, float)


@dataclass
class Environment:
    sky: tuple = (0.10, 0.16, 0.35)      # linear ambient from above
    ground: tuple = (0.05, 0.06, 0.10)    # linear ambient bounce
    ambient: float = 1.0
    fog_color: tuple = (0.02, 0.03, 0.06)
    fog_density: float = 0.0

    def __post_init__(self):
        self.sky = np.asarray(self.sky, float)
        self.ground = np.asarray(self.ground, float)
        self.fog_color = np.asarray(self.fog_color, float)


@dataclass
class Scene:
    objects: list = field(default_factory=list)
    lights: list = field(default_factory=list)
    env: Environment = field(default_factory=Environment)
    materials: MaterialLib = field(default_factory=MaterialLib)

    def add(self, mesh, transform=None, name=""):
        obj = Object(mesh, np.eye(4) if transform is None else np.asarray(transform, float), name or mesh.name)
        self.objects.append(obj)
        return obj


@dataclass
class Camera:
    eye: tuple = (0, 1, -5)
    target: tuple = (0, 1, 0)
    up: tuple = (0, 1, 0)
    fov: float = 20.0
    near: float = 0.08
    far: float = 80.0
    ortho: bool = False
    ortho_height: float = 2.0
    shift: tuple = (0.0, 0.0)  # lens shift in NDC units

    def view_matrix(self):
        eye = np.asarray(self.eye, float)
        target = np.asarray(self.target, float)
        up = normalize(np.asarray(self.up, float))
        f = normalize(target - eye)
        s = normalize(np.cross(f, up))
        u = np.cross(s, f)
        m = np.eye(4)
        m[0, :3], m[1, :3], m[2, :3] = s, u, -f
        m[:3, 3] = -m[:3, :3] @ eye
        return m

    def proj_matrix(self, aspect):
        if self.ortho:
            h = self.ortho_height * 0.5
            w = h * aspect
            m = np.eye(4)
            m[0, 0] = 1 / w
            m[1, 1] = 1 / h
            m[2, 2] = -2 / (self.far - self.near)
            m[2, 3] = -(self.far + self.near) / (self.far - self.near)
            return m
        f = 1.0 / math.tan(math.radians(self.fov) * 0.5)
        m = np.zeros((4, 4))
        m[0, 0] = f / aspect
        m[1, 1] = f
        m[2, 2] = (self.far + self.near) / (self.near - self.far)
        m[2, 3] = 2 * self.far * self.near / (self.near - self.far)
        m[3, 2] = -1.0
        return m


# --------------------------------------------------------------------------- #
# geometry flattening
# --------------------------------------------------------------------------- #
class Geo:
    """World-space, per-triangle geometry ready for rasterising."""

    def __init__(self):
        self.v0 = self.v1 = self.v2 = None
        self.n0 = self.n1 = self.n2 = None
        self.albedo = self.rough = self.metal = self.emissive = None
        self.fcount = 0

    @staticmethod
    def from_scene(scene: Scene):
        g = Geo()
        vs, ns, alb, rgh, met, emi = [], [], [], [], [], []
        offset = 0
        for obj in scene.objects:
            m = obj.mesh
            if len(m.tris) == 0:
                continue
            T = obj.transform
            verts = m.verts @ T[:3, :3].T + T[:3, 3]
            # normals: per-face or per-vertex
            fn = normalize(np.cross(verts[m.tris[:, 1]] - verts[m.tris[:, 0]], verts[m.tris[:, 2]] - verts[m.tris[:, 0]]))
            vn = np.zeros_like(verts)
            raw = np.cross(verts[m.tris[:, 1]] - verts[m.tris[:, 0]], verts[m.tris[:, 2]] - verts[m.tris[:, 0]])
            for k in range(3):
                np.add.at(vn, m.tris[:, k], raw)
            vn = normalize(vn)
            sm = m.smooth
            n_a = np.where(sm[:, None], vn[m.tris[:, 0]], fn)
            n_b = np.where(sm[:, None], vn[m.tris[:, 1]], fn)
            n_c = np.where(sm[:, None], vn[m.tris[:, 2]], fn)
            vs.append(verts)
            ns.append((n_a, n_b, n_c))
            mats = m.mats
            lib = scene.materials
            key = {}
            for mat_name in set(mats):
                key[mat_name] = lib.get(mat_name, Material(mat_name, "#888888"))
            albedo = np.array([key[mn].rgb() for mn in mats])
            rough = np.array([key[mn].roughness for mn in mats])
            metal = np.array([key[mn].metallic for mn in mats])
            emis = np.array([key[mn].emit() for mn in mats])
            alb.append(albedo)
            rgh.append(rough)
            met.append(metal)
            emi.append(emis)
            offset += len(verts)
        if not vs:
            raise ValueError("empty scene")
        V = np.vstack(vs)
        tris_list = []
        off = 0
        for i, obj in enumerate([o for o in scene.objects if len(o.mesh.tris)]):
            tris_list.append(obj.mesh.tris + off)
            off += len(obj.mesh.verts)
        T_all = np.vstack(tris_list)
        g.v0, g.v1, g.v2 = V[T_all[:, 0]], V[T_all[:, 1]], V[T_all[:, 2]]
        g.n0, g.n1, g.n2 = (np.vstack([n[k] for n in ns]) for k in range(3))
        g.albedo = np.vstack(alb)
        g.rough = np.concatenate(rgh)
        g.metal = np.concatenate(met)
        g.emissive = np.vstack(emi)
        g.fcount = len(T_all)
        return g


# --------------------------------------------------------------------------- #
# rasteriser
# --------------------------------------------------------------------------- #
def clip_geo(geo: Geo, VP, eps=0.0):
    """Clip triangles against the near plane (clip z >= -w).

    Both z and w are affine in world position, so the near plane is a world-space
    plane: the output stays ordinary world-space triangles with interpolated
    normals, and the shadow map loss is nil.
    """
    VP = np.asarray(VP, float)
    a = VP[2, :3] + VP[3, :3]
    b = float(VP[2, 3] + VP[3, 3])
    w = np.stack([geo.v0 @ a + b, geo.v1 @ a + b, geo.v2 @ a + b], axis=1)
    inside = w >= eps
    allin = inside.all(axis=1)
    allout = (~inside).any(axis=1) & ~inside.any(axis=1)
    mixed = ~allin & ~allout
    keep_idx = np.nonzero(allin)[0]
    newv, newn, extra_alb, extra_rough, extra_metal, extra_emis = [], [], [], [], [], []
    for t in np.nonzero(mixed)[0]:
        poly = [
            (geo.v0[t], geo.n0[t], w[t, 0]),
            (geo.v1[t], geo.n1[t], w[t, 1]),
            (geo.v2[t], geo.n2[t], w[t, 2]),
        ]
        out = []
        for i in range(len(poly)):
            cur = poly[i]
            nxt = poly[(i + 1) % len(poly)]
            cin, nin = cur[2] >= eps, nxt[2] >= eps
            if cin:
                out.append(cur)
            if cin != nin:
                tt = (eps - cur[2]) / (nxt[2] - cur[2]) if abs(nxt[2] - cur[2]) > 1e-12 else 0.5
                p = cur[0] + (nxt[0] - cur[0]) * tt
                n = cur[1] + (nxt[1] - cur[1]) * tt
                out.append((p, n, eps))
        for i in range(1, len(out) - 1):
            newv.append((out[0][0], out[i][0], out[i + 1][0]))
            newn.append((out[0][1], out[i][1], out[i + 1][1]))
            extra_alb.append(geo.albedo[t])
            extra_rough.append(geo.rough[t])
            extra_metal.append(geo.metal[t])
            extra_emis.append(geo.emissive[t])
    g = Geo()
    v0 = [geo.v0[keep_idx]] + [np.array([t[0] for t in newv]).reshape(-1, 3)]
    v1 = [geo.v1[keep_idx]] + [np.array([t[1] for t in newv]).reshape(-1, 3)]
    v2 = [geo.v2[keep_idx]] + [np.array([t[2] for t in newv]).reshape(-1, 3)]
    n0 = [geo.n0[keep_idx]] + [np.array([t[0] for t in newn]).reshape(-1, 3)]
    n1 = [geo.n1[keep_idx]] + [np.array([t[1] for t in newn]).reshape(-1, 3)]
    n2 = [geo.n2[keep_idx]] + [np.array([t[2] for t in newn]).reshape(-1, 3)]
    g.v0, g.v1, g.v2 = (np.vstack(x) for x in (v0, v1, v2))
    g.n0, g.n1, g.n2 = (normalize(np.vstack(x)) for x in (n0, n1, n2))
    g.albedo = np.vstack([geo.albedo[keep_idx]] + [np.array(extra_alb).reshape(-1, 3)])
    g.rough = np.concatenate([geo.rough[keep_idx]] + [np.array(extra_rough)])
    g.metal = np.concatenate([geo.metal[keep_idx]] + [np.array(extra_metal)])
    g.emissive = np.vstack([geo.emissive[keep_idx]] + [np.array(extra_emis).reshape(-1, 3)])
    g.fcount = len(g.v0)
    return g


def _project(geo: Geo, cam: Camera, W, H):
    V = cam.view_matrix()
    P = cam.proj_matrix(W / H)
    VP = P @ V
    Pw = np.concatenate([geo.v0, np.ones((geo.fcount, 1))], axis=1) @ VP.T
    Pw1 = np.concatenate([geo.v1, np.ones((geo.fcount, 1))], axis=1) @ VP.T
    Pw2 = np.concatenate([geo.v2, np.ones((geo.fcount, 1))], axis=1) @ VP.T
    w0, w1, w2 = Pw[:, 3], Pw1[:, 3], Pw2[:, 3]
    ok = (w0 > 1e-4) & (w1 > 1e-4) & (w2 > 1e-4)
    inv0, inv1, inv2 = 1 / np.maximum(w0, 1e-6), 1 / np.maximum(w1, 1e-6), 1 / np.maximum(w2, 1e-6)
    x0 = (Pw[:, 0] * inv0 * 0.5 + 0.5 + cam.shift[0]) * W
    y0 = (1 - (Pw[:, 1] * inv0 * 0.5 + 0.5 + cam.shift[1])) * H
    x1 = (Pw1[:, 0] * inv1 * 0.5 + 0.5 + cam.shift[0]) * W
    y1 = (1 - (Pw1[:, 1] * inv1 * 0.5 + 0.5 + cam.shift[1])) * H
    x2 = (Pw2[:, 0] * inv2 * 0.5 + 0.5 + cam.shift[0]) * W
    y2 = (1 - (Pw2[:, 1] * inv2 * 0.5 + 0.5 + cam.shift[1])) * H
    z0, z1, z2 = Pw[:, 2] * inv0, Pw1[:, 2] * inv1, Pw2[:, 2] * inv2
    # frustum reject: outside the frame entirely
    minx = np.minimum(np.minimum(x0, x1), x2)
    maxx = np.maximum(np.maximum(x0, x1), x2)
    miny = np.minimum(np.minimum(y0, y1), y2)
    maxy = np.maximum(np.maximum(y0, y1), y2)
    ok &= (maxx >= 0) & (minx <= W) & (maxy >= 0) & (miny <= H)
    idx = np.nonzero(ok)[0]
    return idx, (x0, y0, x1, y1, x2, y2, z0, z1, z2, inv0, inv1, inv2)


def _rasterize(idx, buf, W, H, depth, tid, b1b, b2b, linear_depth=False):
    x0, y0, x1, y1, x2, y2, z0, z1, z2, iw0, iw1, iw2 = buf
    for t in idx:
        ax, ay = x0[t], y0[t]
        bx, by = x1[t], y1[t]
        cx, cy = x2[t], y2[t]
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(area) < 1e-9:
            continue
        xmin = int(max(math.floor(min(ax, bx, cx)), 0))
        xmax = int(min(math.ceil(max(ax, bx, cx)), W - 1))
        ymin = int(max(math.floor(min(ay, by, cy)), 0))
        ymax = int(min(math.ceil(max(ay, by, cy)), H - 1))
        if xmin > xmax or ymin > ymax:
            continue
        xs = np.arange(xmin, xmax + 1) + 0.5
        ys = np.arange(ymin, ymax + 1) + 0.5
        X = xs[None, :]
        Y = ys[:, None]
        w0 = ((bx - X) * (cy - Y) - (cx - X) * (by - Y)) / area
        w1 = ((cx - X) * (ay - Y) - (ax - X) * (cy - Y)) / area
        w2 = 1.0 - w0 - w1
        m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not m.any():
            continue
        invw = w0 * iw0[t] + w1 * iw1[t] + w2 * iw2[t]
        invw = np.where(np.abs(invw) < 1e-12, 1e-12, invw)
        if linear_depth:
            # z0..z2 already hold 1/w (linear in screen space); larger = nearer
            z = w0 * z0[t] + w1 * z1[t] + w2 * z2[t]
            sub = depth[ymin : ymax + 1, xmin : xmax + 1]
            hit = m & (z > sub)
        else:
            z = (w0 * z0[t] * iw0[t] + w1 * z1[t] * iw1[t] + w2 * z2[t] * iw2[t]) / invw
            sub = depth[ymin : ymax + 1, xmin : xmax + 1]
            hit = m & (z < sub)
        if not hit.any():
            continue
        sub[hit] = z[hit]
        tid[ymin : ymax + 1, xmin : xmax + 1][hit] = t
        pb1 = (w1 * iw1[t]) / invw
        pb2 = (w2 * iw2[t]) / invw
        b1b[ymin : ymax + 1, xmin : xmax + 1][hit] = pb1[hit]
        b2b[ymin : ymax + 1, xmin : xmax + 1][hit] = pb2[hit]


def _depth_pass(geo: Geo, VP, W, H):
    """Plain depth rasterisation, returns depth buffer (used for shadow maps)."""
    depth = np.full((H, W), np.inf, np.float32)
    tid = np.zeros((H, W), np.int32)
    b1 = np.zeros((H, W), np.float32)
    b2 = np.zeros((H, W), np.float32)
    Pw = np.concatenate([geo.v0, np.ones((geo.fcount, 1))], axis=1) @ VP.T
    Pw1 = np.concatenate([geo.v1, np.ones((geo.fcount, 1))], axis=1) @ VP.T
    Pw2 = np.concatenate([geo.v2, np.ones((geo.fcount, 1))], axis=1) @ VP.T
    w0, w1, w2 = Pw[:, 3], Pw1[:, 3], Pw2[:, 3]
    ok = (w0 > 1e-4) & (w1 > 1e-4) & (w2 > 1e-4)
    iw0, iw1, iw2 = 1 / np.maximum(w0, 1e-6), 1 / np.maximum(w1, 1e-6), 1 / np.maximum(w2, 1e-6)
    x0 = (Pw[:, 0] * iw0 * 0.5 + 0.5) * W
    y0 = (1 - (Pw[:, 1] * iw0 * 0.5 + 0.5)) * H
    x1 = (Pw1[:, 0] * iw1 * 0.5 + 0.5) * W
    y1 = (1 - (Pw1[:, 1] * iw1 * 0.5 + 0.5)) * H
    x2 = (Pw2[:, 0] * iw2 * 0.5 + 0.5) * W
    y2 = (1 - (Pw2[:, 1] * iw2 * 0.5 + 0.5)) * H
    z0, z1, z2 = Pw[:, 2] * iw0, Pw1[:, 2] * iw1, Pw2[:, 2] * iw2
    minx = np.minimum(np.minimum(x0, x1), x2)
    maxx = np.maximum(np.maximum(x0, x1), x2)
    miny = np.minimum(np.minimum(y0, y1), y2)
    maxy = np.maximum(np.maximum(y0, y1), y2)
    ok &= (maxx >= 0) & (minx <= W) & (maxy >= 0) & (miny <= H)
    idx = np.nonzero(ok)[0]
    _rasterize(idx, (x0, y0, x1, y1, x2, y2, z0, z1, z2, iw0, iw1, iw2), W, H, depth, tid, b1, b2)
    return depth, tid, b1, b2


def _shadow_matrix(light, geo_seed=None):
    """Returns (VP, bias) for shadow lookup."""
    if isinstance(light, Sun):
        d = normalize(np.asarray(light.direction, float))
        up = np.array([0.0, 1.0, 0.0])
        if abs(d @ up) > 0.98:
            up = np.array([0.0, 0.0, 1.0])
        center = np.asarray(light.shadow_center, float)
        eye = center - d * (light.shadow_extent * 2)
        view = _look_at(eye, center, up)
        e = light.shadow_extent
        m = np.eye(4)
        m[0, 0] = 1 / e
        m[1, 1] = 1 / e
        m[2, 2] = -1 / (4 * e)
        m[2, 3] = -0.5
        return m @ view, light.shadow_bias, True
    pos = np.asarray(light.position, float)
    tgt = pos + normalize(np.asarray(light.shadow_dir, float))
    view = _look_at(pos, tgt, np.asarray(light.up, float))
    f = 1.0 / math.tan(math.radians(min(light.shadow_fov, 150.0)) * 0.5)
    near, far = 0.04, 40.0
    P = np.zeros((4, 4))
    P[0, 0] = f / 0.75
    P[1, 1] = f
    P[2, 2] = (far + near) / (near - far)
    P[2, 3] = 2 * far * near / (near - far)
    P[3, 2] = -1.0
    return P @ view, light.shadow_bias, False


def _look_at(eye, target, up):
    eye = np.asarray(eye, float)
    target = np.asarray(target, float)
    up = normalize(np.asarray(up, float))
    f = normalize(target - eye)
    s = normalize(np.cross(f, up))
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def _shadow_lookup(world, VP, depth, bias, ortho):
    H, W = depth.shape
    P = np.concatenate([world, np.ones((len(world), 1))], axis=1) @ VP.T
    w = P[:, 3]
    inside = w > 1e-5 if not ortho else np.ones(len(world), bool)
    ww = np.where(np.abs(w) < 1e-8, 1e-8, w)
    ndc = P[:, :3] / ww[:, None]
    u = (ndc[:, 0] * 0.5 + 0.5) * W - 0.5
    v = (1 - (ndc[:, 1] * 0.5 + 0.5)) * H - 0.5
    z = ndc[:, 2]
    inside &= (u >= 0) & (u < W - 1) & (v >= 0) & (v < H - 1)
    lit = np.ones(len(world), np.float32)
    if not inside.any():
        return lit
    ui = np.clip(u, 0, W - 1.001)
    vi = np.clip(v, 0, H - 1.001)
    acc = np.zeros(len(world), np.float32)
    taps = 0
    r = 1
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            x = np.clip(ui + dx * 0.9, 0, W - 1).astype(np.int32)
            y = np.clip(vi + dy * 0.9, 0, H - 1).astype(np.int32)
            d = depth[y, x]
            acc += (z - bias <= d).astype(np.float32)
            taps += 1
    lit = acc / taps
    lit = np.where(inside, lit, 1.0)
    return lit


# --------------------------------------------------------------------------- #
# shading + post
# --------------------------------------------------------------------------- #
def aces(x):
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    return np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0)


def _blur(img, radius, passes=3):
    out = img
    for _ in range(passes):
        k = int(radius) * 2 + 1
        pad = np.pad(out, ((radius, radius), (radius, radius), (0, 0)), mode="edge")
        cs = np.cumsum(pad, axis=0)
        cs = np.concatenate([np.zeros((1,) + cs.shape[1:], cs.dtype), cs], axis=0)
        out = (cs[k:] - cs[:-k]) / k
        cs = np.cumsum(out, axis=1)
        cs = np.concatenate([np.zeros((cs.shape[0], 1) + cs.shape[2:], cs.dtype), cs], axis=1)
        out = (cs[:, k:] - cs[:, :-k]) / k
    return out


def render(
    scene: Scene,
    cam: Camera,
    width=900,
    height=1200,
    ss=2,
    shadows=True,
    bloom=0.55,
    exposure=1.0,
    background="studio",
    bg_colors=("#1b2740", "#0a0f1c"),
    grade=(0.02, 0.0, -0.02),   # shadow lift / mid / highlight push (approx)
    vignette=0.35,
    grain=0.010,
    seed=7,
    ambient_boost=1.0,
    ground_shadow=True,
):
    W, H = int(width * ss), int(height * ss)
    geo = Geo.from_scene(scene)
    VP = cam.proj_matrix(W / H) @ cam.view_matrix()

    depth = np.full((H, W), -np.inf, np.float32)
    tid = np.full((H, W), -1, np.int32)
    b1b = np.zeros((H, W), np.float32)
    b2b = np.zeros((H, W), np.float32)
    geo = clip_geo(geo, VP)
    idx, buf = _project(geo, cam, W, H)
    # main pass uses linear 1/w depth (perspective-correct for large triangles)
    x0, y0, x1, y1, x2, y2, _z0, _z1, _z2, iw0, iw1, iw2 = buf
    _rasterize(idx, (x0, y0, x1, y1, x2, y2, iw0, iw1, iw2, iw0, iw1, iw2),
               W, H, depth, tid, b1b, b2b, linear_depth=True)

    # shadow maps
    shadow_maps = []
    if shadows:
        for light in scene.lights:
            if not getattr(light, "shadows", False):
                continue
            VP_l, bias, ortho = _shadow_matrix(light)
            res = light.shadow_res
            g_l = clip_geo(geo, VP_l) if not ortho else geo
            d, _, _, _ = _depth_pass(g_l, VP_l, res, int(res * 0.75))
            shadow_maps.append((light, VP_l, d, bias, ortho))

    # ---- shading ----
    img = np.zeros((H, W, 3), np.float32)
    has = tid >= 0
    inv_vp = np.linalg.inv(VP)

    # background
    yy = np.linspace(0, 1, H)[:, None]
    top = srgb_to_linear(hex_to_rgb(bg_colors[0]))
    bot = srgb_to_linear(hex_to_rgb(bg_colors[1]))
    grad = (top[None, :] * (1 - yy) + bot[None, :] * yy)
    img[:] = grad[:, None, :]

    view_dir_world = None
    cam_pos = np.asarray(cam.eye, float)

    # per-tile shading to keep memory sane
    rows = np.nonzero(has.any(axis=1))[0]
    if len(rows):
        y0, y1 = int(rows.min()), int(rows.max()) + 1
    else:
        y0, y1 = 0, 0
    tile = 220
    for ty in range(y0, y1, tile):
        ty1 = min(ty + tile, y1)
        sub_has = has[ty:ty1]
        if not sub_has.any():
            continue
        yy_idx, xx_idx = np.nonzero(sub_has)
        if len(yy_idx) == 0:
            continue
        tt = tid[ty:ty1][sub_has]
        b1 = b1b[ty:ty1][sub_has][:, None]
        b2 = b2b[ty:ty1][sub_has][:, None]
        b0 = 1.0 - b1 - b2
        pos = geo.v0[tt] * b0 + geo.v1[tt] * b1 + geo.v2[tt] * b2
        nrm = geo.n0[tt] * b0 + geo.n1[tt] * b1 + geo.n2[tt] * b2
        nrm = normalize(nrm)
        vdir = normalize(cam_pos[None, :] - pos)
        flip = np.einsum("ij,ij->i", nrm, vdir) < 0
        nrm[flip] *= -1
        albedo = geo.albedo[tt]
        rough = geo.rough[tt]
        metal = geo.metal[tt][:, None]
        emis = geo.emissive[tt]
        shin = 2.0 / np.clip(rough, 0.06, 1.0) ** 2 - 2.0
        rough_k = (1 - rough)[:, None]
        F0 = 0.04 * (1 - metal) + albedo * metal

        env = scene.env
        col = albedo * (env.sky[None, :] * (0.5 + 0.5 * nrm[:, 1:2]) + env.ground[None, :] * (0.5 - 0.5 * nrm[:, 1:2])) * env.ambient * ambient_boost

        for L in scene.lights:
            if isinstance(L, Sun):
                ld = -normalize(np.asarray(L.direction, float))
                ndl = np.clip(nrm @ ld, 0, None)
                if ndl.max() <= 0:
                    continue
                atten = np.ones(len(ndl), np.float32)
                for (lm, VP_l, dmap, bias, ortho) in shadow_maps:
                    if lm is L:
                        atten = _shadow_lookup(pos + nrm * 0.016, VP_l, dmap, bias, ortho)
                        break
                h = normalize(ld[None, :] + vdir)
                spec = np.clip(np.einsum("ij,ij->i", nrm, h), 0, None) ** shin * (shin + 8) / (8 * math.pi)
                diff = albedo * (1 - metal) * ndl[:, None]
                col = col + (diff + F0 * spec[:, None] * rough_k * 2.0) * np.asarray(L.color)[None, :] * L.intensity * atten[:, None]
            else:
                lv = np.asarray(L.position, float)[None, :] - pos
                dist = np.linalg.norm(lv, axis=1, keepdims=True)
                ld = lv / np.maximum(dist, 1e-6)
                ndl = np.clip(np.einsum("ij,ij->i", nrm, ld), 0, None)
                if ndl.max() <= 0:
                    continue
                win = np.clip(1.0 - (dist / max(L.range, 1e-3)) ** 4, 0, None) ** 2
                atten = win / (1.0 + dist**2) * 4.0
                for (lm, VP_l, dmap, bias, ortho) in shadow_maps:
                    if lm is L:
                        sl = _shadow_lookup(pos + nrm * 0.014, VP_l, dmap, bias, ortho)
                        atten = atten * sl[:, None]
                        break
                h = normalize(ld + vdir)
                spec = np.clip(np.einsum("ij,ij->i", nrm, h), 0, None) ** shin * (shin + 8) / (8 * math.pi)
                diff = albedo * (1 - metal) * ndl[:, None]
                col = col + (diff + F0 * spec[:, None] * rough_k * 2.0) * np.asarray(L.color)[None, :] * L.intensity * atten
        col = col + emis
        # subtle fog
        if env.fog_density > 0:
            depthv = np.linalg.norm(pos - cam_pos[None, :], axis=1, keepdims=True)
            f = 1.0 - np.exp(-depthv * env.fog_density)
            col = col * (1 - f) + np.asarray(env.fog_color)[None, :] * f
        img[ty:ty1][sub_has] = col

    # ---- bloom ----
    if bloom > 0:
        small = img[::4, ::4]
        bright = np.clip(small - 0.85, 0, None)
        if bright.max() > 0:
            b = _blur(bright, 6, 3)
            b2 = _blur(bright, 18, 3)
            glow = b * 0.8 + b2 * 0.7
            from PIL import Image as _Im

            up = np.stack(
                [_np_resize(glow[:, :, c], (W, H)) for c in range(3)], axis=2
            )
            img = img + up * bloom

    # ---- tone map / grade ----
    img = img * exposure
    img = aces(img)
    # grade: pull shadows toward blue, highlights slightly warm
    lum = img.mean(axis=2, keepdims=True)
    shadow_w = np.clip(1.0 - lum * 1.6, 0, 1)
    high_w = np.clip(lum * 1.4 - 0.2, 0, 1)
    tint = np.array([-0.012, 0.004, 0.028])[None, None, :] * shadow_w
    tint += np.array([0.022, 0.008, -0.012])[None, None, :] * high_w
    img = np.clip(img + tint * 2.0, 0, 1)

    # vignette
    if vignette > 0:
        ar = W / H
        xs = (np.linspace(-1, 1, W)[None, :] * ar)
        ys = np.linspace(-1, 1, H)[:, None]
        r = np.sqrt(xs**2 + ys**2) / math.sqrt(ar**2 + 1)
        vig = 1 - vignette * r**2.2
        img = img * vig[:, :, None]

    img = linear_to_srgb(img)

    if grain > 0:
        rng = np.random.default_rng(seed)
        img = img + rng.normal(0, grain, (H, W, 1)).astype(np.float32)
    img = np.clip(img, 0, 1)

    from PIL import Image as _Im

    out = _Im.fromarray((img ** (1 / 1.0) * 255).astype(np.uint8))
    if ss != 1:
        out = out.resize((width, height), _Im.LANCZOS)
    return out


def _np_resize(arr, size):
    from PIL import Image as _Im

    im = _Im.fromarray(arr.astype(np.float32), mode="F")
    return np.asarray(im.resize(size, _Im.BILINEAR), dtype=np.float32)
