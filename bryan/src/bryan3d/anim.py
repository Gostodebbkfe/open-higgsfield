"""Stage-2 animation test: Bryan waking up, yawning, getting up and walking.

Renders a short frame sequence with the in-repo software renderer and encodes it
to MP4 (and a small GIF preview) with imageio + its bundled ffmpeg.

Usage:  python3 -m bryan3d.anim [--fps 20] [--width 800] [--quick]
"""

import argparse
import os
import sys
import tempfile
import time

import numpy as np

from . import character as C
from . import poses as PZ
from . import room as R
from .mesh import merge
from .render import Camera, Scene, render
from .rig import Skin


# --------------------------------------------------------------------------- #
def build_character():
    parts, skel, lib = C.build_bryan()
    R.add_materials(lib)
    return parts, skel, lib


def character_mesh(parts, skel, pose, offset=(0.0, 0.0)):
    skel.set_pose(pose)
    ms = [Skin(p.mesh, skel, *C.skin_slots(p, skel)).deformed() for p in parts]
    m = merge(*ms, name="bryan")
    if offset != (0.0, 0.0):
        m = m.translate(offset[0], 0.0, offset[1])
    return m


def animation_scene(lib, room_mesh, ch):
    sc = Scene(materials=lib)
    sc.add(room_mesh)
    sc.add(ch)
    sc.lights = R.room_lights()
    sc.env = R.room_environment()
    return sc


# --------------------------------------------------------------------------- #
def render_frames(fps=20, width=800, height=480, quick=False, out_dir=None,
                  verbose=True, supersample=1.25):
    t_start = time.time()
    parts, skel, lib = build_character()
    room_mesh = R.build_room()
    cam = Camera(eye=(1.62, 1.58, 3.30), target=(-0.88, 0.78, -0.30), fov=42)

    n = int(round(PZ.DURATION * fps))
    out_dir = out_dir or tempfile.mkdtemp(prefix="bryan_anim_")
    paths = []
    for i in range(n):
        t = i / fps
        pose, (x, z) = PZ.pose_at(t)
        ch = character_mesh(parts, skel, pose, offset=(x, z))
        sc = animation_scene(lib, room_mesh, ch)
        rw = int(width * supersample) if not quick else width
        rh = int(height * supersample) if not quick else height
        img = render(sc, cam, rw, rh, ss=1,
                     exposure=0.88, bloom=0.26, vignette=0.32, grain=0.005,
                     shadows=True)
        if (rw, rh) != (width, height):
            from PIL import Image as _Im
            img = img.resize((width, height), _Im.LANCZOS)
        p = os.path.join(out_dir, f"f{i:04d}.png")
        img.save(p)
        paths.append(p)
        if verbose:
            print(f"frame {i + 1}/{n}  t={t:.2f}s  {time.time() - t_start:.1f}s", flush=True)
    return paths, out_dir


def encode(paths, out_mp4, out_gif=None, fps=20, width=800):
    import imageio.v2 as imageio

    frames = [imageio.imread(p) for p in paths]
    imageio.mimsave(out_mp4, frames, fps=fps, quality=8,
                    macro_block_size=None if width % 16 == 0 else 8)
    if out_gif:
        from PIL import Image

        gw = min(width, 640)
        gh = int(frames[0].shape[0] * gw / frames[0].shape[1])
        g = [Image.fromarray(f).resize((gw, gh), Image.LANCZOS).convert(
            "P", palette=Image.ADAPTIVE, colors=128) for f in frames]
        g[0].save(out_gif, save_all=True, append_images=g[1:], duration=int(1000 / fps), loop=0,
                  optimize=True)
    return len(frames)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--width", type=int, default=800)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default="bryan/renders")
    ap.add_argument("--frames-only", action="store_true")
    a = ap.parse_args(argv)

    os.makedirs(a.out, exist_ok=True)
    paths, tmp = render_frames(fps=a.fps, width=a.width, height=a.height, quick=a.quick)
    if a.frames_only:
        print("frames in", tmp)
        return 0
    mp4 = os.path.join(a.out, "animation_test.mp4")
    gif = os.path.join(a.out, "animation_test.gif")
    n = encode(paths, mp4, gif, fps=a.fps, width=a.width)
    print(f"wrote {mp4} and {gif} ({n} frames)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
