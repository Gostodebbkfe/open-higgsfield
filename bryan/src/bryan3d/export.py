"""Export the source assets: the rigged character and the static room.

    python3 -m bryan3d.export          # writes bryan/models/bryan.glb + room.glb

Everything here is generated from the same procedural modules the renders use,
so the .glb always matches what the review boards show.
"""
from __future__ import annotations

import argparse
import os
import time

from . import room as R
from .character import build_bryan, materials, skin_slots
from .glb import export_character, export_static

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODELS = os.path.join(ROOT, "models")


def export_all(verbose: bool = True):
    os.makedirs(MODELS, exist_ok=True)
    t0 = time.time()
    parts, skel, lib = build_bryan()
    bryan_path = os.path.join(MODELS, "bryan.glb")
    export_character(parts, skel, lib, bryan_path)
    if verbose:
        print("bryan.glb", round(os.path.getsize(bryan_path) / 1e6, 2), "MB",
              round(time.time() - t0, 1), "s")

    room_lib = materials()
    R.add_materials(room_lib)
    room_path = os.path.join(MODELS, "room.glb")
    export_static(R.build_room(), room_lib, room_path, name="room")
    if verbose:
        print("room.glb", round(os.path.getsize(room_path) / 1e6, 2), "MB",
              round(time.time() - t0, 1), "s")
    return bryan_path, room_path


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.parse_args(argv)
    export_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
