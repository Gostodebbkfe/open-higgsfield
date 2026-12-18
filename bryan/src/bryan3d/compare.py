"""Prancha de comparação: referência aprovada x modelo atual.

Recorta as vistas da prancha de referência (turnaround e expressões) e coloca ao
lado dos renders do mesmo enquadramento, para avaliar rosto, silhueta, cabelo e
proporções.

Uso:  python3 -m bryan3d.compare
"""

import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import character as C
from . import poses as PZ
from . import room as R
from .make_assets import (BG_BOT, FONT_B, FONT_R, INK, ACCENT, MUTED,
                          build_character, caption_strip, ch_mesh, font, panel,
                          studio_scene)
from .render import Camera, render

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(ROOT)
REF = os.path.join(REPO, "referencesbryan-approved-style.png")
OUT = os.path.join(ROOT, "renders", "wip")


def ref_crop(box, height):
    im = Image.open(REF).convert("RGB")
    c = im.crop(box)
    h = height
    w = int(c.width * h / c.height)
    return c.resize((w, h), Image.LANCZOS)


def render_views(parts, skel, lib, angles, w, h, target_y, dist, fov, ss=1):
    out = []
    for ang in angles:
        m = ch_mesh(parts, skel)
        if ang:
            m = m.rotate((0, 1, 0), ang)
        sc = studio_scene(lib, m)
        cam = Camera(eye=(0, target_y, dist), target=(0, target_y - 0.12, 0), fov=fov)
        img = render(sc, cam, w, h, ss=ss, exposure=0.92, bloom=0.30, vignette=0.28,
                     grain=0.004, shadows=True)
        out.append(img.convert("RGB"))
    return out


def build():
    os.makedirs(OUT, exist_ok=True)
    parts, skel, lib = build_character()

    view_h = 620
    body = render_views(parts, skel, lib, [0, 38, 90, 180], 420, view_h + 60, 1.00, 3.9, 30)
    head = render_views(parts, skel, lib, [0, 34, 80], 400, 480, 1.44, 1.30, 25)

    ref_turn = ref_crop((16, 556, 528, 842), view_h)
    ref_face = ref_crop((556, 486, 880, 828), 480)
    ref_head_big = ref_crop((16, 20, 550, 460), 420)

    pad = 40
    W = 2400
    sheet_h = 120 + view_h + 90 + 480 + 120 + 420 + 240
    sheet = Image.new("RGB", (W, sheet_h), BG_BOT)
    d = ImageDraw.Draw(sheet)

    d.text((pad, 34), "BRYAN — REFERÊNCIA × MODELO ATUAL", font=font(40), fill=INK)
    d.text((pad, 84), "mesmo enquadramento e escala · avaliação de rosto, silhueta, cabelo e proporções",
           font=font(20, False), fill=MUTED)

    # ---- turnaround ----
    y = 130
    d.text((pad, y), "REFERÊNCIA (aprovada) — turnaround", font=font(22), fill=ACCENT)
    y += 34
    sheet.paste(ref_turn, (pad, y))
    y += view_h + 54
    d.text((pad, y), "MODELO ATUAL — frente · 3/4 · perfil · costas", font=font(22), fill=ACCENT)
    y += 34
    x = pad
    for im in body:
        sheet.paste(im, (x, y))
        x += im.width + 6
    y += body[0].height + 40

    # ---- rosto ----
    d.text((pad, y), "ROSTO — referência (expressões) × modelo atual", font=font(22), fill=ACCENT)
    y += 34
    sheet.paste(ref_face, (pad, y))
    sheet.paste(ref_head_big, (pad + ref_face.width + 20, y))
    x = pad + ref_face.width + ref_head_big.width + 40
    for im in head:
        sheet.paste(im, (x, y))
        x += im.width + 6

    out = os.path.join(OUT, "comparacao_referencia.png")
    sheet.save(out)
    return out


if __name__ == "__main__":
    print(build())
