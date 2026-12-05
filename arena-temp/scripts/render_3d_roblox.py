#!/usr/bin/env python3
"""
Animação 3D procedural estilo Roblox (YouTube Shorts, 9:16, 90s, 24fps = 2160 frames).
Sem narração — apenas sons ambientes sincronizados com as ações 3D.
Motor 3D completo com:
  - Projeção perspectiva 3D real com yaw e pitch de câmera
  - Backface culling exato por produto vetorial 2D em espaço de tela
  - Iluminação direcional Lambertiana por face (sol + luz ambiente)
  - Painter's algorithm global (ordenação de todas as faces da cena por profundidade)
  - Personagens Roblox articulados (cabeça com rosto 3D projetado, tronco, braços, pernas)
  - 6 atos cômicos de 15s com obstáculos 3D animados, trampolim, hambúrguer gigante,
    foguete com partículas 3D e pódio de vitória com confetes 3D.
"""
from __future__ import annotations

import math
import multiprocessing as mp
import os
import sys
import wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 24
DURATION = 90
TOTAL_FRAMES = FPS * DURATION
OUTDIR = "/tmp/roblox3d_frames"

# Carregar fonte uma única vez por processo
_FONT_CACHE: dict[int, ImageFont.FreeTypeFont] = {}

def get_font(size: int) -> ImageFont.FreeTypeFont:
    if size not in _FONT_CACHE:
        for path in [
            "/home/user/open-higgsfield/arena-temp/public/wifi/Inter.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]:
            if os.path.exists(path):
                try:
                    _FONT_CACHE[size] = ImageFont.truetype(path, size)
                    break
                except Exception:
                    pass
        if size not in _FONT_CACHE:
            _FONT_CACHE[size] = ImageFont.load_default()
    return _FONT_CACHE[size]


# ---------- Matemática 3D ----------
def rot_x(p: tuple[float, float, float], a: float) -> tuple[float, float, float]:
    if a == 0.0:
        return p
    c, s = math.cos(a), math.sin(a)
    return (p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c)

def rot_y(p: tuple[float, float, float], a: float) -> tuple[float, float, float]:
    if a == 0.0:
        return p
    c, s = math.cos(a), math.sin(a)
    return (p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c)

def rot_z(p: tuple[float, float, float], a: float) -> tuple[float, float, float]:
    if a == 0.0:
        return p
    c, s = math.cos(a), math.sin(a)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c, p[2])

def transform_point(
    local_p: tuple[float, float, float],
    center: tuple[float, float, float],
    rx: float = 0.0,
    ry: float = 0.0,
    rz: float = 0.0,
) -> tuple[float, float, float]:
    p = rot_x(local_p, rx)
    p = rot_y(p, ry)
    p = rot_z(p, rz)
    return (center[0] + p[0], center[1] + p[1], center[2] + p[2])


class Camera:
    def __init__(self, pos=(0.0, 4.5, -11.0), target=(0.0, 1.2, 0.0), fov=1050.0):
        self.pos = pos
        self.target = target
        self.fov = fov
        dx = target[0] - pos[0]
        dy = target[1] - pos[1]
        dz = target[2] - pos[2]
        self.yaw = math.atan2(dx, dz)
        dist_xz = math.hypot(dx, dz)
        self.pitch = math.atan2(dy, dist_xz)
        self.cy = math.cos(self.yaw)
        self.sy = math.sin(self.yaw)
        self.cp = math.cos(self.pitch)
        self.sp = math.sin(self.pitch)

    def world_to_cam(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        dx = x - self.pos[0]
        dy = y - self.pos[1]
        dz = z - self.pos[2]
        # Rotação inversa de yaw (-yaw)
        x1 = dx * self.cy - dz * self.sy
        z1 = dx * self.sy + dz * self.cy
        # Rotação inversa de pitch (-pitch)
        y2 = dy * self.cp - z1 * self.sp
        z2 = dy * self.sp + z1 * self.cp
        return (x1, y2, z2)

    def project(self, x: float, y: float, z: float) -> tuple[float, float, float] | None:
        xc, yc, zc = self.world_to_cam(x, y, z)
        if zc < 0.4:
            return None
        scale = self.fov / zc
        px = W * 0.5 + xc * scale
        py = H * 0.52 - yc * scale
        return (px, py, zc)


# Cubo unitário: 8 vértices locais
CUBE_VERTS = [
    (-1.0, -1.0, -1.0),  # 0: esq, baixo, frente (-z)
    ( 1.0, -1.0, -1.0),  # 1: dir, baixo, frente (-z)
    ( 1.0,  1.0, -1.0),  # 2: dir, topo,  frente (-z)
    (-1.0,  1.0, -1.0),  # 3: esq, topo,  frente (-z)
    (-1.0, -1.0,  1.0),  # 4: esq, baixo, trás (+z)
    ( 1.0, -1.0,  1.0),  # 5: dir, baixo, trás (+z)
    ( 1.0,  1.0,  1.0),  # 6: dir, topo,  trás (+z)
    (-1.0,  1.0,  1.0),  # 7: esq, topo,  trás (+z)
]

# Faces com índices em ordem anti-horária vistas de fora + normal externa
CUBE_FACES = [
    ((0, 1, 2, 3), ( 0.0,  0.0, -1.0)),  # 0: frente (-Z)
    ((5, 4, 7, 6), ( 0.0,  0.0,  1.0)),  # 1: trás (+Z)
    ((1, 5, 6, 2), ( 1.0,  0.0,  0.0)),  # 2: direita (+X)
    ((4, 0, 3, 7), (-1.0,  0.0,  0.0)),  # 3: esquerda (-X)
    ((3, 2, 6, 7), ( 0.0,  1.0,  0.0)),  # 4: topo (+Y)
    ((4, 5, 1, 0), ( 0.0, -1.0,  0.0)),  # 5: baixo (-Y)
]

# Direção da luz solar (normalizada)
_LX, _LY, _LZ = -0.45, 0.80, -0.40
_LLEN = math.sqrt(_LX*_LX + _LY*_LY + _LZ*_LZ)
LIGHT_DIR = (_LX / _LLEN, _LY / _LLEN, _LZ / _LLEN)


def shade_color(rgb: tuple[int, int, int], normal: tuple[float, float, float]) -> tuple[int, int, int]:
    dot = normal[0] * LIGHT_DIR[0] + normal[1] * LIGHT_DIR[1] + normal[2] * LIGHT_DIR[2]
    # Luz ambiente 0.68 + difusa 0.42
    factor = 0.72 + 0.36 * max(-0.4, dot)
    return (
        min(255, max(0, int(rgb[0] * factor))),
        min(255, max(0, int(rgb[1] * factor))),
        min(255, max(0, int(rgb[2] * factor))),
    )


def darken_color(rgb: tuple[int, int, int], factor: float = 0.72) -> tuple[int, int, int]:
    return (
        min(255, max(0, int(rgb[0] * factor))),
        min(255, max(0, int(rgb[1] * factor))),
        min(255, max(0, int(rgb[2] * factor))),
    )


def add_box(
    face_list: list,
    cam: Camera,
    cx: float, cy: float, cz: float,
    sx: float, sy: float, sz: float,
    color: tuple[int, int, int],
    rx: float = 0.0, ry: float = 0.0, rz: float = 0.0,
    pivot_offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
    depth_bias: float = 0.0,
):
    """Adiciona as faces visíveis de um bloco 3D na lista global do Painter's Algorithm."""
    ox, oy, oz = pivot_offset
    w_verts = []
    p_verts = []
    for vx, vy, vz in CUBE_VERTS:
        lx = vx * sx + ox
        ly = vy * sy + oy
        lz = vz * sz + oz
        wp = transform_point((lx, ly, lz), (cx, cy, cz), rx, ry, rz)
        w_verts.append(wp)
        p_verts.append(cam.project(wp[0], wp[1], wp[2]))

    for idxs, n_local in CUBE_FACES:
        pts = [p_verts[i] for i in idxs]
        if any(p is None for p in pts):
            continue
        p0, p1, p2, p3 = pts  # type: ignore
        # Produto vetorial 2D na tela para backface culling exato
        cross = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
        if cross >= 0:
            continue

        # Normal rotacionada para cálculo de iluminação
        n_world = rot_z(rot_y(rot_x(n_local, rx), ry), rz)
        fill_col = shade_color(color, n_world)
        bord_col = darken_color(fill_col, 0.78)

        # Profundidade média no espaço da câmera + distância euclidiana
        avg_z = (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25
        fcx = sum(w_verts[i][0] for i in idxs) * 0.25 - cam.pos[0]
        fcy = sum(w_verts[i][1] for i in idxs) * 0.25 - cam.pos[1]
        fcz = sum(w_verts[i][2] for i in idxs) * 0.25 - cam.pos[2]
        dist = math.sqrt(fcx * fcx + fcy * fcy + fcz * fcz)

        poly = [(int(p0[0]), int(p0[1])), (int(p1[0]), int(p1[1])),
                (int(p2[0]), int(p2[1])), (int(p3[0]), int(p3[1]))]
        face_list.append((dist + avg_z * 0.01 + depth_bias, poly, fill_col, bord_col))


def add_face_features_3d(
    face_list: list,
    cam: Camera,
    head_center: tuple[float, float, float],
    head_size: float,
    rx: float, ry: float, rz: float,
    expression: str = "happy",
):
    """Desenha olhos e boca estilo Roblox diretamente como placas 3D na frente da cabeça."""
    # Verifica se a face frontal da cabeça (-Z local) está voltada para a câmera
    front_n = rot_z(rot_y(rot_x((0.0, 0.0, -1.0), rx), ry), rz)
    to_cam = (cam.pos[0] - head_center[0], cam.pos[1] - head_center[1], cam.pos[2] - head_center[2])
    if front_n[0] * to_cam[0] + front_n[1] * to_cam[1] + front_n[2] * to_cam[2] <= 0.0:
        return

    hs = head_size
    z_front = -hs * 0.5 - 0.015

    # Olhos pretos estilo Roblox
    eye_h = hs * 0.10 if expression != "surprised" else hs * 0.13
    for ex_sign in (-1.0, 1.0):
        add_box(
            face_list, cam,
            head_center[0], head_center[1], head_center[2],
            hs * 0.075, eye_h, hs * 0.02,
            (25, 25, 30),
            rx, ry, rz,
            pivot_offset=(ex_sign * hs * 0.20, hs * 0.10, z_front),
            depth_bias=-0.45,
        )
        # Brilho branco no olho
        add_box(
            face_list, cam,
            head_center[0], head_center[1], head_center[2],
            hs * 0.028, hs * 0.035, hs * 0.02,
            (255, 255, 255),
            rx, ry, rz,
            pivot_offset=(ex_sign * hs * 0.185, hs * 0.155, z_front - 0.006),
            depth_bias=-0.52,
        )

    # Boca conforme expressão
    if expression in ("surprised", "dizzy"):
        add_box(
            face_list, cam,
            head_center[0], head_center[1], head_center[2],
            hs * 0.13, hs * 0.14, hs * 0.02,
            (180, 30, 40),
            rx, ry, rz,
            pivot_offset=(0.0, -hs * 0.18, z_front),
            depth_bias=-0.45,
        )
    elif expression == "chomp":
        add_box(
            face_list, cam,
            head_center[0], head_center[1], head_center[2],
            hs * 0.24, hs * 0.17, hs * 0.02,
            (190, 35, 45),
            rx, ry, rz,
            pivot_offset=(0.0, -hs * 0.17, z_front),
            depth_bias=-0.45,
        )
        add_box(
            face_list, cam,
            head_center[0], head_center[1], head_center[2],
            hs * 0.21, hs * 0.045, hs * 0.02,
            (255, 255, 255),
            rx, ry, rz,
            pivot_offset=(0.0, -hs * 0.055, z_front - 0.006),
            depth_bias=-0.52,
        )
    else:
        add_box(
            face_list, cam,
            head_center[0], head_center[1], head_center[2],
            hs * 0.20, hs * 0.05, hs * 0.02,
            (30, 30, 35),
            rx, ry, rz,
            pivot_offset=(0.0, -hs * 0.19, z_front),
            depth_bias=-0.45,
        )
        for sx_sign in (-1.0, 1.0):
            add_box(
                face_list, cam,
                head_center[0], head_center[1], head_center[2],
                hs * 0.05, hs * 0.07, hs * 0.02,
                (30, 30, 35),
                rx, ry, rz,
                pivot_offset=(sx_sign * hs * 0.19, -hs * 0.145, z_front),
                depth_bias=-0.45,
            )


def _joint(
    face_list: list,
    cam: Camera,
    local_pos: tuple[float, float, float],
    anchor: tuple[float, float, float],
    rx: float, ry: float, rz: float,
    size: float,
    color: tuple[int, int, int],
):
    """Esfera de junta (ombro/quadril) que sela o vão entre membro e tronco.

    Não é anatômica: serve para o rig não abrir fresta quando o braço gira.
    """
    p_local = transform_point(local_pos, anchor, rx, ry, rz)
    add_box(face_list, cam, p_local[0], p_local[1], p_local[2],
            size, size, size, color, rx, ry, rz)


def add_roblox_character(
    face_list: list,
    cam: Camera,
    x: float, y: float, z: float,
    yaw: float = 0.0,
    body_pitch: float = 0.0,
    body_roll: float = 0.0,
    arm_l_rx: float = 0.0,
    arm_r_rx: float = 0.0,
    arm_l_rz: float = 0.0,
    arm_r_rz: float = 0.0,
    leg_l_rx: float = 0.0,
    leg_r_rx: float = 0.0,
    head_yaw: float = 0.0,
    head_pitch: float = 0.0,
    scale: float = 1.0,
    belly_scale: float = 1.0,
    colors: dict | None = None,
    expression: str = "happy",
    has_jetpack: bool = False,
    show_shadow: bool = True,
):
    """Personagem Roblox (R6) com rig fechado.

    Regras do rig, válidas para todos os atos do vídeo:
    - `y` é a altura dos PÉS (o personagem pisa no chão / no pódio);
    - cada membro nasce na quina exata do tronco, e uma junta cúbica sela o
      encontro, então girar braço/perna não abre fresta;
    - cabeça gira em yaw E pitch, com pescoço embutido no tronco;
    - proporções R6: tronco 2x2, braços/pernas 1x2, cabeça ~1.16.
    """
    if colors is None:
        colors = {
            "head": (255, 215, 45),
            "torso": (25, 115, 230),
            "arms": (255, 215, 45),
            "legs": (110, 195, 55),
        }

    s = scale
    torso_w = 0.72            # meia-largura do tronco
    torso_h = 1.00            # altura do tronco
    torso_d = 0.40            # meia-profundidade do tronco
    leg_h = 1.00              # comprimento da perna
    arm_h = 1.05              # comprimento do braço
    head_s = 1.00             # aresta do cubo da cabeça

    hip_y = y + leg_h * s
    torso_cy = hip_y + torso_h * 0.5 * s
    shoulder_y = torso_cy + torso_h * 0.40 * s
    head_cy = torso_cy + torso_h * 0.5 * s + head_s * 0.5 * s

    # --- sombra no chão ---
    if show_shadow:
        add_box(
            face_list, cam,
            x, 0.018, z,
            0.70 * s * belly_scale, 0.01, 0.50 * s,
            (44, 128, 54),
            depth_bias=-0.12,
        )

    # --- tronco ---
    add_box(
        face_list, cam,
        x, torso_cy, z,
        torso_w * s * belly_scale, torso_h * 0.5 * s, torso_d * s * belly_scale,
        colors["torso"],
        rx=body_pitch, ry=yaw, rz=body_roll,
    )

    # --- mochila foguete ---
    if has_jetpack:
        jp = transform_point((0.0, 0.06 * s, (torso_d + 0.16) * s), (x, torso_cy, z),
                             body_pitch, yaw, body_roll)
        add_box(face_list, cam, jp[0], jp[1], jp[2],
                0.48 * s, 0.60 * s, 0.24 * s, (232, 52, 45), body_pitch, yaw, body_roll)
        for tx in (-0.26 * s, 0.26 * s):
            tp = transform_point((tx, -0.04 * s, (torso_d + 0.22) * s), (x, torso_cy, z),
                                 body_pitch, yaw, body_roll)
            add_box(face_list, cam, tp[0], tp[1], tp[2],
                    0.16 * s, 0.66 * s, 0.16 * s, (238, 242, 246), body_pitch, yaw, body_roll)

    # --- pescoço (embutido, evita fresta quando a cabeça inclina) ---
    neck = transform_point((0.0, torso_h * 0.5 * s - 0.02 * s, 0.0), (x, torso_cy, z),
                           body_pitch, yaw, body_roll)
    add_box(face_list, cam, neck[0], neck[1], neck[2],
            0.30 * s, 0.09 * s, 0.30 * s, colors["head"], body_pitch, yaw, body_roll)

    # --- cabeça: gira em torno do PESCOÇO (yaw + pitch) ---
    # O deslocamento até o centro da cabeça é rotacionado junto, então o cubo e
    # as feições continuam no mesmo lugar — nada de rosto descolado do bloco.
    head_rx = body_pitch + head_pitch
    head_ry = yaw + head_yaw
    neck_to_head = (0.0, head_s * 0.5 * s, 0.0)
    off = rot_z(rot_y(rot_x(neck_to_head, head_rx), head_ry), body_roll)
    head_pos = (neck[0] + off[0], neck[1] + off[1], neck[2] + off[2])
    add_box(
        face_list, cam,
        head_pos[0], head_pos[1], head_pos[2],
        head_s * 0.5 * s, head_s * 0.5 * s, head_s * 0.5 * s,
        colors["head"],
        rx=head_rx, ry=head_ry, rz=body_roll,
    )
    # pino clássico no topo
    stud = transform_point((0.0, head_s * 0.56 * s, 0.0), head_pos, head_rx, head_ry, body_roll)
    add_box(face_list, cam, stud[0], stud[1], stud[2],
            0.20 * s, 0.07 * s, 0.20 * s, colors["head"], head_rx, head_ry, body_roll)
    add_face_features_3d(
        face_list, cam,
        head_pos, head_s * s,
        head_rx, head_ry, body_roll,
        expression=expression,
    )

    # --- braços (pivô no ombro + junta que sela o vão) ---
    shoulder_x = (torso_w * belly_scale + 0.17) * s
    for side, a_rx, a_rz in ((-1.0, arm_l_rx, arm_l_rz), (1.0, arm_r_rx, arm_r_rz)):
        sh_world = transform_point((side * shoulder_x, shoulder_y - torso_cy, 0.0),
                                   (x, torso_cy, z), body_pitch, yaw, body_roll)
        add_box(
            face_list, cam,
            sh_world[0], sh_world[1], sh_world[2],
            0.34 * s, arm_h * 0.5 * s, 0.34 * s,
            colors["arms"],
            rx=body_pitch + a_rx, ry=yaw, rz=body_roll + a_rz,
            pivot_offset=(0.0, -arm_h * 0.5 * s, 0.0),
        )
        # junta: mesmo pivô do braço, cubo centrado no ombro
        p_joint = transform_point((0.0, 0.0, 0.0), sh_world,
                                  body_pitch + a_rx, yaw, body_roll + a_rz)
        add_box(face_list, cam, p_joint[0], p_joint[1], p_joint[2],
                0.185 * s, 0.185 * s, 0.185 * s,
                darken_color(colors["arms"], 0.9),
                body_pitch + a_rx, yaw, body_roll + a_rz,
                depth_bias=-0.02)

    # --- pernas (pivô no quadril + junta) ---
    hip_x = 0.175 * s * belly_scale
    for side, l_rx in ((-1.0, leg_l_rx), (1.0, leg_r_rx)):
        hip_world = transform_point((side * hip_x, hip_y - torso_cy, 0.0),
                                    (x, torso_cy, z), body_pitch, yaw, body_roll)
        add_box(
            face_list, cam,
            hip_world[0], hip_world[1], hip_world[2],
            0.35 * s, leg_h * 0.5 * s, 0.36 * s,
            colors["legs"],
            rx=body_pitch + l_rx, ry=yaw, rz=body_roll,
            pivot_offset=(0.0, -leg_h * 0.5 * s, 0.0),
        )
        p_joint = transform_point((0.0, 0.0, 0.0), hip_world, body_pitch + l_rx, yaw, body_roll)
        add_box(face_list, cam, p_joint[0], p_joint[1], p_joint[2],
                0.19 * s, 0.19 * s, 0.20 * s,
                darken_color(colors["legs"], 0.9),
                body_pitch + l_rx, yaw, body_roll,
                depth_bias=-0.02)


def add_burger_3d(face_list: list, cam: Camera, cx: float, cy: float, cz: float, scale: float = 1.0, ry: float = 0.0):
    """Hambúrguer 3D em blocos (pão, carne, queijo, alface, pão com gergelim)."""
    s = scale
    # Pão de baixo
    add_box(face_list, cam, cx, cy - 0.35 * s, cz, 0.85 * s, 0.18 * s, 0.85 * s, (235, 165, 75), ry=ry)
    # Carne
    add_box(face_list, cam, cx, cy - 0.12 * s, cz, 0.90 * s, 0.16 * s, 0.90 * s, (125, 55, 30), ry=ry)
    # Queijo derretido (rotacionado 45 graus)
    add_box(face_list, cam, cx, cy + 0.04 * s, cz, 0.92 * s, 0.07 * s, 0.92 * s, (255, 205, 30), ry=ry + 0.78)
    # Alface verde
    add_box(face_list, cam, cx, cy + 0.16 * s, cz, 0.88 * s, 0.09 * s, 0.88 * s, (80, 210, 65), ry=ry)
    # Pão de cima
    add_box(face_list, cam, cx, cy + 0.38 * s, cz, 0.82 * s, 0.22 * s, 0.82 * s, (240, 175, 80), ry=ry)
    # Topo do pão
    add_box(face_list, cam, cx, cy + 0.62 * s, cz, 0.58 * s, 0.10 * s, 0.58 * s, (245, 185, 95), ry=ry)


# ---------- Construção do Cenário Base ----------
def build_static_world(face_list: list, cam: Camera, t: float, travel: float = 0.0):
    """Ilha Obby em 3D infinito (reciclado): tudo se desloca em Z com `travel`.

    O personagem fica parado no quadro e o MUNDO passa por ele, então a
    caminhada lê como deslocamento real em um cenário 3D contínuo.
    """
    SPACING = 2.4
    N_TILES = 10                 # comprimento do corredor reciclado

    # --- piso xadrez rolando ---
    for gx in range(-3, 4):
        for gzz in range(-2, N_TILES - 2):
            base_z = gzz * SPACING + travel
            # desloca para o intervalo [0, N_TILES*SPACING) e recicla
            cz = ((base_z - 0.0) % (N_TILES * SPACING)) - 3.0 * SPACING
            if cz > 6.0 * SPACING:
                continue
            cx = gx * SPACING
            tile_row = int(round((cz + 3.0 * SPACING) / SPACING))
            is_even = (gx + tile_row) % 2 == 0
            col = (75, 205, 85) if is_even else (58, 178, 72)
            add_box(face_list, cam, cx, -0.45, cz, 1.19, 0.45, 1.19, col)

    # --- árvores em 3D nas laterais, recicladas ---
    for i in range(10):
        tz0 = i * 9.0 - 4.0
        tz = ((tz0 + travel) % 90.0) - 12.0
        if tz < -12.0 or tz > 34.0:
            continue
        side = -1.0 if i % 2 == 0 else 1.0
        tx = side * (6.6 + (i % 3) * 1.3)
        th = 0.85 + (i % 4) * 0.12
        sway = math.sin(t * 2.0 + i) * 0.05
        add_box(face_list, cam, tx, 1.1 * th, tz, 0.42, 1.1 * th, 0.42, (140, 88, 48))
        add_box(face_list, cam, tx, 2.5 * th, tz, 1.35, 0.75, 1.35, (60, 185, 65), rz=sway)
        add_box(face_list, cam, tx, 3.5 * th, tz, 0.95, 0.60, 0.95, (85, 215, 75), rz=sway * 1.4)

    # --- blocos Obby flutuantes (tudo 3D, não decalque) ---
    for i, (ox, oy, ocol, ospd) in enumerate((
        (-4.6, 4.2, (255, 90, 180), 1.8),
        (4.6, 4.6, (70, 210, 255), 2.2),
        (0.0, 5.6, (255, 215, 45), 2.5),
        (-2.4, 3.4, (120, 240, 170), 2.0),
    )):
        oz0 = 8.0 + i * 11.0
        # só aparecem longe, para não tapar o personagem no primeiro plano
        oz = ((oz0 + travel) % 40.0) + 12.0
        bx = ox + math.sin(t * 0.8 + i) * 0.35
        by = oy + math.sin(t * ospd + ox) * 0.45
        add_box(face_list, cam, bx, by, oz, 0.62, 0.62, 0.62, ocol, rx=t * 0.7, ry=t * 1.3)

    # --- moedas 3D girando (Obby clássico) ---
    for i in range(8):
        mz0 = i * 11.5 + 4.0
        mz = ((mz0 + travel) % 92.0) - 8.0
        if mz < -8.0 or mz > 20.0:
            continue
        mx = -2.6 if i % 2 == 0 else 2.6
        my = 1.35 + math.sin(t * 2.2 + i) * 0.12
        add_box(face_list, cam, mx, my, mz, 0.26, 0.26, 0.26, (255, 205, 35),
                ry=t * 3.2 + i)

    # --- nuvens 3D no céu (blocos, com paralaxe própria) ---
    for i in range(7):
        nz0 = i * 16.0
        nz = ((nz0 + travel * 0.45) % 112.0) + 6.0
        nx = -10.0 + (i % 4) * 6.6 + math.sin(t * 0.25 + i) * 0.8
        ny = 8.4 + (i % 3) * 1.5
        nw = 1.5 + (i % 3) * 0.4
        add_box(face_list, cam, nx, ny, nz, nw, 0.42, 0.85, (252, 253, 255))
        add_box(face_list, cam, nx + 0.55, ny + 0.42, nz, nw * 0.55, 0.34, 0.6, (255, 255, 255))

    # --- sol 3D no céu ---
    add_box(face_list, cam, 8.5, 9.4, 30.0, 1.15, 1.15, 1.15, (255, 232, 90), ry=t * 0.3)


# ---------- Cenas e Roteiro ----------
SCENES = [
    (0,  15, 1, "DESAFIO DO OBBY!",       "Será que o Bloco consegue passar?"),
    (15, 30, 2, "CUIDADO COM O MARTELO!", "Ai, ai, ai! Passou raspando!"),
    (30, 45, 3, "TRAMPOLIM MALUCO!",      "Boing! Mais alto que as nuvens!"),
    (45, 60, 4, "CHUVA DE HAMBÚRGUER!",   "Nham nham! Hora do lanche gigante!"),
    (60, 75, 5, "FOGUETE TURBO BLOCO!",   "3, 2, 1... Decolando no espaço!"),
    (75, 90, 6, "VITÓRIA! DANÇA BLOCO!",  "Troféu conquistado! Até a próxima!"),
]


def draw_background_and_ui(img: Image.Image, draw: ImageDraw.ImageDraw, t: float, act: int, title: str, subtitle: str):
    """Céu em degradê (o único elemento 2D) — sol e nuvens são blocos 3D."""
    for y in range(0, H, 4):
        k = y / H
        r = int(96 + 62 * (1.0 - k))
        g = int(178 + 52 * (1.0 - k))
        b = int(246 + 8 * (1.0 - k))
        draw.rectangle([0, y, W, y + 4], fill=(r, g, b))


def draw_overlay_captions(draw: ImageDraw.ImageDraw, t: float, act: int, title: str, subtitle: str):
    """Desenha HUD estilo Roblox no topo e legendas animadas na parte inferior."""
    f_badge = get_font(34)
    f_title = get_font(62)
    f_sub = get_font(40)

    # Badge de Fase no topo esquerdo (estilo jogo Roblox)
    badge_txt = f"FASE {act} DE 6"
    draw.rounded_rectangle([54, 78, 330, 146], radius=18, fill=(25, 32, 48), outline=(255, 215, 45), width=4)
    draw.text((82, 92), badge_txt, font=f_badge, fill=(255, 225, 65))

    # Painel de título na parte inferior (com leve animação de bounce)
    local_t = t % 15.0
    bounce_y = int(math.sin(t * 4.5) * 6)
    card_top = H - 360 + bounce_y
    card_bot = H - 140 + bounce_y

    # Sombra e caixa do texto
    draw.rounded_rectangle([58, card_top + 10, W - 42, card_bot + 10], radius=28, fill=(15, 22, 35))
    draw.rounded_rectangle([50, card_top, W - 50, card_bot], radius=28, fill=(30, 44, 72), outline=(255, 255, 255), width=5)

    # Título centralizado com contorno forte
    tw = draw.textlength(title, font=f_title)
    tx = (W - tw) * 0.5
    ty = card_top + 34
    for ox, oy in ((-4, -4), (4, -4), (-4, 4), (4, 4), (0, 5)):
        draw.text((tx + ox, ty + oy), title, font=f_title, fill=(10, 15, 25))
    draw.text((tx, ty), title, font=f_title, fill=(255, 230, 55))

    # Subtítulo centralizado
    sw = draw.textlength(subtitle, font=f_sub)
    sx = (W - sw) * 0.5
    sy = card_top + 122
    for ox, oy in ((-3, -3), (3, -3), (-3, 3), (3, 3)):
        draw.text((sx + ox, sy + oy), subtitle, font=f_sub, fill=(10, 15, 25))
    draw.text((sx, sy), subtitle, font=f_sub, fill=(255, 255, 255))

    # Barra de progresso do vídeo na base do card
    prog = min(1.0, max(0.0, t / DURATION))
    bar_w = int((W - 160) * prog)
    draw.rounded_rectangle([80, card_bot - 28, W - 80, card_bot - 12], radius=8, fill=(18, 26, 42))
    if bar_w > 16:
        draw.rounded_rectangle([80, card_bot - 28, 80 + bar_w, card_bot - 12], radius=8, fill=(75, 225, 95))


def render_single_frame(f: int) -> None:
    t = f / FPS
    act = 1
    title = SCENES[0][3]
    subtitle = SCENES[0][4]
    for s_start, s_end, s_act, s_tit, s_sub in SCENES:
        if s_start <= t < s_end:
            act = s_act
            title = s_tit
            subtitle = s_sub
            break

    lt = t - (act - 1) * 15.0  # tempo local dentro do ato (0..15s)

    # Fundo gradiente vibrante estilo Roblox
    img = Image.new("RGB", (W, H), (115, 198, 252))
    draw = ImageDraw.Draw(img)
    draw_background_and_ui(img, draw, t, act, title, subtitle)

    # Configuração dinâmica da câmera 3D por ato (órbita + aproximação)
    cam_x = math.sin(t * 0.45) * 2.0
    cam_y = 4.2 + math.sin(t * 0.3) * 0.5
    cam_z = -8.2 + math.cos(t * 0.4) * 0.6
    tgt_x = 0.0
    tgt_y = 1.6
    tgt_z = 0.8
    if act == 1:
        # Ele caminha na direção da câmera e o cenário 3D escoa ao redor: assim
        # o rosto aparece e o deslocamento é lido no mundo, não na pose.
        cam_x = math.sin(lt * 0.40) * 1.10
        cam_y = 2.70 + math.sin(t * 0.8) * 0.08
        cam_z = -8.5 + math.sin(lt * 0.30) * 0.30
        tgt_x = 0.0
        tgt_y = 1.62
        tgt_z = 0.9
    elif act == 4:
        follow_x = math.sin(lt * 1.6) * 0.35
        cam_x = follow_x * 0.35
        tgt_x = follow_x * 0.85
        cam_y = 2.7 + math.sin(t * 0.3) * 0.35
        cam_z = -6.9 + math.cos(t * 0.4) * 0.45
        tgt_y = 1.85
        tgt_z = 0.4
    elif act == 6:
        cam_y = 2.9 + math.sin(t * 0.3) * 0.3
        cam_z = -7.9 + math.cos(t * 0.4) * 0.4
        tgt_y = 2.0
        tgt_z = 0.4
    elif act == 3:
        # Acompanha os super pulos no trampolim
        cam_y = 4.6 + math.sin(lt * 0.9) * 0.5
        tgt_y = 2.6
    elif act == 5:
        # Sobe junto com o foguete (antes a câmera ficava no chão e ele saía de quadro)
        launch = max(0.0, lt - 2.6)
        fy_cam = min(6.4, (launch ** 1.75) * 0.55)
        cam_x = math.sin(lt * 0.6) * 2.6
        cam_y = 2.4 + fy_cam * 0.85
        tgt_y = fy_cam + 1.5
        tgt_z = 0.4
    elif act == 2:
        # Câmera um pouco mais alta e lateral: lê o giro do martelo e o pulo
        cam_y = 3.4
        cam_z = -8.6
        tgt_y = 1.5

    cam = Camera(pos=(cam_x, cam_y, cam_z), target=(tgt_x, tgt_y, tgt_z), fov=1050.0)
    faces: list = []

    # Deslocamento do mundo: o personagem anda, o cenário 3D passa por ele.
    # Ato 1 é a caminhada de verdade; os outros atos ficam parados no lugar.
    travel = 0.0
    if act == 1:
        # Passada de ~1,15 s: 4 passos por ciclo, velocidade constante
        travel = -lt * 2.55

    # Mundo 3D base
    build_static_world(faces, cam, t, travel)

    # Animação 3D específica de cada um dos 6 atos
    if act == 1:
        # Ato 1: caminhada de verdade — passada longa, tronco balançando e
        # quique no passo. Ele anda em direção à câmera e o mundo passa.
        walk_w = lt * 5.2                      # cadência dos passos
        stride = math.sin(walk_w)              # -1..1 (perna esquerda/direita)
        bob = abs(math.sin(walk_w)) * 0.26     # quique no passo
        lean = 0.05 + abs(stride) * 0.03
        side_sway = math.sin(lt * 0.8) * 0.42
        # Acena de vez em quando, sem parar de andar
        waving = (lt % 9.0) < 2.4
        arm_r = -2.5 + math.sin(lt * 11.0) * 0.35 if waving else -stride * 0.80
        add_roblox_character(
            faces, cam,
            side_sway, bob, 0.0,
            # de frente para a câmera (yaw 0 = face em -Z), com gingado
            yaw=math.sin(lt * 0.7) * 0.16,
            body_pitch=lean,
            body_roll=math.sin(walk_w) * 0.07,
            arm_l_rx=stride * 0.80,
            arm_r_rx=arm_r,
            arm_l_rz=-0.08,
            arm_r_rz=0.08,
            leg_l_rx=-stride * 0.85,
            leg_r_rx=stride * 0.85,
            head_yaw=math.sin(lt * 1.6) * 0.28,
            head_pitch=0.05 + math.sin(walk_w * 2.0) * 0.08,
            expression="happy",
        )
        # Poeira 3D levantando a cada pisada (vende o deslocamento)
        for pi in range(6):
            ph = ((lt * 2.6) + pi * 0.17) % 1.0
            puff_life = ph
            psize = 0.10 + puff_life * 0.16
            py = 0.06 + puff_life * 0.42
            px = side_sway + (0.28 if pi % 2 == 0 else -0.28) + math.sin(pi * 2.3) * 0.12
            add_box(faces, cam, px, py, 0.30 - puff_life * 0.25,
                    psize, psize * 0.7, psize,
                    (226, 232, 240), depth_bias=-0.05)
        # (a placa fixa saiu: agora o cenário 3D inteiro se desloca)

    elif act == 2:
        # Ato 2: O Martelo / Barra Giratória Gigante!
        hammer_ang = lt * 4.2
        # Braço do martelo girando em 3D, rasteiro: passa na altura do joelho,
        # então o Noob precisa pular/agachar de verdade para escapar.
        add_box(faces, cam, 0.0, 0.55, 1.2, 0.55, 0.55, 0.55, (90, 95, 110))
        add_box(faces, cam, 0.0, 0.62, 1.2, 3.0, 0.24, 0.24, (240, 55, 45), ry=hammer_ang)
        # Cabeças amarelas nas pontas do martelo
        for side in (-1.0, 1.0):
            hx = math.cos(hammer_ang) * 2.8 * side
            hz = 1.2 - math.sin(hammer_ang) * 2.8 * side
            add_box(faces, cam, hx, 0.62, hz, 0.58, 0.58, 0.58, (255, 215, 35), ry=hammer_ang)

        # Personagem pula desesperado toda vez que a barra passa
        jump_phase = abs(math.sin(hammer_ang))
        cy = max(0.0, (jump_phase - 0.3) * 3.2)
        spin_hit = lt * 8.0 if (5.0 < lt < 7.5 or 11.0 < lt < 13.0) else math.sin(lt * 3.0) * 0.3
        expr = "surprised" if cy > 0.3 or spin_hit > 1.0 else "happy"
        add_roblox_character(
            faces, cam, 0.0, cy, -0.7,
            yaw=spin_hit,
            body_pitch=-0.15 if cy > 0.3 else 0.0,
            arm_l_rx=-2.5 if cy > 0.2 else math.sin(lt * 12) * 0.9,
            arm_r_rx=-2.5 if cy > 0.2 else -math.sin(lt * 12) * 0.9,
            leg_l_rx=0.8 if cy > 0.2 else math.sin(lt * 12) * 0.9,
            leg_r_rx=-0.8 if cy > 0.2 else -math.sin(lt * 12) * 0.9,
            head_pitch=-0.18 if cy > 0.2 else math.sin(lt * 3.0) * 0.08,
            expression=expr,
        )
        # Estrelinhas 3D girando na cabeça quando fica tonto
        if expr == "surprised":
            for si in range(4):
                sa = lt * 6.0 + si * (math.pi * 0.5)
                add_box(faces, cam, math.cos(sa) * 1.1, cy + 3.6, -0.7 + math.sin(sa) * 1.1,
                        0.22, 0.22, 0.22, (255, 235, 50), rx=sa, ry=sa)

    elif act == 3:
        # Ato 3: Trampolim Maluco com mortais 3D no ar!
        # ~1 salto a cada 2,2s: tempo para ler o mortal no ar
        bounce_cycle = (lt / 2.2) % 1.0
        jump_h = math.sin(bounce_cycle * math.pi) * 4.4
        pad_compress = 0.12 if bounce_cycle < 0.1 or bounce_cycle > 0.9 else 0.26

        # Base do trampolim neon azul/rosa
        add_box(faces, cam, 0.0, pad_compress, 0.2, 1.85, pad_compress, 1.85, (255, 65, 175))
        add_box(faces, cam, 0.0, pad_compress * 2 + 0.05, 0.2, 1.45, 0.08, 1.45, (65, 235, 255))

        # Faz pirueta/mortal 3D completo no ar (body_pitch gira 360 graus)
        # A rotação acompanha o tempo NO AR (não o ciclo inteiro): assim o giro
        # é uniforme e legível, em vez de concentrar tudo nos quadros altos.
        air_t = min(1.0, max(0.0, (bounce_cycle - 0.08) / 0.84))
        flip_pitch = air_t * math.pi * 2.0 if jump_h > 0.8 else 0.0
        # Pose "estrela" durante o mortal: membros abertos deixam a silhueta
        # legível quando o corpo gira de cabeça para baixo.
        air = min(1.0, jump_h / 2.0)
        add_roblox_character(
            faces, cam, 0.0, jump_h + 0.3, 0.2,
            yaw=math.sin(lt * 1.5) * 0.4,
            body_pitch=flip_pitch,
            arm_l_rx=-2.6 - air * 0.5,
            arm_r_rx=-2.6 - air * 0.5,
            arm_l_rz=-0.35 - air * 0.55,
            arm_r_rz=0.35 + air * 0.55,
            leg_l_rx=0.45 + air * 0.55,
            leg_r_rx=-0.45 - air * 0.55,
            expression="surprised" if jump_h > 2.0 else "happy",
            show_shadow=False,
        )
        # Partículas 3D saindo do trampolim
        for pi in range(6):
            pa = pi * (math.pi / 3.0) + lt * 2.5
            pr = 1.6 + bounce_cycle * 1.8
            py = 0.5 + bounce_cycle * 2.5
            pcol = (255, 230, 55) if pi % 2 == 0 else (80, 240, 255)
            add_box(faces, cam, math.cos(pa) * pr, py, 0.2 + math.sin(pa) * pr,
                    0.24, 0.24, 0.24, pcol, rx=lt * 4, ry=lt * 3)

    elif act == 4:
        # Ato 4: Chuva de Hambúrguer Gigante! Personagem come e fica barrigudo!
        # Hambúrguer principal descendo e sendo devorado
        burger_y = max(1.6, 5.8 - (lt % 5.0) * 1.2)
        if (lt % 5.0) < 3.6:
            # z positivo = atrás do personagem: a chuva não pode tapar o rosto
            add_burger_3d(faces, cam, -0.6, burger_y, 1.5, scale=0.9, ry=lt * 2.0)

        # Outros hambúrgueres caindo ao redor
        for bi, (bx, bz, b_off) in enumerate(((-3.2, 1.4, 1.2), (3.2, 1.2, 2.7), (-2.4, 3.0, 3.8))):
            by = 5.5 - ((lt + b_off) % 4.5) * 1.2
            add_burger_3d(faces, cam, bx, max(0.6, by), bz, scale=0.65, ry=lt * 1.5 + bi)

        # Barriga cresce conforme ele come — e explode de tamanho no final
        belly = 1.0 + min(1.15, lt * 0.09) + math.sin(lt * 8.0) * 0.07
        hop = abs(math.sin(lt * 7.0)) * 0.5
        chew = math.sin(lt * 14.0)
        add_roblox_character(
            faces, cam, math.sin(lt * 1.6) * 0.35, hop, 0.2,
            yaw=math.sin(lt * 2.0) * 0.4,
            body_roll=math.sin(lt * 3.5) * 0.09,
            arm_l_rx=-1.9 + chew * 0.55,
            arm_r_rx=-1.9 - chew * 0.55,
            leg_l_rx=math.sin(lt * 7.0) * 0.6,
            leg_r_rx=-math.sin(lt * 7.0) * 0.6,
            head_yaw=chew * 0.18,
            head_pitch=-0.14 + math.sin(lt * 6.0) * 0.06,
            belly_scale=belly,
            expression="chomp",
        )
        # Hambúrguer na mão, sendo levado à boca e desaparecendo na mordida
        bite = (lt * 1.4) % 1.0
        if bite < 0.82:
            # Trajeto curto: da lateral até a boca (sem passar na frente do rosto)
            hand_x = -0.90 + bite * 0.72
            hand_y = 1.95 - bite * 0.10
            hand_z = -0.85 - bite * 0.05
            add_burger_3d(faces, cam, hand_x, hand_y, hand_z,
                          scale=0.38 * (1.0 - bite * 0.78), ry=lt * 3.0)

    elif act == 5:
        # Ato 5: Foguete Turbo Bloco! Decolagem com sacolejo e rastro de fogo 3D.
        # Contagem de 3 a 1 no chão, tremendo; depois sobe de verdade e gira.
        launch = max(0.0, lt - 2.6)
        # Altitude em curva, com aceleração no começo e flutuação no alto
        fy = min(6.4, (launch ** 1.75) * 0.55) + math.sin(lt * 3.2) * 0.18
        shake = 0.0 if launch > 0.2 else math.sin(lt * 46.0) * 0.06
        fly_ang = lt * 2.2
        fx = math.sin(fly_ang) * (0.15 + min(1.6, launch * 0.3)) + shake
        fz = 0.5 + math.cos(fly_ang) * (0.1 + min(0.9, launch * 0.18)) + shake
        # Inclinação cresce com a velocidade da subida
        climb = min(1.0, fy / 4.0)
        add_roblox_character(
            faces, cam, fx, fy, fz,
            yaw=math.sin(fly_ang * 0.7) * 0.6,
            body_pitch=0.03 + climb * 0.12,
            body_roll=-math.cos(fly_ang) * 0.35 * climb,
            arm_l_rx=-2.6 - climb * 0.4,
            arm_r_rx=-2.6 + climb * 0.4,
            leg_l_rx=0.2 + climb * 0.55,
            leg_r_rx=-0.2 - climb * 0.55,
            expression="surprised",
            has_jetpack=True,
            show_shadow=True,
        )
        # Chamas e fumaça 3D em cubos saindo do foguete (mais intensas na subida)
        for fi in range(11):
            flame_age = (lt * 12.0 + fi) % 11.0 / 11.0
            f_pos_x = fx + math.sin(fi * 3.1 + lt * 15) * 0.12
            # Rastro sai por baixo dos pés (fy é o apoio do personagem)
            f_pos_y = fy - 0.85 - flame_age * (1.2 + climb * 2.6)
            f_pos_z = fz + 0.85
            f_size = (1.0 - flame_age * 0.6) * (0.20 + climb * 0.07)
            f_col = (255, 230, 50) if flame_age < 0.35 else ((255, 110, 30) if flame_age < 0.7 else (225, 228, 236))
            if f_pos_y > 0.05:
                add_box(faces, cam, f_pos_x, f_pos_y, f_pos_z, f_size, f_size, f_size, f_col, rx=lt * 6, ry=lt * 5)
        # Anel de fumaça no chão no instante do impulso
        if launch < 1.2:
            ring_r = 0.5 + launch * 1.6
            for ri in range(10):
                ra = ri * (math.pi * 2.0 / 10.0) + lt * 1.5
                add_box(faces, cam, math.cos(ra) * ring_r, 0.12 + launch * 0.22,
                        math.sin(ra) * ring_r * 0.7 + 0.4, 0.26, 0.2, 0.26, (222, 226, 234))

    else:
        # Ato 6: Pódio de Vitória, Troféu Dourado 3D, Amigos e Chuva de Confetes!
        # Pódio 1º, 2º e 3º lugares
        add_box(faces, cam, 0.0, 0.55, 0.5, 1.35, 0.55, 1.15, (255, 205, 35))   # Ouro (Centro)
        add_box(faces, cam, -2.6, 0.38, 0.8, 1.15, 0.38, 1.05, (210, 218, 230)) # Prata (Esq)
        add_box(faces, cam, 2.6, 0.28, 0.8, 1.15, 0.28, 1.05, (215, 135, 75))  # Bronze (Dir)

        # Troféu Dourado 3D girando na frente do pódio
        # Troféu à parte do pódio (antes encostava no bloco de ouro e sumia)
        add_box(faces, cam, 2.55, 0.22, -1.15, 0.42, 0.20, 0.42, (70, 50, 35))
        add_box(faces, cam, 2.55, 0.68, -1.15, 0.17, 0.34, 0.17, (255, 215, 40), ry=lt * 4.0)
        add_box(faces, cam, 2.55, 1.12, -1.15, 0.38, 0.34, 0.38, (255, 225, 55), ry=lt * 4.0)

        # Personagem principal dançando no topo do pódio de ouro: ambulância
        # ampla, cabeça balançando e giro de tronco para ler de longe.
        dance = lt * 7.5
        hop = abs(math.sin(dance))
        add_roblox_character(
            faces, cam, math.sin(dance * 0.5) * 0.30, 1.10 + hop * 0.55, 0.5,
            yaw=math.sin(dance * 0.5) * 0.85,
            body_roll=math.sin(dance) * 0.34,
            arm_l_rx=-2.7 + math.sin(dance) * 1.05,
            arm_r_rx=-2.7 - math.sin(dance) * 1.05,
            arm_l_rz=-0.25 - hop * 0.45,
            arm_r_rz=0.25 + hop * 0.45,
            leg_l_rx=math.sin(dance) * 0.95,
            leg_r_rx=-math.sin(dance) * 0.95,
            head_yaw=math.sin(dance * 1.5) * 0.35,
            head_pitch=math.sin(dance * 2.0) * 0.16,
            expression="happy",
            show_shadow=False,
        )

        # Dois amigos blocos comemorando nos pódios laterais
        buddy1_cols = {"head": (255, 205, 165), "torso": (235, 55, 75), "arms": (255, 205, 165), "legs": (45, 65, 130)}
        buddy2_cols = {"head": (255, 215, 45), "torso": (155, 65, 235), "arms": (255, 215, 45), "legs": (50, 180, 190)}
        add_roblox_character(
            faces, cam, -2.6, 0.76 + abs(math.cos(dance)) * 0.5, 0.8,
            yaw=0.35 + math.sin(dance * 0.6) * 0.5,
            body_roll=math.cos(dance) * 0.22,
            arm_l_rx=-2.8 + math.cos(dance) * 0.9,
            arm_r_rx=-2.8 - math.cos(dance) * 0.9,
            leg_l_rx=math.cos(dance) * 0.7,
            leg_r_rx=-math.cos(dance) * 0.7,
            scale=0.82,
            colors=buddy1_cols,
            show_shadow=False,
        )
        add_roblox_character(
            faces, cam, 2.6, 0.56 + abs(math.sin(dance + 1.0)) * 0.5, 0.8,
            yaw=-0.35 - math.sin(dance * 0.6) * 0.5,
            body_roll=-math.sin(dance) * 0.22,
            arm_l_rx=-2.8 - math.sin(dance) * 0.9,
            arm_r_rx=-2.8 + math.sin(dance) * 0.9,
            leg_l_rx=-math.sin(dance) * 0.7,
            leg_r_rx=math.sin(dance) * 0.7,
            scale=0.82,
            colors=buddy2_cols,
            show_shadow=False,
        )

        # Chuva de confetes 3D coloridos
        confetti_cols = [(255, 70, 90), (70, 230, 100), (70, 190, 255), (255, 220, 50), (230, 90, 255)]
        for ci in range(18):
            cx = ((ci * 1.73) % 7.4) - 3.7 + math.sin(lt * 3.0 + ci) * 0.35
            # z acima de 1.0 mantém os confetes atrás dos personagens, sem
            # passar na cara deles durante a dança.
            cz = 1.1 + ((ci * 1.19) % 2.8)
            cy = 6.2 - ((lt * 1.8 + ci * 0.45) % 5.8)
            ccol = confetti_cols[ci % len(confetti_cols)]
            add_box(faces, cam, cx, cy, cz, 0.16, 0.16, 0.05, ccol, rx=lt * 5 + ci, ry=lt * 4 + ci)

    # Ordenação Global Painter's Algorithm (mais distante primeiro)
    faces.sort(key=lambda item: item[0], reverse=True)

    for _, poly, fill_col, bord_col in faces:
        draw.polygon(poly, fill=fill_col, outline=bord_col)

    # Legendas e HUD estilo Roblox sobrepostos com nitidez máxima
    draw_overlay_captions(draw, t, act, title, subtitle)

    img.save(f"{OUTDIR}/frame_{f:04d}.png", compress_level=1)


def generate_ambient_soundtrack(wav_path: str) -> None:
    """
    Gera trilha sonora de sons ambientes 3D sincronizados com os 6 atos (90s, estéreo, 44.1kHz),
    sem qualquer narração (apenas ambiência do mundo, passos, boings, vento, foguete e festa).
    """
    import numpy as np

    sr = 44100
    n_samples = sr * DURATION
    t = np.linspace(0.0, DURATION, n_samples, endpoint=False, dtype=np.float32)

    # 1. Ambiência suave de ar livre (vento leve + acordes ambientes suaves tipo marimba/kalimba)
    rng = np.random.default_rng(42)
    noise = rng.normal(0.0, 1.0, n_samples).astype(np.float32)
    # Filtro passa-baixa simples via média móvel para som de brisa suave
    kernel_size = 80
    breeze = np.convolve(noise, np.ones(kernel_size, dtype=np.float32) / kernel_size, mode="same")
    breeze *= (0.04 + 0.02 * np.sin(2.0 * np.pi * 0.18 * t))

    # Notas ambientes suaves (sem melodia intrusiva, apenas atmosfera lúdica)
    freqs = [261.63, 329.63, 392.00, 523.25]  # C4, E4, G4, C5
    pad = np.zeros_like(t)
    for i, f0 in enumerate(freqs):
        mod = 0.5 + 0.5 * np.sin(2.0 * np.pi * (0.08 + i * 0.03) * t + i)
        pad += 0.035 * mod * np.sin(2.0 * np.pi * f0 * t)

    sfx = np.zeros_like(t)

    # Efeitos sonoros ambientes sincronizados por ato:
    # Ato 1 (0-15s): Passos leves nos blocos ("toc-toc")
    for step_t in np.arange(0.3, 14.8, 0.48):
        idx = int(step_t * sr)
        length = int(0.06 * sr)
        if idx + length < n_samples:
            st = np.linspace(0.0, 0.06, length, dtype=np.float32)
            env = np.exp(-st * 55.0)
            sfx[idx:idx + length] += 0.22 * env * np.sin(2.0 * np.pi * (190.0 + (idx % 2) * 35.0) * st)

    # Ato 2 (15-30s): Whoosh do martelo giratório + pulinhos
    for w_t in np.arange(15.2, 29.8, 0.87):
        idx = int(w_t * sr)
        length = int(0.28 * sr)
        if idx + length < n_samples:
            st = np.linspace(0.0, 0.28, length, dtype=np.float32)
            env = np.sin(np.pi * st / 0.28)
            f_sweep = 140.0 + 180.0 * env
            sfx[idx:idx + length] += 0.20 * env * np.sin(2.0 * np.pi * f_sweep * st)

    # Ato 3 (30-45s): Som de mola / trampolim ("Boing!") sincronizado com cada salto (1.35 Hz)
    for b_t in np.arange(30.0, 44.8, 1.0 / 1.35):
        idx = int(b_t * sr)
        length = int(0.45 * sr)
        if idx + length < n_samples:
            st = np.linspace(0.0, 0.45, length, dtype=np.float32)
            env = np.exp(-st * 6.5)
            # Frequência sobe de 180 Hz para 620 Hz com vibrato de mola
            phase = 2.0 * np.pi * (220.0 * st + 420.0 * st * st + 6.0 * np.sin(2.0 * np.pi * 28.0 * st))
            sfx[idx:idx + length] += 0.30 * env * np.sin(phase)

    # Ato 4 (45-60s): Sons de "pop / nham" engraçados na chuva de hambúrguer
    for c_t in np.arange(45.4, 59.8, 0.45):
        idx = int(c_t * sr)
        length = int(0.12 * sr)
        if idx + length < n_samples:
            st = np.linspace(0.0, 0.12, length, dtype=np.float32)
            env = np.exp(-st * 28.0)
            sfx[idx:idx + length] += 0.24 * env * np.sin(2.0 * np.pi * (320.0 + 900.0 * st) * st)

    # Ato 5 (60-75s): Propulsão do foguete (rumble + whoosh espacial)
    r_start, r_end = int(60.0 * sr), int(75.0 * sr)
    rt = t[r_start:r_end] - 60.0
    r_env = np.minimum(1.0, rt / 1.0) * np.minimum(1.0, (15.0 - rt) / 1.0)
    rumble = np.convolve(noise[r_start:r_end], np.ones(140, dtype=np.float32) / 140.0, mode="same")
    sfx[r_start:r_end] += r_env * (0.28 * rumble + 0.10 * np.sin(2.0 * np.pi * (110.0 + 30.0 * np.sin(rt * 3.2)) * rt))

    # Ato 6 (75-90s): Sinos brilhantes de vitória e confetes estourando
    chime_notes = [523.25, 659.25, 783.99, 1046.50]
    for k, ch_t in enumerate(np.arange(75.2, 89.5, 0.35)):
        idx = int(ch_t * sr)
        length = int(0.32 * sr)
        if idx + length < n_samples:
            st = np.linspace(0.0, 0.32, length, dtype=np.float32)
            env = np.exp(-st * 9.0)
            note = chime_notes[k % len(chime_notes)]
            sfx[idx:idx + length] += 0.18 * env * np.sin(2.0 * np.pi * note * st)

    # Mixagem estéreo com fade-in e fade-out suaves
    fade = np.ones_like(t)
    fade[:sr] = np.linspace(0.0, 1.0, sr, dtype=np.float32)
    fade[-2 * sr:] = np.linspace(1.0, 0.0, 2 * sr, dtype=np.float32)

    left = np.clip((breeze + pad + sfx) * fade, -0.95, 0.95)
    right = np.clip((breeze * 0.9 + pad + np.roll(sfx, 220)) * fade, -0.95, 0.95)

    stereo = np.empty(n_samples * 2, dtype=np.int16)
    stereo[0::2] = (left * 32767).astype(np.int16)
    stereo[1::2] = (right * 32767).astype(np.int16)

    os.makedirs(os.path.dirname(wav_path), exist_ok=True)
    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    if os.environ.get("ROBLOX_SMOKE"):
        # Renderiza frames de amostra para inspeção visual (1 ou 2 por ato)
        sample_frames = (
            [int(x) for x in os.environ["ROBLOX_SMOKE"].split(",")]
            if os.environ["ROBLOX_SMOKE"] not in ("1", "0")
            else [30, 420, 780, 1140, 1500, 1860]
        )
        for f in sample_frames:
            render_single_frame(f)
        print("Smoke frames renderizados:", sample_frames)
        return

    print("Gerando trilha de sons ambientes sincronizada (90s)...")
    generate_ambient_soundtrack("/home/user/open-higgsfield/arena-temp/trilha-ambiente.wav")
    print(f"Renderizando {TOTAL_FRAMES} frames 3D ({DURATION}s @ {FPS}fps) em paralelo...")
    workers = max(1, mp.cpu_count())
    with mp.Pool(processes=workers) as pool:
        for idx, _ in enumerate(pool.imap_unordered(render_single_frame, range(TOTAL_FRAMES), chunksize=24), 1):
            if idx % 360 == 0 or idx == TOTAL_FRAMES:
                print(f"  Progresso: {idx}/{TOTAL_FRAMES} frames ({idx * 100 // TOTAL_FRAMES}%)")
    print("Render 3D concluído!")


if __name__ == "__main__":
    main()
