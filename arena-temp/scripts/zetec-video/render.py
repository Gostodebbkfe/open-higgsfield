#!/usr/bin/env python3
"""Render the 60 s, 9:16, 24 fps technical 3D film of the
'Fiesta 1.0 Zetec Rocam Supercharger · 4 tempos' model (Sem título.glb).

Authorial cutaway animation supplied by the user; this script only lights,
frames and captures it. All on-screen copy is applied later by ffmpeg
(drawtext) at final resolution, so typography stays razor sharp.

Copy of the brief (user answers, 2026-11-27):
  * technical video of the 3D engine model — the uploaded model is the
    Ford Fiesta 1.0 Zetec Rocam Supercharger;
  * 9:16, ~60 s, no narration (on-screen text only);
  * reference photos (12) are used only for guidance, not in the cut;
  * deliverable: MP4 archived in arena-temp/public/zetec/ of the repo.

Run:  LD_LIBRARY_PATH=.venv/lib/python3.11/site-packages/bpy/stubs:.venv/lib/python3.11/site-packages/bpy/lib \
      .venv/bin/python arena-temp/scripts/zetec-video/render.py
ZETEC_SMOKE=1   render six inspection frames and exit
ZETEC_W / ZETEC_H  internal render size (default 360x640)
ZETEC_SAMPLES      Cycles samples (default 12)
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path.cwd()
MODEL = ROOT / 'Sem título.glb'
TMP = Path('/tmp/zetec-frames')
TMP.mkdir(parents=True, exist_ok=True)

FPS = 24
LOOP_FRAMES = 240                      # authored loop length (10 s @ 24 fps)
FRAMES = 1440                          # 60 s
REPEAT = FRAMES / LOOP_FRAMES

SMOKE = os.environ.get('ZETEC_SMOKE') == '1'
RW = int(os.environ.get('ZETEC_W', '360'))
RH = int(os.environ.get('ZETEC_H', '640'))
assert RW * 16 == RH * 9
SAMPLES = int(os.environ.get('ZETEC_SAMPLES', '12'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
sc.frame_start = 1
sc.frame_end = FRAMES

bpy.ops.import_scene.gltf(filepath=str(MODEL.resolve()))

# ---------------------------------------------------------------- materials
world = bpy.data.worlds.new('World') if bpy.context.scene.world is None else bpy.context.scene.world
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
bg.inputs['Color'].default_value = (0.045, 0.045, 0.05, 1.0)
bg.inputs['Strength'].default_value = 1.2

# ------------------------------------------------------------- hide baking
# Hide the authored floating labels; the edit applies its own typography.
for o in list(bpy.data.objects):
    if o.name.startswith(('txt', 'titulo')):
        o.hide_render = True
        o.hide_viewport = True

# ------------------------------------------------------------- repeat loop
for o in bpy.data.objects:
    ad = o.animation_data
    if not ad:
        continue
    for tr in ad.nla_tracks:
        for strip in tr.strips:
            strip.repeat = REPEAT

# ------------------------------------------------------------------- lights
def area(name, loc, energy, size, tint=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = energy
    ld.size = size
    ld.color = tint
    ob = bpy.data.objects.new(name, ld)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector((0, 0, 12)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    sc.collection.objects.link(ob)

area('key', (-58, -72, 66), 95000, 20, (1.0, 0.97, 0.93))
area('fill', (62, -30, 34), 65000, 26, (0.88, 0.93, 1.0))
area('rim', (8, 66, 52), 75000, 16, (1.0, 1.0, 1.0))
area('underbounce', (0, 0, -30), 22000, 30, (0.7, 0.75, 0.85))

# ------------------------------------------------------------------- camera
cam_data = bpy.data.cameras.new('ZetecCam')
cam = bpy.data.objects.new('ZetecCam', cam_data)
sc.collection.objects.link(cam)
sc.camera = cam


def key(frame, pos, tgt, lens):
    cam.location = Vector(pos)
    cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    cam_data.lens = lens
    cam.keyframe_insert('location', frame=frame)
    cam.keyframe_insert('rotation_euler', frame=frame)
    cam_data.keyframe_insert('lens', frame=frame)


# build acts A..F with from/to pairs
MOVES = [
    # start frame, cam_from, cam_to, tgt_from, tgt_to, lens
    (1,    ( 92, -122, 82), ( 66, -88, 56), (0, 0, 13), (0, 0, 10), 40),    # A open dolly (8 s)
    (191,  ( 52, -70, 46),  ( 18, -58, 34), (0, -6, 16), (0, -4, 18), 50),     # B front-right drift (10 s)
    (431,  (-62, -34, 34),  (-52,   8, 30), (0, -2, 14), (0, 0, 15), 50),      # C left arc (9.5 s)
    (661,  ( 34, -34, 58),  ( 10, -16, 44), (0, -2, 20), (0, 0, 16), 46),      # D high down-the-duct (10 s)
    (901,  ( 88,  10, 10),  ( 54,  52, 24), (18, 0, 1), (18, 0, 1), 44),      # E flywheel (10.4 s)
    (1151, ( 66, -88, 52),  ( 92, -122, 80), (0, 0, 11), (0, 0, 13), 40),     # F bookend (12 s)
]
END_F = 1440
for i, (f0, p0, p1, t0, t1, lens) in enumerate(MOVES):
    f1 = MOVES[i + 1][0] - 1 if i + 1 < len(MOVES) else END_F
    key(f0, p0, t0, lens)
    key(f1, p1, t1, lens)

# default bezier easing gives a gentle acceleration within each act;
# act boundaries are hard cuts by construction.

# ------------------------------------------------------------------- render
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = SAMPLES
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.08
sc.cycles.use_denoising = True
sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.render.resolution_x = RW
sc.render.resolution_y = RH
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'JPEG'
sc.render.image_settings.quality = 92
sc.render.filepath = str(TMP / 'frame_')

SMOKE_FRAMES = [1, 191, 431, 661, 901, 1151, 1439]
frames = SMOKE_FRAMES if SMOKE else range(1, FRAMES + 1)
for fr in frames:
    sc.frame_set(fr)
    sc.render.filepath = str(TMP / f'frame_{fr:04d}')
    bpy.ops.render.render(write_still=True)
print('RENDER DONE', len(list(frames)) if not SMOKE else SMOKE_FRAMES)
