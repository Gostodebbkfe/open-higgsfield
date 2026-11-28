#!/usr/bin/env python3
"""Render a 10 s, 1080x1920, 30 fps technical 3D animation of the B4D mechanism.

Headless Blender/Cycles CPU reconstruction. It is an authorial approximation
based on public references and technical documentation, not a certified
dimensional replica. The original supplied WAV/JPGs were not present in this
workspace, so the narration was regenerated with the previously selected
Portuguese voice and the master WAV was rebuilt to exactly 480000 samples.

Run through scripts/kwid-video/render.sh so the X/GL loader stubs are used.
Environment:
  KWID_SMOKE=1      render four inspection frames and exit
  KWID_W/KWID_H     internal Cycles resolution (default 288x512)
  KWID_SAMPLES      Cycles samples (default 12; smoke default 8)
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import imageio_ffmpeg

import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "public" / "kwid"
CONTENT = ROOT / "content" / "kwid" / "audio"
SRC = ROOT / "src" / "kwid"
FONT = ROOT / "public" / "wifi" / "Inter.ttf"
WAV = CONTENT / "Kwid_10s_mestre.wav"
TIMINGS = CONTENT / "phrase-timings.json"
TMP = Path("/tmp/kwid-frames")

W, H, FPS, DURATION = 1080, 1920, 30, 10.0
FRAMES = int(FPS * DURATION)
SMOKE = os.environ.get("KWID_SMOKE") == "1"
RW = int(os.environ.get("KWID_W", "288"))
RH = int(os.environ.get("KWID_H", "512"))
assert RW * 16 == RH * 9
SAMPLES = int(os.environ.get("KWID_SAMPLES", "8"))

PI = math.pi
CRANK_Z = -0.55
CRANK_R = 0.32
ROD_L = 1.05
DECK_Z = 1.12
CAM_HEIGHT = 1.82
CAM_Y0, CAM_Y1 = -0.30, 0.30
CHAIN_X = -1.20
SPROCKET_CAM_R = 0.50
SPROCKET_CRANK_R = 0.25
CHAIN_PITCH = 0.075
OMEGA = PI                        # 0.5 crank rev/s: deliberately slow motion
CYL_X = (-0.62, 0.0, 0.62)
CYL_PHASE = (0.0, 4 * PI / 3, 8 * PI / 3)
CUT_FRAME = 40                    # 1.30 s

# Camera keys aligned to the four measured narration phrases.
KEYS = [
    (0.00, (3.00, 4.60, 2.20), (0.00, 0.00, 0.40), 60.0),
    (1.30, (2.60, 4.00, 2.00), (0.00, 0.00, 0.35), 62.0),
    (3.90, (2.20, 3.40, 1.70), (0.00, 0.00, 0.30), 65.0),
    (6.20, (-4.40, 2.60, 2.00), (-0.85, 0.00, 0.55), 65.0),
    (8.30, (-3.90, 2.60, 2.60), (-0.45, 0.05, 0.90), 75.0),
    (10.00, (-4.10, 3.00, 2.30), (-0.40, 0.05, 0.80), 65.0),
]

MATS: dict[str, bpy.types.Material] = {}
SOLID_OBJS: list[bpy.types.Object] = []
CUT_OBJS: list[bpy.types.Object] = []
DYNAMIC: dict[str, object] = {}
CHAIN_LINKS: list[bpy.types.Object] = []
CHAIN_PATH: dict[str, object] = {}
CAM: bpy.types.Camera | None = None
SCENE = bpy.context.scene


def mat(name, color, metallic, roughness, noise=False):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1.0)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if noise:
        tex = m.node_tree.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 115.0
        tex.inputs["Detail"].default_value = 3.0
        bump = m.node_tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.16
        bump.inputs["Distance"].default_value = 0.018
        m.node_tree.links.new(tex.outputs["Fac"], bump.inputs["Height"])
        m.node_tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    MATS[name] = m
    return m


def cube(name, loc, half, material, bevel=0.012):
    bpy.ops.mesh.primitive_cube_add(size=2, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = half
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(material)
    if bevel > 0:
        mod = o.modifiers.new("Chamfer", "BEVEL")
        mod.width = min(bevel, min(half) * 0.35)
        mod.segments = 2
    return o


def cylinder(name, radius, depth, loc, material, axis="Z", vertices=32, bevel=0.008):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    o = bpy.context.object
    o.name = name
    if axis == "X":
        o.rotation_euler = (0, math.pi / 2, 0)
    elif axis == "Y":
        o.rotation_euler = (math.pi / 2, 0, 0)
    o.data.materials.append(material)
    if bevel > 0:
        mod = o.modifiers.new("Chamfer", "BEVEL")
        mod.width = min(bevel, radius * 0.18, depth * 0.18)
        mod.segments = 2
    return o


def torus(name, major, minor, loc, material, axis="Z"):
    bpy.ops.mesh.primitive_torus_add(major_segments=48, minor_segments=8, major_radius=major, minor_radius=minor, location=loc)
    o = bpy.context.object
    o.name = name
    if axis == "Y":
        o.rotation_euler = (math.pi / 2, 0, 0)
    elif axis == "X":
        o.rotation_euler = (0, math.pi / 2, 0)
    o.data.materials.append(material)
    return o


def align_capsule(o, a, b):
    v = Vector(b) - Vector(a)
    o.location = (Vector(a) + Vector(b)) * 0.5
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = v.to_track_quat("Z", "Y")
    o.scale.z = max(v.length, 1e-4)


def apply_boolean(o, cutter):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Technical cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    while o.modifiers.find(mod.name) > 0:
        bpy.ops.object.modifier_move_up(modifier=mod.name)
    bpy.ops.object.modifier_apply(modifier=mod.name)


def parent_to(o, empty):
    bpy.context.view_layer.update()
    # Keep the child's local coordinates relative to the rotating empty.
    o.parent = empty


def helix_spring(name, x, y, z0, z1, material, turns=6, radius=0.052):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 2
    curve.bevel_depth = 0.010
    curve.bevel_resolution = 2
    spline = curve.splines.new("POLY")
    n = turns * 12
    spline.points.add(n)
    for i, p in enumerate(spline.points):
        u = i / n
        a = u * turns * 2 * PI
        p.co = (radius * math.cos(a), radius * math.sin(a), u * (z1 - z0), 1.0)
    o = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(o)
    o.location = (x, y, z0)
    o.data.materials.append(material)
    return o


def make_shell(prefix, cutaway):
    objs = []
    alu = MATS["cast"]
    black = MATS["plastic"]
    steel = MATS["steel"]
    dark = MATS["dark"]
    yellow = MATS["yellow"]

    block = cube(f"{prefix}_bloco", (0, 0, 0.15), (1.02, 0.50, 0.97), alu, 0.055)
    head = cube(f"{prefix}_cabecote", (0, 0, 1.34), (1.02, 0.52, 0.26), alu, 0.045)
    cover = cube(f"{prefix}_tampa", (0, 0, 1.88), (1.00, 0.52, 0.28), black, 0.085)
    pan = cube(f"{prefix}_carter", (0, 0, -1.00), (0.95, 0.48, 0.25), alu, 0.070)
    tcover = cube(f"{prefix}_tampa_distribuicao", (-1.05, 0, 0.55), (0.08, 0.55, 1.45), alu, 0.060)
    parts = [block, head, cover, pan, tcover]

    # Timing-cover window: chain remains visible behind a solid frame.
    win = cube(f"{prefix}_janela_cortante", (-1.05, 0, 0.70), (0.12, 0.41, 1.12), dark, 0)
    apply_boolean(tcover, win)
    win.hide_render = True

    if cutaway:
        cutter = cube(f"{prefix}_cortador", (0, 0.36, 0.46), (1.00, 0.34, 1.26), dark, 0)
        for o in parts:
            apply_boolean(o, cutter)
        cutter.hide_render = True

    objs.extend(parts)

    # Black ribbed cover, three coil wells and the yellow oil filler cap.
    for i in range(7):
        y = -0.36 + i * 0.12
        objs.append(cube(f"{prefix}_nervura_tampa_{i}", (0, y, 2.165), (0.94, 0.010, 0.016), black, 0.004))
    for i, x in enumerate(CYL_X):
        objs.append(cylinder(f"{prefix}_bobina_{i}", 0.135, 0.055, (x, 0, 2.10), black, "Z", 32, 0.010))
    cap = cylinder(f"{prefix}_bocal_oleo", 0.130, 0.080, (0.72, -0.28, 2.13), yellow, "Z", 40, 0.012)
    objs.append(cap)

    # Cast ribs on the rear face and bolt bosses on the cover.
    for i in range(5):
        x = -0.85 + i * 0.425
        objs.append(cube(f"{prefix}_nervura_bloco_{i}", (x, -0.50, 0.15), (0.030, 0.022, 0.72), alu, 0.008))
    for i in range(4):
        x = -0.85 + i * 0.56
        for j in range(2):
            y = -0.42 + j * 0.84
            objs.append(cylinder(f"{prefix}_parafuso_{i}_{j}", 0.038, 0.035, (x, y, 2.13), steel, "Z", 16, 0.004))

    # Three circular ports on the front face (solid shell) and rectangular ports on the rear.
    if not cutaway:
        for i, x in enumerate(CYL_X):
            objs.append(cylinder(f"{prefix}_porta_circular_{i}", 0.135, 0.022, (x, 0.525, 1.34), dark, "Y", 40, 0.004))
            objs.append(torus(f"{prefix}_aro_porta_{i}", 0.140, 0.012, (x, 0.530, 1.34), steel, "Y"))
    for i, x in enumerate(CYL_X):
        objs.append(cube(f"{prefix}_porta_retangular_{i}", (x, -0.525, 1.34), (0.17, 0.022, 0.105), dark, 0.012))

    # Oil-pan scallops and a few external bolt heads.
    for i, x in enumerate((-0.65, 0.0, 0.65)):
        objs.append(cylinder(f"{prefix}_carter_ondulado_{i}", 0.060, 0.90, (x, 0, -1.24), alu, "X", 24, 0.008))
    for i, x in enumerate((-0.90, -0.30, 0.30, 0.90)):
        objs.append(cylinder(f"{prefix}_parafuso_bloco_{i}", 0.042, 0.028, (x, -0.505, 0.55), steel, "Y", 16, 0.004))

    for o in objs:
        o.hide_render = False
    return objs


def make_liner(i, x):
    outer = cylinder(f"camisa_{i}_outer", 0.325, 1.40, (x, 0, 0.45), MATS["steel"], "Z", 48, 0)
    inner = cylinder(f"camisa_{i}_inner", 0.295, 1.44, (x, 0, 0.45), MATS["dark"], "Z", 48, 0)
    apply_boolean(outer, inner)
    inner.hide_render = True
    bpy.data.objects.remove(inner, do_unlink=True)
    return outer


def make_sprocket(name, y, z, radius, teeth, material):
    empty = bpy.data.objects.new(f"{name}_eixo", None)
    bpy.context.collection.objects.link(empty)
    empty.location = (CHAIN_X, y, z)
    empty.rotation_mode = "XYZ"
    disc = cylinder(f"{name}_disco", radius, 0.090, (0, 0, 0), material, "X", 64, 0.006)
    parent_to(disc, empty)
    hub = cylinder(f"{name}_cubo", 0.105, 0.110, (0, 0, 0), MATS["steel"], "X", 32, 0.006)
    parent_to(hub, empty)
    bolt = cylinder(f"{name}_parafuso", 0.035, 0.125, (0, 0, 0), MATS["dark"], "X", 16, 0.002)
    parent_to(bolt, empty)
    for k in range(teeth):
        a = k * 2 * PI / teeth
        yy = (radius + 0.012) * math.cos(a)
        zz = (radius + 0.012) * math.sin(a)
        tooth = cube(f"{name}_dente_{k}", (0, yy, zz), (0.038, 0.015, 0.020), MATS["steel"], 0.003)
        tooth.rotation_euler[0] = a
        parent_to(tooth, empty)
    return empty


def build_chain_path():
    centers = np.array([[CAM_Y0, CAM_HEIGHT], [CAM_Y1, CAM_HEIGHT], [0.0, CRANK_Z]], dtype=np.float64)
    radii = np.array([0.54, 0.54, 0.29], dtype=np.float64)
    n = 720
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    normal = np.stack([np.cos(th), np.sin(th)], axis=1)
    support = centers @ normal.T + radii[:, None]
    k = np.argmax(support, axis=0)
    path = centers[k] + radii[k, None] * normal
    path = np.vstack([path, path[0]])
    seg = np.diff(path, axis=0)
    seg_len = np.linalg.norm(seg, axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg_len)])
    return {"path": path, "seg": seg, "seg_len": seg_len, "cum": cum, "length": float(cum[-1])}


def chain_point(s):
    c = CHAIN_PATH
    s = float(s) % c["length"]
    idx = int(np.searchsorted(c["cum"], s, side="right") - 1)
    idx = max(0, min(len(c["seg"]) - 1, idx))
    h = (s - c["cum"][idx]) / max(c["seg_len"][idx], 1e-9)
    p = c["path"][idx] + h * c["seg"][idx]
    d = c["seg"][idx] / max(c["seg_len"][idx], 1e-9)
    return float(p[0]), float(p[1]), float(d[0]), float(d[1])


def make_chain_links(count):
    links = []
    for i in range(count):
        o = cube(f"elo_corrente_{i:03d}", (CHAIN_X, 0, 0), (0.028, 0.012, 0.026), MATS["chain"], 0.005)
        if i % 2 == 0:
            o.scale.x = 1.15
        o.rotation_mode = "QUATERNION"
        links.append(o)
    return links


def build_scene():
    global CAM, CHAIN_PATH, SOLID_OBJS, CUT_OBJS, DYNAMIC, CHAIN_LINKS
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    mat("cast", (0.40, 0.415, 0.43), 0.72, 0.52, noise=True)
    mat("plastic", (0.030, 0.033, 0.038), 0.0, 0.68, noise=True)
    mat("steel", (0.55, 0.57, 0.60), 1.0, 0.25)
    mat("piston", (0.59, 0.60, 0.61), 0.85, 0.36)
    mat("yellow", (0.92, 0.66, 0.08), 0.0, 0.42)
    mat("dark", (0.025, 0.028, 0.032), 0.0, 0.72)
    mat("polymer", (0.040, 0.043, 0.048), 0.0, 0.75)
    mat("chain", (0.46, 0.48, 0.51), 1.0, 0.30)
    mat("valve", (0.62, 0.64, 0.67), 1.0, 0.22)
    mat("floor", (0.016, 0.017, 0.020), 0.25, 0.38)

    world = SCENE.world or bpy.data.worlds.new("Studio black")
    SCENE.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.010, 0.011, 0.014, 1.0)
    bg.inputs["Strength"].default_value = 0.35

    bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, -1.35))
    floor = bpy.context.object
    floor.name = "piso_estudio"
    floor.data.materials.append(MATS["floor"])

    for name, loc, energy, size, color in [
        ("key", (-3.2, 4.5, 5.0), 900, 5.0, (1.0, 0.93, 0.84)),
        ("fill", (4.0, -2.0, 3.2), 300, 4.0, (0.76, 0.84, 1.0)),
        ("rim", (-2.0, -4.0, 4.0), 520, 3.5, (0.86, 0.91, 1.0)),
        ("cutaway", (0.5, 2.2, 1.2), 220, 2.2, (1.0, 0.95, 0.88)),
    ]:
        bpy.ops.object.light_add(type="AREA", location=loc)
        light = bpy.context.object
        light.name = f"luz_{name}"
        light.data.energy = energy
        light.data.color = color
        light.data.shape = "RECTANGLE"
        light.data.size = size
        light.data.size_y = size * 0.65
        light.rotation_euler = (Vector((0, 0, 0.45)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    bpy.ops.object.camera_add(location=KEYS[0][1])
    CAM = bpy.context.object
    CAM.name = "camera_70_85mm"
    CAM.rotation_mode = "QUATERNION"
    CAM.data.sensor_fit = "HORIZONTAL"
    CAM.data.sensor_width = 36.0
    CAM.data.lens = KEYS[0][3]
    CAM.data.dof.use_dof = True
    CAM.data.dof.aperture_fstop = 8.0
    SCENE.camera = CAM

    SOLID_OBJS = make_shell("solido", False)
    CUT_OBJS = make_shell("corte", True)

    # Static cylinder liners and crank main shaft / bearings.
    liners = [make_liner(i, x) for i, x in enumerate(CYL_X)]
    liner_cut = cube("cortador_camisas", (0, 0.36, 0.46), (1.00, 0.34, 1.26), MATS["dark"], 0)
    for liner in liners:
        apply_boolean(liner, liner_cut)
    liner_cut.hide_render = True
    main = cylinder("virabrequim_eixo", 0.090, 2.04, (0, 0, CRANK_Z), MATS["steel"], "X", 48, 0.010)
    saddles = [cube(f"mancal_{i}", (x, 0, CRANK_Z - 0.16), (0.075, 0.20, 0.18), MATS["cast"], 0.025) for i, x in enumerate((-0.90, -0.30, 0.30, 0.90))]

    # Dynamic crank / piston / rod sets.
    pistons, wrist_pins, rings, rods, big_ends, small_ends, crank_pins, webs, counters = [], [], [], [], [], [], [], [], []
    for i, x in enumerate(CYL_X):
        pistons.append(cylinder(f"pistao_{i}", 0.285, 0.300, (x, 0, 0.5), MATS["piston"], "Z", 48, 0.018))
        wrist_pins.append(cylinder(f"pino_pistao_{i}", 0.050, 0.220, (x, 0, 0.5), MATS["steel"], "X", 24, 0.005))
        rings.append([
            torus(f"anel_{i}_a", 0.288, 0.012, (x, 0, 0.575), MATS["steel"]),
            torus(f"anel_{i}_b", 0.288, 0.012, (x, 0, 0.535), MATS["steel"]),
        ])
        rods.append(cylinder(f"biela_{i}", 0.055, 1.0, (x, 0, 0), MATS["steel"], "Z", 24, 0.006))
        big_ends.append(cylinder(f"cabeca_biela_{i}", 0.088, 0.100, (x, 0, CRANK_Z), MATS["steel"], "X", 24, 0.006))
        small_ends.append(cylinder(f"pe_biela_{i}", 0.060, 0.090, (x, 0, 0.5), MATS["steel"], "X", 24, 0.006))
        crank_pins.append(cylinder(f"munhao_{i}", 0.065, 0.230, (x, 0, CRANK_Z), MATS["steel"], "X", 24, 0.006))
        webs.append([
            cylinder(f"braco_{i}_a", 0.105, 1.0, (x - 0.085, 0, CRANK_Z), MATS["steel"], "Z", 24, 0.008),
            cylinder(f"braco_{i}_b", 0.105, 1.0, (x + 0.085, 0, CRANK_Z), MATS["steel"], "Z", 24, 0.008),
        ])
        counters.append(cylinder(f"contrapeso_{i}", 0.135, 1.0, (x, 0, CRANK_Z), MATS["steel"], "Z", 24, 0.008))
        for o in [rods[-1], *webs[-1], counters[-1]]:
            o.rotation_mode = "QUATERNION"

    # DOHC shafts, lobes and sprockets.
    cam_empties = []
    for side, cy in enumerate((CAM_Y0, CAM_Y1)):
        empty = bpy.data.objects.new(f"comando_{side}_eixo", None)
        bpy.context.collection.objects.link(empty)
        empty.location = (0, cy, CAM_HEIGHT)
        empty.rotation_mode = "XYZ"
        shaft = cylinder(f"comando_{side}_haste", 0.080, 2.04, (0, 0, 0), MATS["steel"], "X", 40, 0.006)
        parent_to(shaft, empty)
        for i, x in enumerate(CYL_X):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1, location=(x, 0, 0.085))
            lobe = bpy.context.object
            lobe.name = f"comando_{side}_lobo_{i}"
            lobe.scale = (0.115, 0.125, 0.095)
            lobe.data.materials.append(MATS["steel"])
            parent_to(lobe, empty)
        cam_empties.append(empty)

    sprocket_cam_a = make_sprocket("comando_adm", CAM_Y0, CAM_HEIGHT, SPROCKET_CAM_R, 30, MATS["steel"])
    sprocket_cam_b = make_sprocket("comando_esc", CAM_Y1, CAM_HEIGHT, SPROCKET_CAM_R, 30, MATS["steel"])
    sprocket_crank = make_sprocket("virabrequim", 0.0, CRANK_Z, SPROCKET_CRANK_R, 15, MATS["steel"])

    # Twelve valves with springs; four per cylinder.
    valves = []
    for i, x in enumerate(CYL_X):
        row = []
        for k in range(4):
            side = 0 if k < 2 else 1
            xv = x + (-0.10 if k % 2 == 0 else 0.10)
            yv = -0.16 if k % 2 == 0 else 0.16
            stem = cylinder(f"valvula_{i}_{k}_haste", 0.023, 0.51, (xv, yv, 1.345), MATS["valve"], "Z", 20, 0.003)
            head = cylinder(f"valvula_{i}_{k}_cabeca", 0.090, 0.050, (xv, yv, 1.090), MATS["valve"], "Z", 28, 0.006)
            spring = helix_spring(f"mola_{i}_{k}", xv, yv, 0.0, 0.32, MATS["steel"], 6, 0.052)
            spring.location = (xv, yv, 1.24)
            guide = cylinder(f"guia_{i}_{k}", 0.045, 0.20, (xv, yv, 1.30), MATS["cast"], "Z", 20, 0.004)
            follower = cylinder(f"balancim_{i}_{k}", 0.020, 1.0, (xv, yv, 1.60), MATS["steel"], "Z", 16, 0.003)
            follower.rotation_mode = "QUATERNION"
            cam_y = CAM_Y0 if side == 0 else CAM_Y1
            row.append({"stem": stem, "head": head, "spring": spring, "guide": guide, "follower": follower, "cam_y": cam_y, "x": x, "xv": xv, "yv": yv, "stem_z": 1.345, "head_z": 1.090, "spring_z": 1.24, "side": side})
        valves.append(row)

    # Chain guides, tensioner and moving links.
    CHAIN_PATH = build_chain_path()
    guides = []
    for side, y in enumerate((-0.86, 0.86)):
        inner_y = -0.29 if side == 0 else 0.29
        g = cylinder(f"guia_corrente_{side}", 0.042, 1.0, (CHAIN_X, y, 0.53), MATS["polymer"], "Z", 20, 0.006)
        g.rotation_mode = "QUATERNION"
        align_capsule(g, (CHAIN_X, y, 1.48), (CHAIN_X, inner_y, -0.42))
        guides.append(g)
    tensioner = cube("tensor_corrente", (CHAIN_X, -0.78, -0.10), (0.060, 0.045, 0.22), MATS["polymer"], 0.020)
    CHAIN_LINKS = make_chain_links(int(CHAIN_PATH["length"] / CHAIN_PITCH))

    DYNAMIC = {
        "pistons": pistons, "wrist_pins": wrist_pins, "rings": rings,
        "rods": rods, "big_ends": big_ends, "small_ends": small_ends,
        "crank_pins": crank_pins, "webs": webs, "counters": counters,
        "cam_empties": cam_empties,
        "sprocket_cam_a": sprocket_cam_a, "sprocket_cam_b": sprocket_cam_b,
        "sprocket_crank": sprocket_crank,
        "valves": valves, "liners": liners, "main": main, "saddles": saddles,
        "guides": guides, "tensioner": tensioner,
    }

    SCENE.render.engine = "CYCLES"
    SCENE.cycles.device = "CPU"
    SCENE.cycles.samples = SAMPLES
    SCENE.cycles.use_denoising = True
    SCENE.cycles.use_adaptive_sampling = True
    SCENE.cycles.adaptive_threshold = 0.16
    SCENE.render.resolution_x = RW
    SCENE.render.resolution_y = RH
    SCENE.render.resolution_percentage = 100
    SCENE.render.use_persistent_data = True
    SCENE.render.film_transparent = False
    SCENE.render.image_settings.file_format = "PNG"
    SCENE.render.image_settings.color_mode = "RGB"
    SCENE.render.image_settings.color_depth = "8"
    SCENE.view_settings.view_transform = "AgX"
    try:
        SCENE.view_settings.look = "Medium High Contrast"
    except Exception:
        pass
    SCENE.frame_start = 1
    SCENE.frame_end = FRAMES
    SCENE.render.fps = FPS
    SCENE.render.filepath = str(TMP / "frame_")


def smoothstep(a, b, x):
    x = max(0.0, min(1.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def camera_at(t):
    for i in range(len(KEYS) - 1):
        t0, p0, a0, l0 = KEYS[i]
        t1, p1, a1, l1 = KEYS[i + 1]
        if t <= t1:
            k = smoothstep(t0, t1, t)
            p = tuple(p0[j] + (p1[j] - p0[j]) * k for j in range(3))
            a = tuple(a0[j] + (a1[j] - a0[j]) * k for j in range(3))
            return p, a, l0 + (l1 - l0) * k
    _, p, a, l = KEYS[-1]
    return p, a, l


def bump(psi, start, span):
    x = (psi - start) / span
    return math.sin(PI * x) ** 2 if 0 < x < 1 else 0.0


def update_scene(scene):
    frame = scene.frame_current
    t = (frame - 1) / FPS
    theta = OMEGA * t
    camang = theta * 0.5

    solid = frame < CUT_FRAME
    for o in SOLID_OBJS:
        o.hide_render = not solid
    for o in CUT_OBJS:
        o.hide_render = solid

    p, a, lens = camera_at(t)
    CAM.location = p
    CAM.rotation_quaternion = (Vector(a) - Vector(p)).to_track_quat("-Z", "Y")
    CAM.data.lens = lens
    CAM.data.dof.focus_distance = (Vector(a) - Vector(p)).length

    d = DYNAMIC
    for i, x in enumerate(CYL_X):
        th = theta + CYL_PHASE[i]
        s, c = math.sin(th), math.cos(th)
        pin = Vector((x, CRANK_R * s, CRANK_Z + CRANK_R * c))
        root = math.sqrt(ROD_L ** 2 - (CRANK_R * s) ** 2)
        wrist = Vector((x, 0.0, CRANK_Z + CRANK_R * c + root))
        d["pistons"][i].location = wrist
        d["wrist_pins"][i].location = wrist
        d["small_ends"][i].location = wrist
        d["crank_pins"][i].location = pin
        d["big_ends"][i].location = pin
        align_capsule(d["rods"][i], pin, wrist)
        for j, dx in enumerate((-0.085, 0.085)):
            a0 = Vector((x + dx, 0, CRANK_Z))
            b0 = Vector((x + dx, pin.y, pin.z))
            align_capsule(d["webs"][i][j], a0, b0)
        counter_end = Vector((x, -0.20 * s, CRANK_Z - 0.20 * c))
        align_capsule(d["counters"][i], Vector((x, 0, CRANK_Z)), counter_end)
        d["rings"][i][0].location.z = wrist.z + 0.075
        d["rings"][i][1].location.z = wrist.z + 0.035

        psi = (theta + CYL_PHASE[i]) % (4 * PI)
        lift_in = 0.060 * bump(psi, 2 * PI + 0.15, PI - 0.30)
        lift_ex = 0.060 * bump(psi, PI + 0.15, PI - 0.30)
        for k, v in enumerate(d["valves"][i]):
            lift = lift_in if v["side"] == 0 else lift_ex
            v["stem"].location.z = v["stem_z"] - lift
            v["head"].location.z = v["head_z"] - lift
            v["spring"].location.z = v["spring_z"] - lift * 0.5
            v["spring"].scale.z = max(0.75, (0.32 - lift) / 0.32)
            align_capsule(v["follower"], (v["x"], v["cam_y"], CAM_HEIGHT - 0.14), (v["xv"], v["yv"], 1.60 - lift))

    for e in d["cam_empties"]:
        e.rotation_euler[0] = camang
    d["sprocket_cam_a"].rotation_euler[0] = camang
    d["sprocket_cam_b"].rotation_euler[0] = camang
    d["sprocket_crank"].rotation_euler[0] = theta

    phase = (SPROCKET_CRANK_R * OMEGA * t)
    for i, o in enumerate(CHAIN_LINKS):
        y, z, dy, dz = chain_point(i * CHAIN_PITCH + phase)
        o.location = (CHAIN_X, y, z)
        o.rotation_quaternion = Vector((0, dy, dz)).to_track_quat("Z", "Y")


def phrase_at(t, phrases):
    for p in phrases:
        if p["start"] <= t < p["end"]:
            return p["id"]
    return None


def draw_caption(img, t, phrases):
    d = ImageDraw.Draw(img, "RGBA")
    font = ImageFont.truetype(str(FONT), 44)
    label_font = ImageFont.truetype(str(FONT), 30)
    active = phrase_at(t, phrases)
    tokens = []
    for p in phrases:
        for word in p["text"].split():
            tokens.append((word, p["id"]))
    lines, line, width = [], [], 0
    for word, pid in tokens:
        w = d.textbbox((0, 0), word + " ", font=font)[2]
        if width + w > 940 and line:
            lines.append(line)
            line, width = [], 0
        line.append((word + " ", pid))
        width += w
    if line:
        lines.append(line)
    box_bottom = min(1880, 1620 + len(lines) * 62)
    d.rounded_rectangle((54, 1560, 1026, box_bottom), radius=26, fill=(8, 9, 12, 205))
    for li, line in enumerate(lines):
        total = sum(d.textbbox((0, 0), txt, font=font)[2] for txt, _ in line)
        x = (W - total) / 2
        y = 1600 + li * 62
        for txt, pid in line:
            color = (238, 145, 55, 255) if pid == active else (238, 240, 244, 255)
            d.text((x, y), txt, font=font, fill=color, stroke_width=1, stroke_fill=(0, 0, 0, 190))
            x += d.textbbox((0, 0), txt, font=font)[2]

    if t < phrases[1]["start"]:
        label = "RENAULT KWID · 1.0 SCe · B4D"
    elif t < phrases[2]["start"]:
        label = "3 CILINDROS → BIELAS → VIRABREQUIM"
    elif t < phrases[3]["start"]:
        label = "CORRENTE · COMANDOS"
    else:
        label = "VÁLVULAS · 12V"
    tw = d.textbbox((0, 0), label, font=label_font)[2]
    d.rounded_rectangle((54, 96, 54 + tw + 44, 158), radius=22, fill=(10, 11, 14, 190), outline=(238, 145, 55, 120), width=2)
    d.text((76, 110), label, font=label_font, fill=(238, 240, 244, 255))
    d.ellipse((58, 114, 70, 126), fill=(238, 145, 55, 255))


def draw_mechanism_overlay(img, frame, phrases):
    t = (frame - 1) / FPS
    SCENE.frame_set(frame)
    bpy.context.view_layer.update()
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")

    def project(point):
        co = world_to_camera_view(SCENE, CAM, Vector(point))
        if co.z <= 0:
            return None
        return co.x * W, (1.0 - co.y) * H

    theta = OMEGA * t
    for i, x in enumerate(CYL_X):
        psi = (theta + CYL_PHASE[i]) % (4 * PI)
        if psi < PI:
            q = project((x, 0, DECK_Z + 0.02))
            if q:
                cx, cy = q
                r = 120
                intensity = math.sin(psi / PI) ** 2
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 132, 38, int(46 * intensity)))
    overlay = overlay.filter(ImageFilter.GaussianBlur(18))
    img.alpha_composite(overlay)

    if phrases[1]["start"] <= t < phrases[2]["end"]:
        q = project((0, 0, CRANK_Z))
        if q:
            cx, cy = q
            d2 = ImageDraw.Draw(img, "RGBA")
            a0 = -30 + theta * 32
            d2.arc((cx - 95, cy - 95, cx + 95, cy + 95), start=a0, end=a0 + 230, fill=(238, 145, 55, 70), width=4)


def overlay_frame(frame, raw_path, phrases):
    raw = Image.open(raw_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS).convert("RGBA")
    draw_mechanism_overlay(raw, frame, phrases)
    draw_caption(raw, (frame - 1) / FPS, phrases)
    return raw.convert("RGB")


def write_vtt(phrases):
    lines = ["WEBVTT", ""]
    for i, p in enumerate(phrases, 1):
        def stamp(x):
            m = int(x // 60)
            s = x - m * 60
            return f"{m:02d}:{s:06.3f}"
        lines += [str(i), f"{stamp(p['start'])} --> {stamp(p['end'])}", p["text"], ""]
    (OUT / "legendas.vtt").write_text("\n".join(lines), encoding="utf-8")


def write_timeline(phrases):
    data = {
        "id": "kwid-b4d-10s",
        "title": "Como funciona o motor do Kwid em 10 segundos?",
        "duration": DURATION, "fps": FPS, "frames": FRAMES, "width": W, "height": H,
        "audio": {
            "master": "content/kwid/audio/Kwid_10s_mestre.wav",
            "compact": "content/kwid/audio/Kwid_10s_narracao.mp3",
            "sample_rate": 48000, "samples": 480000, "voice": "voice-01",
            "alignment": "limites de frase medidos por energia RMS dos 4 clipes; concatenação por contagem de amostras",
        },
        "phrases": phrases,
        "camera": [{"time": k[0], "position": list(k[1]), "target": list(k[2]), "lens_mm": k[3]} for k in KEYS],
        "mechanism": {
            "cylinders": 3, "crank_phase_deg": [0, 240, 480], "firing_order": "1-2-3",
            "cylinder_1_side": "distribuição", "stroke": "quatro tempos", "valves": 12,
            "camshafts": 2, "cam_ratio": "1 volta do comando para 2 do virabrequim",
            "timing": "corrente silenciosa interna", "chain_links": len(CHAIN_LINKS),
            "chain_length_model_units": round(float(CHAIN_PATH["length"]), 3),
            "crank_rev_per_second": OMEGA / (2 * PI),
            "note": "movimento desacelerado para leitura; não representa RPM real",
        },
        "sources": [
            "https://forumcarros.com.br/ficha_tecnica/renault-kwid-intense-2020/",
            "https://www.shopcar.com.br/noticias/confira-aqui-todos-os-detalhes-do-renault-kwid/03-08-2017/13669",
            "https://omecanico.com.br/manutencao-do-motor-b4d-ls-1-0-3-renault-kwid-parte2/",
            "https://omecanico.com.br/manutencao-do-motor-b4d-ls-1-0-3-cilindros-do-renault-kwid-parte-1/",
        ],
        "caveat": "Reconstrução autoral em Blender/Cycles a partir de referências públicas e documentação técnica. Não é réplica dimensional certificada; as três fotos comerciais originais não foram usadas no vídeo.",
    }
    (SRC / "timeline.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    SRC.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    for stale in TMP.glob("frame_*.png"):
        stale.unlink()
    meta = json.loads(TIMINGS.read_text(encoding="utf-8"))
    phrases = meta["phrases"]
    build_scene()
    bpy.app.handlers.frame_change_pre.append(update_scene)
    update_scene(SCENE)
    print(f"Blender {bpy.app.version_string} | {RW}x{RH} | {SAMPLES} samples | {len(CHAIN_LINKS)} elos | cadeia {CHAIN_PATH['length']:.3f}u", flush=True)

    if SMOKE:
        for t in (0.45, 2.80, 6.00, 9.00):
            frame = int(round(t * FPS)) + 1
            SCENE.frame_set(frame)
            update_scene(SCENE)
            raw = Path(f"/tmp/kwid-raw-{frame:04d}.png")
            SCENE.render.filepath = str(raw)
            bpy.ops.render.render(write_still=True)
            im = overlay_frame(frame, raw, phrases)
            out = Path(f"/tmp/kwid-{int(t*10):03d}.png")
            im.save(out)
            print("smoke", out, flush=True)
        return

    write_vtt(phrases)
    write_timeline(phrases)
    SCENE.render.filepath = str(TMP / "frame_")
    SCENE.frame_set(1)
    print("renderizando animação…", flush=True)
    t0 = time.time()
    bpy.ops.render.render(animation=True)
    print(f"frames prontos em {time.time()-t0:.1f}s", flush=True)

    poster = overlay_frame(13, TMP / "frame_0013.png", phrases)
    poster.save(OUT / "poster.jpg", quality=90, optimize=True)

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(WAV),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-frames:v", str(FRAMES), "-t", str(DURATION), "-movflags", "+faststart",
        str(OUT / "kwid-10s.mp4"),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for frame in range(1, FRAMES + 1):
        raw = TMP / f"frame_{frame:04d}.png"
        im = overlay_frame(frame, raw, phrases)
        proc.stdin.write(im.tobytes())
        if frame % 30 == 1:
            print(f"  overlay {frame}/{FRAMES}", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with {rc}")
    print(f"done — {DURATION:.1f}s, {FRAMES} frames, {(OUT/'kwid-10s.mp4').stat().st_size/1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    main()
