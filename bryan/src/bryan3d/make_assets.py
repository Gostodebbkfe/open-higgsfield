"""Builds every Stage-1 deliverable image for Bryan (turnaround, expression
board, poses, room, lighting/materials, closeups, the big character board and
the HTML gallery).

Usage:  python3 -m bryan3d.make_assets [--quick]
"""

import argparse
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import character as C
from . import poses as PZ
from . import room as R
from .mesh import merge
from .render import (Camera, Environment, Material, PointLight, Scene, Sun,
                     render)
from .rig import Skin

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RENDERS = os.path.join(ROOT, "renders")
BOARDS = os.path.join(ROOT, "boards")

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

BG_TOP = (18, 26, 44)
BG_BOT = (9, 13, 22)
ACCENT = (232, 138, 74)
INK = (238, 240, 246)
MUTED = (150, 160, 180)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def font(size, bold=True):
    return ImageFont.truetype(FONT_B if bold else FONT_R, size)


def build_character():
    parts, skel, lib = C.build_bryan()
    R.add_materials(lib)
    return parts, skel, lib


def ch_mesh(parts, skel, pose=None, offset=(0.0, 0.0)):
    skel.set_pose(pose or {})
    ms = [Skin(p.mesh, skel, *C.skin_slots(p, skel)).deformed() for p in parts]
    m = merge(*ms, name="bryan")
    if offset != (0.0, 0.0):
        m = m.translate(offset[0], 0.0, offset[1])
    return m


def studio_scene(lib, mesh, warm=True, floor=True):
    sc = Scene(materials=lib)
    sc.add(mesh)
    if floor:
        if "__floor" not in lib:
            lib["__floor"] = Material("__floor", "#2c3550", 0.72)
        from .mesh import plane
        sc.add(plane(70, 70, 1, 1, mat="__floor").rotate((1, 0, 0), -90))
    sc.lights = [
        Sun(direction=(0.55, -0.62, -0.55), color=(0.80, 0.87, 1.00), intensity=2.7,
            shadow_center=(0, 0.9, 0), shadow_extent=1.6, shadow_res=1400, shadow_bias=0.004),
        PointLight(position=(-1.7, 2.1, -2.1), color=(0.50, 0.62, 1.00), intensity=3.2,
                   range=11, shadows=False),
        PointLight(position=(1.7, 1.45, -1.5), color=(1.00, 0.62, 0.30),
                   intensity=2.4 if warm else 1.2, range=8, shadows=False),
    ]
    sc.env = Environment(sky=(0.24, 0.28, 0.44), ground=(0.07, 0.07, 0.11), ambient=1.0)
    return sc


def bg(w, h):
    """Vertical gradient backdrop."""
    top = np.array(BG_TOP, float)
    bot = np.array(BG_BOT, float)
    t = np.linspace(0, 1, h)[:, None, None] ** 1.35
    arr = top[None, None, :] * (1 - t) + bot[None, None, :] * t
    arr = np.repeat(arr, w, axis=1)
    # subtle vignette
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    arr *= np.clip(1.0 - 0.20 * r**2, 0, 1)[:, :, None]
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def panel(img, w, h):
    """Fit a render into a panel with the background showing through."""
    canvas = bg(w, h)
    im = img.convert("RGB")
    canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return canvas


def label(img, title, sub=None, x=28, y=20, size=30, sub_size=20, color=INK):
    d = ImageDraw.Draw(img, "RGBA")
    d.text((x, y), title, font=font(size), fill=color)
    if sub:
        d.text((x, y + size + 6), sub, font=font(sub_size, False), fill=MUTED)
    return img


def caption_strip(img, text, h=64):
    out = Image.new("RGB", (img.width, img.height + h), BG_BOT)
    out.paste(img, (0, h))
    d = ImageDraw.Draw(out)
    d.text((28, h // 2 - 13), text, font=font(23), fill=INK)
    return out


def grid(images, cols, w, h, pad=0):
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h), BG_BOT)
    for i, im in enumerate(images):
        sheet.paste(im, ((i % cols) * w, (i // cols) * h))
    return sheet


# --------------------------------------------------------------------------- #
# individual renders
# --------------------------------------------------------------------------- #
def render_turnaround(parts, skel, lib, quick=False):
    ss = 1 if quick else 2
    W, H = 560, 900
    views = [("FRENTE", 0.0), ("3/4", 38.0), ("PERFIL E", 90.0), ("3/4 COSTAS", 142.0),
             ("COSTAS", 180.0), ("PERFIL D", 270.0)]
    out = []
    for _, ang in views:
        m = ch_mesh(parts, skel)
        m = m.rotate((0, 1, 0), ang)
        sc = studio_scene(lib, m)
        dist = 3.80
        cam = Camera(eye=(0, 0.86, dist), target=(0, 0.82, 0), fov=33)
        img = render(sc, cam, W, H, ss=ss, exposure=0.90, bloom=0.34, vignette=0.30,
                     grain=0.006, shadows=True)
        out.append(panel(img, 640, 900))
    sheet = Image.new("RGB", (len(out) * W, H), BG_BOT)
    for i, im in enumerate(out):
        sheet.paste(im, (i * W, 0))
        d = ImageDraw.Draw(sheet)
        nm = views[i][0]
        d.text((26 + i * W, 852), nm, font=font(24), fill=ACCENT)
    return sheet


def render_expressions(parts, skel, lib, quick=False):
    ss = 1 if quick else 2
    W, H = 500, 560
    tiles = []
    for name in PZ.EXPRESSION_ORDER:
        pose = PZ.expression(name)
        # bust: head + shoulders so the heads read as attached bodies
        m = ch_mesh(parts, skel, pose)
        sc = studio_scene(lib, m, floor=False)
        cam = Camera(eye=(0.06, 1.38, 1.32), target=(0.0, 1.34, 0.0), fov=26)
        img = render(sc, cam, W, H, ss=ss, exposure=0.84, bloom=0.30, vignette=0.26,
                     grain=0.005, shadows=True)
        im = panel(img, W, H)
        d = ImageDraw.Draw(im)
        d.rectangle((0, H - 54, W, H), fill=(12, 16, 26))
        d.text((20, H - 40), name.upper(), font=font(26), fill=ACCENT)
        tiles.append(im)
    return grid(tiles, 4, W, H)


def render_poses(parts, skel, lib, quick=False):
    ss = 1 if quick else 2
    W, H = 520, 860
    names = ["repouso / rest", "bocejo+alongar", "sentado na cama", "caminhando", "aceno / wave"]
    poses = [
        {},
        PZ.merge_poses(PZ.arms(up=140.0, elbow=-10.0), PZ.expression("yawn"),
                       {"spine": (-5.0, 0, 0)}),
        PZ.merge_poses(PZ.sitting(), PZ.arms(up=-6.0, forward=-14.0, elbow=-24.0),
                       {"spine": (10.0, 0, 0), "neck": (10.0, 0, 0), "head": (8.0, 0, 0)}),
        PZ.merge_poses(PZ.walk_pose(1.1), PZ.eyes(1.0), PZ.mouth(0.003, 0.0)),
        PZ.merge_poses(PZ.arms(up=95.0, out=-18.0, elbow=-64.0), PZ.expression("joy"),
                       {"head": (-2.0, 0, 3.0), "chest": (0, 0, -3.0)}),
    ]
    tiles = []
    for i, (nm, pose) in enumerate(zip(names, poses)):
        m = ch_mesh(parts, skel, pose)
        if "sentado" in nm:
            m = m.translate(0, 0, 0.0)
        sc = studio_scene(lib, m, floor="sentado" not in nm)
        if "sentado" in nm:
            # show the bed under him
            sc.add(R.build_bed().translate(1.10, 0, -0.30))
        cam = Camera(eye=(0, 0.96, 3.65), target=(0, 0.84, 0), fov=33)
        img = render(sc, cam, W, H, ss=ss, exposure=0.90, bloom=0.32, vignette=0.30,
                     grain=0.005, shadows=True)
        im = panel(img, W, H)
        d = ImageDraw.Draw(im)
        d.text((22, H - 44), nm, font=font(22), fill=ACCENT)
        tiles.append(im)
    return grid(tiles, 3, W, H)


def render_closeups(parts, skel, lib, quick=False):
    ss = 1 if quick else 2
    W, H = 520, 640
    shots = [("frente", 0.0, PZ.expression("neutral")),
             ("3/4", 34.0, PZ.expression("joy")),
             ("perfil", 82.0, PZ.expression("neutral")),
             ("bocejo", 16.0, PZ.expression("yawn"))]
    tiles = []
    for nm, ang, pose in shots:
        m = ch_mesh(parts, skel, pose)
        m = m.translate(0, -1.33, 0).rotate((0, 1, 0), ang).translate(0, 1.33, 0)
        sc = studio_scene(lib, m, floor=False)
        cam = Camera(eye=(0, 1.37, 1.30), target=(0, 1.33, 0), fov=25)
        img = render(sc, cam, W, H, ss=ss, exposure=0.84, bloom=0.30, vignette=0.26,
                     grain=0.004, shadows=True)
        im = panel(img, W, H)
        ImageDraw.Draw(im).text((20, H - 40), nm, font=font(22), fill=ACCENT)
        tiles.append(im)
    return grid(tiles, 2, W, H)


def render_details(parts, skel, lib, quick=False):
    """Close-ups demanded by the brief: hair, hands, garment folds, sneaker."""
    ss = 1 if quick else 2
    W, H = 540, 620
    shots = [
        ("CABELO", (0.42, 1.72, 0.86), (0.0, 1.42, -0.02), 30.0, None),
        ("MAOS", (0.50, 0.66, 0.86), (0.16, 0.55, 0.02), 24.0, None),
        ("CAPUZ / BOLSO", (1.02, 1.06, 0.62), (0.02, 0.90, -0.02), 32.0, None),
        ("TENIS", (0.46, 0.34, 0.92), (0.06, 0.09, 0.04), 25.0, None),
    ]
    tiles = []
    for nm, eye, tgt, fov, pose in shots:
        m = ch_mesh(parts, skel, pose)
        sc = studio_scene(lib, m, floor=False)
        cam = Camera(eye=eye, target=tgt, fov=fov)
        img = render(sc, cam, W, H, ss=ss, exposure=0.90, bloom=0.30, vignette=0.28,
                     grain=0.004, shadows=True)
        im = panel(img, W, H)
        d = ImageDraw.Draw(im)
        d.rectangle((0, H - 50, W, H), fill=(12, 16, 26))
        d.text((20, H - 36), nm, font=font(22), fill=ACCENT)
        tiles.append(im)
    return grid(tiles, 2, W, H)


def render_room(lib, quick=False, with_character=None, wide=True):
    sc = R.room_scene(lib, [with_character] if with_character is not None else [])
    if wide:
        cam = Camera(eye=(1.48, 1.46, 1.98), target=(-0.34, 0.82, -0.72), fov=50)
        w, h = 1280, 760
    else:
        cam = Camera(eye=(0.10, 1.36, 0.82), target=(0.20, 1.32, -1.75), fov=48)
        w, h = 980, 760
    return render(sc, cam, w, h, ss=1 if quick else 2, exposure=0.88, bloom=0.28,
                  vignette=0.34, grain=0.006, shadows=True)


def render_lighting(lib, quick=False):
    """Three lighting setups + a material palette row."""
    ss = 1 if quick else 2
    parts, skel, _ = build_character()
    W, H = 560, 700
    tiles = []

    def setup(kind, mesh):
        sc = Scene(materials=lib)
        sc.add(mesh)
        from .mesh import plane
        if "__floor" not in lib:
            lib["__floor"] = Material("__floor", "#2c3550", 0.72)
        sc.add(plane(70, 70, 1, 1, mat="__floor").rotate((1, 0, 0), -90))
        if kind == "moon":
            sc.lights = [Sun(direction=(0.30, -0.45, 0.84), color=(0.42, 0.60, 1.0),
                             intensity=5.5, shadow_center=(0, 0.9, 0), shadow_extent=1.8,
                             shadow_res=1300, shadow_bias=0.004),
                         PointLight(position=(-1.8, 1.9, -2.0), color=(0.30, 0.42, 0.95),
                                    intensity=2.4, range=9, shadows=False)]
            sc.env = Environment(sky=(0.10, 0.13, 0.24), ground=(0.04, 0.05, 0.09), ambient=1.0)
        elif kind == "lamp":
            sc.lights = [PointLight(position=(-0.85, 1.25, -0.55), color=(1.0, 0.66, 0.34),
                                    intensity=7.0, range=5.0, shadows=True, shadow_res=800),
                         PointLight(position=(0.9, 1.6, -1.2), color=(0.35, 0.45, 0.85),
                                    intensity=1.6, range=8, shadows=False)]
            sc.env = Environment(sky=(0.09, 0.09, 0.14), ground=(0.05, 0.04, 0.04), ambient=1.0)
        else:
            sc = studio_scene(lib, mesh)
        return sc

    m = ch_mesh(parts, skel)
    for nm, kind, sub in [("LUAR / moonlight", "moon", "luz fria pela janela"),
                          ("LUMINÁRIA / lamp", "lamp", "luz quente no quarto"),
                          ("ESTÚDIO / 3-point", "studio", "apresentação de material")]:
        sc = setup(kind, m if kind != "studio" else m)
        cam = Camera(eye=(0.62, 1.02, 4.15), target=(0, 0.88, 0), fov=28)
        img = render(sc, cam, W, H, ss=ss, exposure=0.86 if kind != "lamp" else 0.95,
                     bloom=0.30, vignette=0.30, grain=0.005, shadows=True)
        im = panel(img, W, H)
        d = ImageDraw.Draw(im)
        d.text((22, 20), nm, font=font(25), fill=ACCENT)
        d.text((22, 52), sub, font=font(19, False), fill=MUTED)
        tiles.append(im)
    return grid(tiles, 3, W, H)


def render_materials(lib, quick=False):
    """One sphere per material, each with its name under a dark strip."""
    ss = 1 if quick else 2
    from .mesh import sphere_patch
    names = ["skin", "skin_hot", "ear_inner", "hair", "hair_hi", "brow", "eye_white", "iris",
             "hoodie", "hoodie_dark", "pants", "shoe_black", "shoe_white", "sole", "blanket",
             "curtain", "lamp_shade", "frame_wood", "rug", "moon", "night_sky", "plant",
             "bedframe", "wall"]
    cell_w, cell_h = 210, 250
    cols = 8
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), BG_BOT)
    for i, nm in enumerate(names):
        sc = Scene(materials=lib)
        sc.add(sphere_patch(0.105, 0, np.pi * 2, -np.pi / 2, np.pi / 2, nu=24, nv=18,
                            mat=nm, smooth=True, center=(0, 0, 0)))
        sc.lights = [Sun(direction=(0.40, -0.45, 0.80), color=(1.0, 0.97, 0.92), intensity=2.2,
                         shadow_center=(0, 0, 0), shadow_extent=0.4, shadow_res=500,
                         shadow_bias=0.001),
                     PointLight(position=(-1.1, 0.9, 1.0), color=(0.55, 0.68, 1.0),
                                intensity=1.8, range=8, shadows=False),
                     PointLight(position=(0.9, 0.2, 0.8), color=(1.0, 0.68, 0.38),
                                intensity=1.2, range=6, shadows=False)]
        sc.env = Environment(sky=(0.20, 0.22, 0.30), ground=(0.05, 0.05, 0.07), ambient=1.0)
        cam = Camera(eye=(0, 0.10, 0.62), target=(0, 0, 0), fov=34)
        img = render(sc, cam, cell_w, cell_h - 34, ss=ss, exposure=0.92, bloom=0.20,
                     vignette=0.16, grain=0.003, shadows=True)
        x = (i % cols) * cell_w
        y = (i // cols) * cell_h
        sheet.paste(img, (x, y))
        d = ImageDraw.Draw(sheet)
        d.rectangle((x, y + cell_h - 34, x + cell_w, y + cell_h), fill=(12, 16, 26))
        d.text((x + 10, y + cell_h - 27), nm, font=font(17), fill=INK)
    return sheet


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args(argv)
    os.makedirs(RENDERS, exist_ok=True)
    os.makedirs(BOARDS, exist_ok=True)
    only = set(a.only.split(",")) if a.only else None
    t0 = time.time()

    def want(k):
        return only is None or k in only

    parts, skel, lib = build_character()

    if want("turnaround"):
        t = time.time()
        img = render_turnaround(parts, skel, lib, a.quick)
        img.save(os.path.join(RENDERS, "turnaround.png"))
        print("turnaround", round(time.time() - t, 1))
    if want("expressions"):
        t = time.time()
        img = render_expressions(parts, skel, lib, a.quick)
        img.save(os.path.join(RENDERS, "expressions.png"))
        print("expressions", round(time.time() - t, 1))
    if want("poses"):
        t = time.time()
        img = render_poses(parts, skel, lib, a.quick)
        img.save(os.path.join(RENDERS, "poses.png"))
        print("poses", round(time.time() - t, 1))
    if want("closeups"):
        t = time.time()
        img = render_closeups(parts, skel, lib, a.quick)
        img.save(os.path.join(RENDERS, "closeups.png"))
        print("closeups", round(time.time() - t, 1))
    if want("details"):
        t = time.time()
        img = render_details(parts, skel, lib, a.quick)
        img.save(os.path.join(RENDERS, "details.png"))
        print("details", round(time.time() - t, 1))
    if want("room"):
        t = time.time()
        render_room(lib, a.quick).save(os.path.join(RENDERS, "room.png"))
        render_room(lib, a.quick, wide=False).save(os.path.join(RENDERS, "room_window.png"))
        print("room", round(time.time() - t, 1))
    if want("scene"):
        t = time.time()
        m = ch_mesh(parts, skel, PZ.merge_poses(PZ.arms(up=-4.0, forward=-6.0),
                                                PZ.expression("sleepy")),
                    offset=(-0.35, 0.30))
        render_room(lib, a.quick, with_character=m).save(
            os.path.join(RENDERS, "mise_en_scene.png"))
        print("scene", round(time.time() - t, 1))
    if want("lighting"):
        t = time.time()
        render_lighting(lib, a.quick).save(os.path.join(RENDERS, "lighting_materials.png"))
        print("lighting", round(time.time() - t, 1))
    if want("materials"):
        t = time.time()
        render_materials(lib, a.quick).save(os.path.join(RENDERS, "materials.png"))
        print("materials", round(time.time() - t, 1))
    print("total", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
