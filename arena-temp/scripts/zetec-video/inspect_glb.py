#!/usr/bin/env python3
"""Inspect the Zetec Rocam GLB: world bbox, actions/NLA, baked text meshes.
Renders inspection frames to /tmp/zetec-inspect/."""
from __future__ import annotations
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

MODEL = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else 'Sem título.glb'
OUT = Path('/tmp/zetec-inspect')
OUT.mkdir(parents=True, exist_ok=True)

# clean scene
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(Path(MODEL).resolve()))

deps = bpy.context.evaluated_depsgraph_get()
mn = Vector((math.inf,) * 3); mx = Vector((-math.inf,) * 3)
mesh_objs = []
mn = Vector((math.inf,) * 3); mx = Vector((-math.inf,) * 3)
for o in bpy.data.objects:
    if o.type != 'MESH':
        continue
    if o.name.lower().startswith('piso'):
        print('ignorando no bbox:', o.name)
        continue
    mesh_objs.append(o)
    ev = o.evaluated_get(deps)
    for c in ev.bound_box:
        w = ev.matrix_world @ Vector(c)
        mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
print('OBJETOS:', len(bpy.data.objects), '| meshes:', len(mesh_objs))
print('WORLD BBOX min', [round(v, 2) for v in mn], 'max', [round(v, 2) for v in mx])
print('TAMANHO', [round(mx[i] - mn[i], 2) for i in range(3)], '| CENTRO', [round((mx[i] + mn[i]) / 2, 2) for i in range(3)])
print('ALTURA (z):', round(mx.z - mn.z, 2))

# animação: NLA e actions
nla = 0
for o in bpy.data.objects:
    if o.animation_data:
        nla += len(o.animation_data.nla_tracks)
print('NLA tracks totais:', nla, '| actions em bpy.data:', len(bpy.data.actions))
print('frame_range da cena:', bpy.context.scene.frame_start, bpy.context.scene.frame_end, '| fps:', bpy.context.scene.render.fps)

# nomes interessantes
for pat in ['titulo', 'txt1', 'txt2', 'txt3', 'txt4', 'alvo_camera', 'piso', 'supercharger', 'volante']:
    hits = [o.name for o in bpy.data.objects if pat in o.name.lower()]
    print(pat, '->', hits)

# luzes de estúdio temporárias
world = bpy.context.scene.world
if world is None:
    world = bpy.data.worlds.new('World')
    bpy.context.scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get('Background')
if bg:
    bg.inputs['Color'].default_value = (0.035, 0.035, 0.04, 1.0)
    bg.inputs['Strength'].default_value = 1.0

def add_area(name, loc, energy, size=8.0):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = energy; ld.size = size
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    ob.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.collection.objects.link(ob)

add_area('key', (mn.x - 4, mn.y - 5, mx.z + 3), 30000, 5)
add_area('fill', (mx.x + 4, mn.y + 1, mx.z * 0.4), 18000, 6)
add_area('rim', (0, mx.y + 5, mx.z * 0.6), 22000, 5)

# câmera 9:16 mirando o alvo
target = bpy.data.objects.get('alvo_camera')
tloc = tuple(target.matrix_world.translation) if target else ((mn + mx) / 2)
center = (mn + mx) / 2
size = max(mx - mn)
cam_data = bpy.data.cameras.new('Cam')
cam_data.lens = 48
cam = bpy.data.objects.new('Cam', cam_data)
cam.location = (center.x + size * 0.95, center.y - size * 0.72, center.z + size * 0.42)
cam.rotation_euler = (Vector(tloc) - cam.location).to_track_quat('-Z', 'Y').to_euler()
bpy.context.scene.collection.objects.link(cam)
bpy.context.scene.camera = cam

sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.device = 'CPU'
sc.cycles.samples = 40
sc.cycles.use_denoising = False
sc.render.resolution_x = 270
sc.render.resolution_y = 480
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'PNG'
sc.render.fps = 30
import math as _m
for fr in [0, 60, 150, 270]:
    sc.frame_set(fr)
    sc.render.filepath = str(OUT / f'frame_{fr:04d}.png')
    bpy.ops.render.render(write_still=True)
    print('render', fr)
print('DONE')
