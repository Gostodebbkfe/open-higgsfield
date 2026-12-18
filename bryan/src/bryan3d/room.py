"""Bryan's bedroom: a 3D set matching the approved reference sheet.

Layout (metres, floor at y = 0):
    * back wall at z = -2.20, right wall at x = +2.30
    * window in the back wall, x 0.05..1.05, y 0.95..2.05, night sky + moon
    * curtains on a rod, both sides of the window
    * bed against the back wall on the left, mattress top y = 0.55
    * nightstand + warm lamp between bed and window
    * rug, poster, wall shelf with books and a plant

Everything is plain geometry (no images / billboards): the night sky, moon and
lamp shade are emissive materials so they read as light sources in the renderer.
"""

import math

import numpy as np

from .mesh import (
    Mesh,
    box,
    capsule_between,
    cylinder,
    extrude,
    merge,
    plane,
    revolve,
    superellipsoid,
    _surface,
)
from .render import Environment, Material, PointLight, Sun

# --------------------------------------------------------------------------- #
# proportions
# --------------------------------------------------------------------------- #
BACK_Z = -1.75          # quarto compacto 3,60 x 3,20 m
RIGHT_X = 1.75
LEFT_X = -1.85
CEIL_Y = 2.55
WALL_W = 3.60
FLOOR_D = 3.20

BED_X = (-1.72, -0.62)
BED_Z = (-1.70, 0.20)
BED_TOP = 0.46

WIN_X = (-0.30, 0.70)
WIN_Y = (0.85, 1.95)

DESK_LAMP = (1.02, 0.86, -1.42)   # warm point light position


# --------------------------------------------------------------------------- #
# materials
# --------------------------------------------------------------------------- #
def add_materials(lib):
    defs = [
        ("wall", "#2b3143", 0.92),
        ("wall_trim", "#242a3a", 0.85),
        ("ceiling", "#232838", 0.95),
        ("floor", "#33241b", 0.78),
        ("floor_alt", "#392818", 0.78),
        ("floor_line", "#2a1d16", 0.9),
        ("bedframe", "#4b3527", 0.6),
        ("mattress", "#cfc9ba", 0.9),
        ("sheet", "#e5ddcc", 0.88),
        ("blanket", "#43546f", 0.95),
        ("blanket_dark", "#33415a", 0.95),
        ("pillow", "#e8e1d1", 0.9),
        ("curtain", "#39445e", 0.97),
        ("curtain_dark", "#2e374f", 0.97),
        ("rod", "#8d8f9b", 0.35, 0.85),
        ("nightstand", "#4e3727", 0.6),
        ("drawer", "#5a4030", 0.55),
        ("lamp_base", "#6d5a45", 0.45, 0.35),
        ("lamp_shade", "#f3d9a6", 0.85, 0.0, "#ffd79a", 1.9),
        ("rug", "#2e3a52", 0.98),
        ("rug_alt", "#26303f", 0.98),
        ("frame_wood", "#c8bfae", 0.7),
        ("night_sky", "#2b4f9e", 0.9, 0.0, "#3f7ae0", 0.75),
        ("sky_deep", "#1b3163", 0.9, 0.0, "#28477f", 0.6),
        ("moon", "#f6eecb", 0.9, 0.0, "#fff3c0", 2.2),
        ("star", "#ffffff", 0.9, 0.0, "#eaf2ff", 1.8),
        ("poster_a", "#d8793f", 0.85),
        ("poster_b", "#2f4d70", 0.85),
        ("poster_c", "#e8cf9a", 0.85),
        ("book_a", "#8c4a3c", 0.7),
        ("book_b", "#3f5d78", 0.7),
        ("book_c", "#c9a85c", 0.7),
        ("plant", "#3f6b46", 0.85),
        ("pot", "#8a5a3c", 0.75),
        ("rug_skirt", "#26303f", 0.98),
    ]
    for d in defs:
        name, color, rough = d[0], d[1], d[2]
        metal = d[3] if len(d) > 3 else 0.0
        emis = d[4] if len(d) > 4 else None
        estr = d[5] if len(d) > 5 else 0.0
        lib[name] = Material(name, color, rough, metallic=metal, emissive=emis, emissive_strength=estr)
    return lib


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def rounded_rect(w, h, r, n=6):
    """Rounded rectangle outline centred on the origin."""
    pts = []
    corners = [(w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90),
               (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)]
    for cx, cy, a0 in corners:
        for i in range(n):
            a = math.radians(a0 + 90.0 * i / (n - 1))
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return np.array(pts)


def sheet(fn, nu=10, nv=10, mat="wall", smooth=False, name="sheet"):
    return _surface(fn, nu, nv, mat, smooth, close_u=False, name=name)


# --------------------------------------------------------------------------- #
# parts
# --------------------------------------------------------------------------- #
def build_floor():
    parts = [plane(FLOOR_D, WALL_W, 1, 1, mat="floor_line").rotate((1, 0, 0), -90).translate(0, -0.004, 0)]
    n = 12
    plank = WALL_W / n
    for i in range(n):
        x = -WALL_W / 2 + plank * (i + 0.5)
        m = "floor" if i % 2 == 0 else "floor_alt"
        parts.append(box((plank - 0.004, 0.03, FLOOR_D - 0.02), center=(x, -0.015, 0.0), mat=m))
    # boards run along z: thin grooves every 1.1 m for a plank read
    for k in range(1, 3):
        z = -FLOOR_D / 2 + FLOOR_D * k / 3.0
        parts.append(box((WALL_W, 0.004, 0.008), center=(0, 0.001, z), mat="floor_line"))
    return merge(*parts, name="floor")


def build_walls():
    parts = []
    # back wall (two slabs so nothing overlaps the window light patch)
    parts.append(box((WALL_W, CEIL_Y, 0.14), center=(0, CEIL_Y / 2, BACK_Z - 0.07), mat="wall"))
    # right wall
    parts.append(box((0.14, CEIL_Y, FLOOR_D + 0.6), center=(RIGHT_X + 0.07, CEIL_Y / 2, -0.55), mat="wall"))
    # left wall
    parts.append(box((0.14, CEIL_Y, FLOOR_D + 0.6), center=(LEFT_X - 0.07, CEIL_Y / 2, -0.55), mat="wall"))
    # ceiling
    parts.append(box((WALL_W + 0.4, 0.12, FLOOR_D + 0.8), center=(0, CEIL_Y + 0.06, -0.55), mat="ceiling"))
    # skirting boards
    parts.append(box((WALL_W, 0.10, 0.035), center=(0, 0.05, BACK_Z + 0.017), mat="wall_trim"))
    parts.append(box((0.035, 0.10, FLOOR_D + 0.6), center=(RIGHT_X - 0.017, 0.05, -0.55), mat="wall_trim"))
    parts.append(box((0.035, 0.10, FLOOR_D + 0.6), center=(LEFT_X + 0.017, 0.05, -0.55), mat="wall_trim"))
    return merge(*parts, name="walls")


def build_window():
    x0, x1 = WIN_X
    y0, y1 = WIN_Y
    w, h = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    zg = BACK_Z + 0.016          # glass sits just in front of the wall
    zf = BACK_Z + 0.055          # frame / mullions proud of the glass
    parts = []
    parts.append(plane(w, h, 2, 2, mat="night_sky").translate(cx, cy, zg))
    parts.append(plane(w * 0.995, h * 0.46, 1, 1, mat="sky_deep").translate(cx, cy - h * 0.265, zg + 0.002))
    moon = superellipsoid(0.082, 0.082, 0.026, u=22, v=14, e1=1.0, e2=1.0, mat="moon", smooth=True)
    parts.append(moon.translate(cx + 0.30, cy + 0.30, zg + 0.006))
    rng = np.random.default_rng(7)
    for _ in range(18):
        sx = cx + rng.uniform(-0.46, 0.46)
        sy = cy + rng.uniform(-0.50, 0.50)
        if abs(sx - (cx + 0.30)) < 0.14 and abs(sy - (cy + 0.30)) < 0.14:
            continue
        r = rng.uniform(0.007, 0.014)
        parts.append(box((r, r, 0.006), center=(sx, sy, zg + 0.004), mat="star"))
    f = 0.055
    dz = 0.085
    parts.append(box((w + 2 * f, f, dz), center=(cx, y1 + f / 2, zf), mat="frame_wood"))
    parts.append(box((w + 2 * f, f, dz), center=(cx, y0 - f / 2, zf), mat="frame_wood"))
    parts.append(box((f, h + 2 * f, dz), center=(x0 - f / 2, cy, zf), mat="frame_wood"))
    parts.append(box((f, h + 2 * f, dz), center=(x1 + f / 2, cy, zf), mat="frame_wood"))
    parts.append(box((0.030, h, 0.045), center=(cx, cy, zf + 0.02), mat="frame_wood"))
    parts.append(box((w, 0.028, 0.045), center=(cx, cy + 0.10, zf + 0.02), mat="frame_wood"))
    parts.append(box((w + 0.26, 0.045, 0.15), center=(cx, y0 - f, BACK_Z + 0.09), mat="frame_wood"))
    return merge(*parts, name="window")


def build_curtains():
    parts = []
    x0, x1 = WIN_X
    parts.append(capsule_between((x0 - 0.42, 2.18, BACK_Z + 0.17), (x1 + 0.40, 2.18, BACK_Z + 0.17), 0.016, mat="rod", seg=10))
    for x in (x0 - 0.44, x1 + 0.42):
        parts.append(superellipsoid(0.032, 0.032, 0.032, u=12, v=8, e1=0.9, e2=0.9, mat="rod",
                                    smooth=True).translate(x, 2.18, BACK_Z + 0.17))

    def panel(x0, width, mat, folds=3.0, amp=0.030):
        def fn(u, v):
            y = 2.18 - u * 1.90
            x = x0 + v * width + amp * math.sin(v * folds * 2 * math.pi) * (0.25 + 0.75 * u)
            z = BACK_Z + 0.155 + 0.055 * math.cos(v * folds * 2 * math.pi) * (0.30 + 0.70 * u) - 0.055 * u * u
            return np.array([x, y, z])
        return sheet(fn, nu=14, nv=30, mat=mat, smooth=False, name="curtain")

    parts.append(panel(WIN_X[0] - 0.42, 0.40, "curtain"))
    parts.append(panel(WIN_X[1] + 0.02, 0.40, "curtain"))
    return merge(*parts, name="curtains")


def _blanket_fn(x0, x1, z0, z1, y_top, drop):
    """Cloth over the lower half of the mattress with a hanging front edge."""
    def fn(u, v):
        # u: 0 = head end of the blanket, 1 = foot; v: 0 -> 1 across the bed
        x = x0 + v * (x1 - x0)
        z = z0 + u * (z1 - z0)
        sag = 0.012 * math.sin(v * 6.5 * math.pi) * math.sin(u * math.pi * 0.8)
        wrk = 0.010 * math.sin(v * 3.1 * math.pi + 0.7)
        return np.array([x + 0.006 * math.sin(u * 9.0), y_top + sag + wrk, z])
    return fn


def build_bed():
    x0, x1 = BED_X
    z0, z1 = BED_Z
    cx = (x0 + x1) / 2
    cz = (z0 + z1) / 2
    w = x1 - x0
    d = z1 - z0
    parts = []
    # legs
    for sx in (x0 + 0.07, x1 - 0.07):
        for sz in (z0 + 0.07, z1 - 0.07):
            parts.append(box((0.075, 0.16, 0.075), center=(sx, 0.08, sz), mat="bedframe"))
    # frame
    parts.append(box((w, 0.24, d), center=(cx, 0.28, cz), mat="bedframe"))
    parts.append(box((w + 0.06, 0.055, d + 0.06), center=(cx, 0.415, cz), mat="bedframe"))
    # mattress
    parts.append(superellipsoid(w / 2 - 0.015, 0.090, d / 2 - 0.015, u=18, v=12, e1=0.40, e2=0.40,
                                mat="mattress", smooth=True).translate(cx, 0.490, cz))
    # fitted sheet over the head half
    parts.append(superellipsoid(w / 2 - 0.008, 0.055, 0.42, u=18, v=10, e1=0.38, e2=0.40,
                                mat="sheet", smooth=True).translate(cx, 0.545, z0 + 0.44))
    # duvet: a plump volume over the foot two thirds
    parts.append(superellipsoid(w / 2 - 0.004, 0.080, d * 0.36, u=20, v=12, e1=0.44, e2=0.40,
                                mat="blanket", smooth=True).translate(cx, 0.575, cz + 0.20))
    # folded top edge of the duvet
    parts.append(capsule_between((x0 + 0.02, 0.588, cz - 0.14), (x1 - 0.02, 0.588, cz - 0.14), 0.036,
                                 mat="blanket_dark", seg=14))

    def hang(u, v):
        # u: 0 top -> 1 bottom, v: across the foot
        x = x0 + 0.012 + v * (w - 0.024)
        y = 0.625 - u * 0.36
        z = z1 - 0.04 + 0.030 * math.sin(v * 5.0 * math.pi) * (0.25 + 0.75 * u) + 0.012 * u
        return np.array([x, y, z])
    parts.append(sheet(hang, nu=10, nv=14, mat="blanket_dark", smooth=True, name="blanket_hang"))

    # pillows
    for px, tilt in ((x0 + 0.28, -4), (x1 - 0.28, 5)):
        p = superellipsoid(0.235, 0.082, 0.155, u=16, v=11, e1=0.55, e2=0.55, mat="pillow", smooth=True)
        parts.append(p.rotate((0, 1, 0), tilt).rotate((1, 0, 0), -8).translate(px, 0.615, z0 + 0.28))
    # headboard
    parts.append(box((w + 0.04, 0.62, 0.075), center=(cx, 0.62, z0 - 0.02), mat="bedframe"))
    parts.append(box((w + 0.10, 0.06, 0.11), center=(cx, 0.95, z0 - 0.02), mat="bedframe"))
    return merge(*parts, name="bed")


def build_nightstand():
    cx, cz = 1.02, -1.42
    parts = []
    for sx in (-0.17, 0.17):
        for sz in (-0.17, 0.17):
            parts.append(box((0.045, 0.10, 0.045), center=(cx + sx, 0.05, cz + sz), mat="nightstand"))
    parts.append(box((0.42, 0.44, 0.40), center=(cx, 0.31, cz), mat="nightstand"))
    parts.append(box((0.46, 0.035, 0.44), center=(cx, 0.545, cz), mat="nightstand"))
    parts.append(box((0.37, 0.15, 0.012), center=(cx, 0.40, cz + 0.203), mat="drawer"))
    parts.append(superellipsoid(0.022, 0.016, 0.016, u=10, v=8, e1=0.9, e2=0.9, mat="rod",
                                smooth=True).translate(cx, 0.40, cz + 0.214))
    # lamp
    lx, ly, lz = DESK_LAMP
    parts.append(cylinder(0.075, 0.068, 0.030, seg=18, center=(lx, 0.578, lz), mat="lamp_base", smooth=True))
    parts.append(capsule_between((lx, 0.59, lz), (lx, 0.79, lz), 0.017, mat="lamp_base", seg=10))
    shade = revolve([(0.075, 0.0), (0.098, 0.05), (0.108, 0.16), (0.104, 0.185)],
                    seg=20, mat="lamp_shade", smooth=True, cap_top=True)
    parts.append(shade.translate(lx, 0.685, lz))
    # a book + mug on the nightstand
    parts.append(box((0.15, 0.028, 0.11), center=(cx + 0.10, 0.578, cz + 0.10), mat="book_b").rotate((0, 1, 0), 8))
    parts.append(box((0.14, 0.022, 0.10), center=(cx + 0.10, 0.601, cz + 0.10), mat="book_c").rotate((0, 1, 0), -5))
    parts.append(revolve([(0.032, 0.0), (0.036, 0.02), (0.034, 0.085), (0.030, 0.09)],
                         seg=14, mat="pillow", smooth=True).translate(cx - 0.12, 0.565, cz + 0.08))
    return merge(*parts, name="nightstand")


def build_rug():
    parts = []
    outer = rounded_rect(1.70, 1.24, 0.16)
    parts.append(extrude(outer, 0.014, mat="rug", name="rug").rotate((1, 0, 0), -90).translate(0.05, 0.008, -0.40))
    inner = rounded_rect(1.44, 1.00, 0.12)
    parts.append(extrude(inner, 0.004, mat="rug_alt", name="rug_in").rotate((1, 0, 0), -90).translate(0.05, 0.017, -0.40))
    band = rounded_rect(1.56, 1.12, 0.14)
    parts.append(extrude(band, 0.003, mat="rug_skirt", name="rug_band").rotate((1, 0, 0), -90).translate(0.05, 0.019, -0.40))
    return merge(*parts, name="rug")


def build_wall_decor():
    parts = []
    # poster
    px, py, pz = 1.14, 1.38, BACK_Z + 0.02
    parts.append(box((0.46, 0.62, 0.028), center=(px, py, pz), mat="frame_wood"))
    parts.append(box((0.40, 0.56, 0.012), center=(px, py, pz + 0.018), mat="poster_b"))
    parts.append(box((0.40, 0.26, 0.008), center=(px, py - 0.14, pz + 0.026), mat="poster_a"))
    parts.append(superellipsoid(0.09, 0.09, 0.006, u=20, v=12, e1=1.0, e2=1.0, mat="poster_c",
                                smooth=True).translate(px, py + 0.11, pz + 0.026))
    # shelf with books + plant
    sx, sy = 1.30, 1.88
    parts.append(box((0.72, 0.035, 0.19), center=(sx, sy, BACK_Z + 0.11), mat="frame_wood"))
    bx = sx - 0.28
    for i, (wdt, hgt, mat) in enumerate(((0.035, 0.19, "book_a"), (0.030, 0.16, "book_b"),
                                         (0.040, 0.21, "book_c"), (0.028, 0.15, "book_a"))):
        parts.append(box((wdt, hgt, 0.145), center=(bx + i * 0.042, sy + 0.017 + hgt / 2, BACK_Z + 0.11),
                         mat=mat).rotate((0, 0, 1), (i - 1.5) * 1.5))
    # plant
    parts.append(revolve([(0.045, 0.0), (0.055, 0.02), (0.052, 0.075)], seg=14, mat="pot",
                         smooth=True).translate(sx + 0.20, sy + 0.017, BACK_Z + 0.11))
    for a in range(5):
        ang = a * 72.0
        leaf = superellipsoid(0.045, 0.075, 0.018, u=10, v=8, e1=0.9, e2=0.85, mat="plant", smooth=True)
        leaf = leaf.rotate((1, 0, 0), -28).rotate((0, 1, 0), math.cos(math.radians(ang)) * 22)
        parts.append(leaf.rotate((0, 1, 0), ang).translate(sx + 0.20, sy + 0.12, BACK_Z + 0.11))
    return merge(*parts, name="decor")


def build_room():
    """Return the whole room as one mesh (static set dressing)."""
    return merge(
        build_floor(),
        build_walls(),
        build_window(),
        build_curtains(),
        build_bed(),
        build_nightstand(),
        build_rug(),
        build_wall_decor(),
        name="room",
    )


# --------------------------------------------------------------------------- #
# lighting + camera
# --------------------------------------------------------------------------- #
def room_lights(shadows=True):
    return [
        # moonlight pouring in through the window
        Sun(direction=(0.28, -0.42, 0.86), color=(0.42, 0.60, 1.00), intensity=3.4,
            shadow_center=(0.05, 0.70, -0.35), shadow_extent=1.9, shadow_res=1500,
            shadow_bias=0.0035),
        # warm bedside lamp
        PointLight(position=DESK_LAMP, color=(1.00, 0.68, 0.38), intensity=5.2, range=4.0, shadows=shadows),
        # cool bounce from the window onto the room
        PointLight(position=(0.20, 1.35, BACK_Z + 0.40), color=(0.34, 0.50, 1.00), intensity=4.6,
                   range=5.0, shadows=False),
        # faint warm kicker from the far side so silhouettes read
        PointLight(position=(1.45, 1.20, 1.05), color=(0.55, 0.45, 0.62), intensity=1.8, range=4.8,
                   shadows=False),
    ]


def room_environment():
    return Environment(sky=(0.105, 0.125, 0.205), ground=(0.048, 0.048, 0.072), ambient=1.0)


def room_scene(lib, extra=()):
    from .render import Scene

    sc = Scene(materials=lib)
    sc.add(build_room())
    for m in extra:
        sc.add(m)
    sc.lights = room_lights()
    sc.env = room_environment()
    return sc
