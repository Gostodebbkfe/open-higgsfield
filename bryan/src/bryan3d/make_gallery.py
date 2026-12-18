"""Assembles the character board and the HTML gallery from the rendered images.

Run after ``make_assets`` (and optionally after ``anim``)::

    python3 -m bryan3d.make_gallery
"""

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RENDERS = os.path.join(ROOT, "renders")
BOARDS = os.path.join(ROOT, "boards")
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

BG = (9, 13, 22)
INK = (238, 240, 246)
MUTED = (150, 160, 180)
ACCENT = (232, 138, 74)


def font(s, bold=True):
    return ImageFont.truetype(FONT_B if bold else FONT_R, s)


def load(name, width=None):
    p = os.path.join(RENDERS, name)
    if not os.path.exists(p):
        return None
    im = Image.open(p).convert("RGB")
    if width and im.width != width:
        h = int(im.height * width / im.width)
        im = im.resize((width, h), Image.LANCZOS)
    return im


def section(draw, x, y, title, sub=""):
    draw.text((x, y), title, font=font(30), fill=ACCENT)
    if sub:
        draw.text((x, y + 38), sub, font=font(19, False), fill=MUTED)
    return y + (76 if sub else 52)


def build_board():
    W = 2400
    pad = 60
    inner = W - 2 * pad
    blocks = []
    blocks.append(("01 · TURNAROUND", "frente · 3/4 · perfil E · 3/4 costas · costas · perfil D — o mesmo modelo em todos os ângulos",
                   "turnaround.png", 900))
    blocks.append(("02 · EXPRESSÕES", "neutro · alegria · tristeza · surpresa · sono · preocupação · bocejo",
                   "expressions.png", 1250))
    blocks.append(("03 · POSES", "repouso · alongamento/bocejo · sentado na cama · caminhando · aceno",
                   "poses.png", 1250))
    blocks.append(("04 · CLOSE-UPS DO ROSTO", "frente · 3/4 · perfil · bocejo", "closeups.png", 1000))
    blocks.append(("05 · DETALHES", "cabelo em mechas · mãos com dedos articulados e curvatura de repouso · capuz/bolso · tênis",
                   "details.png", 1100))
    blocks.append(("06 · ILUMINAÇÃO", "luar pela janela · luminária quente · estúdio 3 pontos",
                   "lighting_materials.png", 900))
    blocks.append(("07 · MATERIAIS", "cada esfera é um material do personagem/sala (24 do personagem, 34 na sala)",
                   "materials.png", 900))

    total = 210
    for _, _, name, cap in blocks:
        im = load(name, inner)
        if im is None:
            continue
        if im.height > cap:
            im = im.resize((int(im.width * cap / im.height), cap), Image.LANCZOS)
        total += im.height + 130
    pair = ("08 · O QUARTO", "quarto 3D com luar, e o personagem em cena", ("room.png", "mise_en_scene.png"))
    room = load("room.png", inner // 2 - 20)
    scene = load("mise_en_scene.png", inner // 2 - 20)
    if room:
        total += max(room.height, scene.height if scene else 0) + 160
    total += 260

    sheet = Image.new("RGB", (W, total), BG)
    d = ImageDraw.Draw(sheet)
    d.text((pad, 40), "BRYAN", font=font(62), fill=INK)
    d.text((pad + 250, 66), "folha de personagem 3D", font=font(30), fill=ACCENT)
    d.text((pad, 120), "modelagem procedural — malha, rig e materiais em código; nenhuma imagem/plano 2D no modelo",
           font=font(20, False), fill=MUTED)
    d.line((pad, 178, W - pad, 178), fill=(60, 70, 92), width=2)
    y = 210

    for title, sub, name, cap in blocks:
        im = load(name, inner)
        if im is None:
            continue
        if im.height > cap:
            im = im.resize((int(im.width * cap / im.height), cap), Image.LANCZOS)
        d.text((pad, y), title, font=font(28), fill=ACCENT)
        d.text((pad, y + 36), sub, font=font(18, False), fill=MUTED)
        y += 76
        sheet.paste(im, (pad + (inner - im.width) // 2, y))
        y += im.height + 54

    d.text((pad, y), pair[0], font=font(28), fill=ACCENT)
    d.text((pad, y + 36), pair[1], font=font(18, False), fill=MUTED)
    y += 76
    sheet.paste(room, (pad, y))
    if scene:
        sheet.paste(scene, (pad + inner - scene.width, y))
    y += max(room.height, scene.height if scene else 0) + 40

    d.line((pad, y, W - pad, y), fill=(60, 70, 92), width=2)
    y += 22
    spec = [
        "malha: 56 partes, ~18,3 mil triângulos, sombreamento facetado (low-poly cartoon), um único modelo coerente",
        "rig: 65 juntas — corpo, rosto (mandíbula, pálpebras, sobrancelhas, cantos da boca) e 15 falanges por mão (30 no total)",
        "proporção: semi-chibi medida da referência — cabeça+cabelo ≈29% da altura, tronco ≈38%, pernas ≈31%",
        "rosto: olhos com esclera/íris/pupila/brilhos aparados na linha da pálpebra, cílios finos, sobrancelhas visíveis acima do olho, nariz com narinas, boca com lábios e fundo escuro",
        "materiais: todos em código (sem texturas externas); 24 no personagem, 34 no quarto",
        "export: bryan/models/bryan.glb (skin + hierarquia de juntas) e bryan/models/room.glb",
        "animação: NÃO incluída nesta etapa — o bloco de animação fica para depois da aprovação do personagem e do quarto",
    ]
    for line in spec:
        d.text((pad, y), "• " + line, font=font(19, False), fill=MUTED)
        y += 30
    sheet = sheet.crop((0, 0, W, min(y + 50, sheet.height)))
    os.makedirs(BOARDS, exist_ok=True)
    p = os.path.join(BOARDS, "character_board.png")
    sheet.save(p)
    return p


GALLERY_ITEMS = [
    # O teste de animação (animation_test.mp4) fica fora da galeria enquanto a
    # animação não for aprovada: o vídeo atual é de antes do cabelo/olhos novos.
    # ("animation_test.mp4", "Teste de animação (4,4 s) — acordar, bocejar, levantar, andar"),
    ("turnaround.png", "Turnaround — frente, 3/4, perfil e costas"),
    ("expressions.png", "Folha de expressões — neutro, alegria, tristeza, surpresa, sono, preocupação, bocejo"),
    ("poses.png", "Poses — repouso, alongamento, sentado na cama, caminhada, aceno"),
    ("closeups.png", "Close-ups do rosto"),
    ("details.png", "Detalhes — cabelo, mãos, capuz/bolso e tênis"),
    ("room.png", "Quarto compacto 3,60 x 3,20 m — luz da lua"),
    ("room_window.png", "Quarto — janela, cortinas e luar"),
    ("mise_en_scene.png", "Personagem dentro do quarto"),
    ("lighting_materials.png", "Iluminação — luar, luminária e estúdio"),
    ("materials.png", "Paleta de materiais"),
]


def build_gallery():
    cards = []
    for name, desc in GALLERY_ITEMS:
        p = os.path.join(RENDERS, name)
        if not os.path.exists(p):
            continue
        if name.endswith(".mp4"):
            media = (f'<video src="renders/{name}" autoplay loop muted playsinline '
                     f'controls></video>')
        else:
            media = f'<img src="renders/{name}" alt="{desc}" loading="lazy">'
        cards.append(f'''<figure class="card">
      {media}
      <figcaption><b>{name}</b><span>{desc}</span></figcaption>
    </figure>''')
    html = f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bryan — galeria 3D</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #080c15; color: #eef0f6;
         font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }}
  header {{ padding: 56px 40px 24px; max-width: 1240px; margin: 0 auto; }}
  h1 {{ font-size: 44px; letter-spacing: .06em; margin: 0 0 6px; }}
  h1 span {{ color: #e88a4a; }}
  p.lead {{ color: #96a0b4; max-width: 780px; line-height: 1.55; margin: 8px 0 0; }}
  main {{ max-width: 1240px; margin: 0 auto; padding: 24px 40px 80px;
          display: grid; gap: 28px; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); }}
  .card {{ margin: 0; background: #0d131f; border: 1px solid #1d2637; border-radius: 14px;
           overflow: hidden; }}
  .card img, .card video {{ display: block; width: 100%; height: auto; background: #06090f; }}
  figcaption {{ padding: 14px 18px 18px; display: grid; gap: 4px; }}
  figcaption b {{ font-size: 14px; color: #e88a4a; letter-spacing: .04em; }}
  figcaption span {{ font-size: 13px; color: #96a0b4; line-height: 1.45; }}
  footer {{ max-width: 1240px; margin: 0 auto; padding: 0 40px 60px; color: #6b7688;
            font-size: 13px; line-height: 1.6; }}
  a {{ color: #e88a4a; }}
</style>
</head>
<body>
<header>
  <h1>BRY<span>A</span>N · galeria 3D</h1>
  <p class="lead">Personagem 3D construído em geometria procedural (malha, rig e materiais em código,
  sem sprites nem planos 2D) e o quarto do cenário aprovado. Todas as imagens são renders de
  inspeção do mesmo modelo. O teste de animação, que usa o rig do corpo e do rosto,
  entra na galeria depois da aprovação da animação.</p>
</header>
<main>
{''.join(cards)}
</main>
<footer>
  Modelos: <code>bryan/models/bryan.glb</code> (com skin e hierarquia de juntas) e
  <code>bryan/models/room.glb</code>. Código: <code>bryan/src/bryan3d/</code>
  (character.py, room.py, rig.py, render.py, poses.py, anim.py).
</footer>
</body>
</html>
'''
    p = os.path.join(ROOT, "gallery.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(html)
    return p


if __name__ == "__main__":
    print(build_board())
    print(build_gallery())
