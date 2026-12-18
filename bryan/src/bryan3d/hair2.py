"""Cabelo definitivo do Bryan — construção nova, aplicada ao modelo.

Substitui os 48 tufos em cunha do modelo antigo (pontiagudos, soltos e com
borda reta na testa) por quatro elementos que trabalham juntos:

* ``base_mass``      — casca colada ao crânio que fecha o couro cabeludo e
  define a espessura do volume;
* ``fringe_curtain`` — cortina frontal com borda ondulada: garante testa sem
  falhas e uma linha do cabelo orgânica, acima das sobrancelhas;
* ``crown_curls``    — bloco escuro + cachos grandes no topo, fechando a coroa
  (sem leque radial nem "careca" vista de cima);
* ``strand``         — mecha chata e arredondada que viaja sobre a massa, com
  perfil de raiz fina → meio cheio → ponta arredondada que afunda na massa
  (por isso não existem pontas soltas ou espinhos).

As mechas são distribuídas por ``strand_layout`` em camadas com variação
determinística (topo, coroa, média, baixa, franja e nuca), o que dá
sobreposição irregular em vez de anéis concêntricos.

``character.hair_meshes`` apenas delega para ``hair_meshes`` daqui (import local,
para não criar ciclo de importação) e devolve uma única malha presa ao osso ``head``.

Para renderizar com a construção antiga (só comparação)::

    import importlib, bryan3d.character as C
    importlib.reload(C)
"""
from __future__ import annotations

import math

import numpy as np

from . import character as C
from .mesh import Mesh, _orient_outward, merge, normalize

WHORL_AZ = math.radians(162.0)          # redemoinho, atrás e no alto
WHORL_T = 0.74


# --------------------------------------------------------------------------- #
# linha do cabelo e espessura da massa
# --------------------------------------------------------------------------- #
def hairline(a: float) -> float:
    """Altura da linha do cabelo (t = y / raio da cabeça) por azimute."""
    return -0.02 + 0.40 * math.cos(a) - 0.02 * math.cos(2.0 * a)


def thickness(a: float, t: float) -> float:
    """Quanto a massa se afasta do crânio (mais alta no topo, mais cheia atrás)."""
    front = max(0.0, math.cos(a))
    back = max(0.0, -math.cos(a))
    rise = 0.046 * max(0.0, (t + 0.10)) ** 0.80
    return 0.020 + rise + 0.018 * back - 0.008 * front


def _face_limit(az: float) -> float:
    """Altura mínima (t) que uma mecha pode alcançar em cada azimute."""
    a = abs(((math.degrees(az) + 180.0) % 360.0) - 180.0)
    if a < 52.0:
        return 0.370                     # testa: testa livre, acima das sobrancelhas
    if a < 78.0:
        return 0.300
    if a < 104.0:
        return 0.090                     # têmporas, acima da orelha
    if a < 134.0:
        return 0.090 - (a - 104.0) * 0.0130   # desce atrás da orelha
    return -0.30                         # nuca


def _t_at(az: float, v: float) -> float:
    t0 = hairline(az)
    t = t0 + (1.0 - t0) * (1.0 - (1.0 - v) ** 1.30)
    return min(t, 0.995)


# --------------------------------------------------------------------------- #
# volume base
# --------------------------------------------------------------------------- #
def _relief(az: float, v: float) -> float:
    """Relevo low-poly da superfície (evita a leitura de bola lisa)."""
    return (0.0060 * math.sin(6.0 * az + 1.1) * math.sin(math.pi * min(v, 1.0)) ** 0.7
            + 0.0032 * math.sin(11.0 * az + 2.3) * math.sin(2.2 * math.pi * v))


def cap_layer(edge_fn, off_extra: float = 0.0, nu: int = 48, nv: int = 10,
              mat: str = "hair", inner_mat: str = "hair_deep",
              relief: float = 1.0, taper: float = 0.0, shell: float = 0.013,
              t_max: float = 0.995) -> Mesh:
    """Camada de cabelo em casca: superfície externa, interna e borda recortada.

    `edge_fn(az)` define a altura (t) da borda inferior — é ela que desenha os
    cachos da silhueta.
    """
    def surf(extra: float):
        def fn(u, v):
            az = u * 2.0 * math.pi
            t0 = edge_fn(az)
            t = t0 + (1.0 - t0) * (1.0 - (1.0 - v) ** 1.30)
            t = min(t, t_max)
            extra_off = off_extra
            if taper > 0.0:                       # afina a borda: sem degrau/borda grossa
                extra_off *= min(1.0, (v / taper) ** 0.85)
            off = thickness(az, t) + extra_off + extra
            if relief:
                off += _relief(az, v) * relief
            return C.skull_surface(az, t, off)
        return fn

    out = C._surface(surf(0.0), nu, nv, mat, False, close_u=True, pole_top=True)
    inn = C._surface(surf(-shell), nu, nv, inner_mat, False, close_u=True, pole_top=True)
    rim = C.quad_strip(out.verts[:nu], inn.verts[:nu], mat=inner_mat, smooth=False)
    return merge(out, inn, rim, name="hair_layer")


def fringe_edge(az: float) -> float:
    """Borda da cortina frontal: arco liso, mais alto no centro, com ondulações suaves."""
    d = math.degrees(az)
    a = abs(((d + 180.0) % 360.0) - 180.0)
    front = 1.0 - min(1.0, max(0.0, (a - 62.0) / 48.0))       # 1 na testa, 0 atrás
    arch = 0.390 - 0.034 * (min(a, 66.0) / 66.0) ** 1.5
    # ondulação larga: a linha do cabelo nunca é uma reta
    arch += 0.034 * math.cos(2.4 * az + 0.75) + 0.014 * math.cos(5.1 * az + 2.2)
    if a < 100.0:                                            # costeleta: para acima da orelha
        tail = 0.392 - (a - 62.0) * 0.0095
    elif a < 140.0:                                          # atrás da orelha desce para a nuca
        tail = 0.031 - (a - 100.0) * 0.0078
    else:
        tail = -0.30
    tail = max(tail, -0.30)
    return arch * front + tail * (1.0 - front)


def base_mass(nu: int = 48, nv: int = 12) -> Mesh:
    return cap_layer(lambda az: fringe_edge(az) + 0.030, 0.0, nu, nv, "hair", relief=1.0)


def crown_curls() -> Mesh:
    """Cachos grandes no topo: fecham a coroa sem o leque radial de um polo."""
    parts = []
    # bloco escuro que fecha a coroa: nenhuma fresta mostra o crânio nem o polo
    parts.append(C.superellipsoid(0.140, 0.098, 0.130, 12, 7, 0.75, 0.72,
                                  mat="hair", smooth=False)
                 .translate(0.0, 1.502, 0.012))
    specs = [(-20.0, 0.985, 0.086, 0.074, 0.070, 0.35, "hair"),
             (48.0, 0.975, 0.080, 0.070, 0.066, -0.30, "hair"),
             (112.0, 0.955, 0.078, 0.068, 0.064, 0.20, "hair_hi"),
             (176.0, 0.965, 0.082, 0.072, 0.068, -0.25, "hair"),
             (238.0, 0.955, 0.076, 0.066, 0.062, 0.30, "hair"),
             (300.0, 0.975, 0.080, 0.070, 0.066, -0.35, "hair_hi")]
    for az, t, rx, ry, rz, roll, mat in specs:
        p = C.skull_surface(math.radians(az), t, thickness(math.radians(az), t) * 0.35)
        blob = C.superellipsoid(rx, ry, rz, 9, 6, 0.62, 0.60, mat=mat, smooth=False)
        blob = blob.rotate((0, 1, 0), roll * 40.0).rotate((0, 0, 1), roll * 20.0)
        parts.append(blob.translate(float(p[0]) * 0.72, float(p[1]) + 0.012,
                                    float(p[2]) * 0.72 + 0.006))
    return merge(*parts, name="crown")


def fringe_curtain(nu: int = 48, nv: int = 9) -> Mesh:
    """Cortina contínua que garante testa sem falhas e uma linha frontal macia."""
    return cap_layer(fringe_edge, 0.020, nu, nv, "hair", relief=0.7,
                     taper=0.30, shell=0.008)


# --------------------------------------------------------------------------- #
# mecha
# --------------------------------------------------------------------------- #
def strand(az0: float, t0: float, daz: float, dt: float, width: float, thick: float,
           lift0: float = 0.004, lift1: float = 0.010, flick: float = 0.014,
           roll: float = 0.0, mat: str = "hair", nu_ring: int = 8,
           wave: float = 0.0, phase: float = 0.0, floor: float = 0.012) -> Mesh:
    """Mecha achatada que corre sobre a massa, ponta arredondada com leve virada.

    az0/t0: início no crânio; daz/dt: deslocamento total do caminho;
    lift0/lift1: afastamento da massa no início/fim; flick: virada da ponta.
    """
    ss = [0.0, 0.14, 0.32, 0.52, 0.72, 0.88, 1.0]
    rf = [0.44, 0.90, 1.04, 1.02, 0.94, 0.80, 0.62]
    pts, norms = [], []
    for s in ss:
        az = az0 + daz * s
        t = max(t0 + dt * s, _face_limit(az), fringe_edge(az) + floor)
        dip = 1.0 - 0.85 * max(0.0, (s - 0.78) / 0.22) ** 1.2   # a ponta afunda na massa
        off = thickness(az, t) + (lift0 + (lift1 - lift0) * s) * dip
        off += flick * max(0.0, (s - 0.72) / 0.28) ** 1.6 * dip
        off += wave * math.sin(6.0 * s + phase) * s
        off = min(off, thickness(az, t) + 0.038)   # nada salta fora do volume
        pts.append(C.skull_surface(az, t, off))
        n = normalize((C.skull_surface(az, t, off) - C.HEAD_C) / (C.HEAD_R ** 2))
        norms.append(n)

    tans = []
    for i in range(len(pts)):
        if i == 0:
            tg = pts[1] - pts[0]
        elif i == len(pts) - 1:
            tg = pts[-1] - pts[-2]
        else:
            tg = pts[i + 1] - pts[i - 1]
        tans.append(normalize(tg))

    rings = []
    for i, (p, tg, n, r) in enumerate(zip(pts, tans, norms, rf)):
        side = normalize(np.cross(n, tg))            # deitada sobre a superfície
        up = normalize(np.cross(tg, side))
        ang = roll * i * 0.45
        sx = side * math.cos(ang) + up * math.sin(ang)
        uz = up * math.cos(ang) - side * math.sin(ang)
        ww = width * 0.5 * r
        hh = thick * 0.5 * r
        ring = []
        for k in range(nu_ring):
            a = 2.0 * math.pi * k / nu_ring
            # seção superelíptica: fita com cantos arredondados
            cx = math.copysign(abs(math.cos(a)) ** 0.90, math.cos(a))
            cy = math.copysign(abs(math.sin(a)) ** 0.90, math.sin(a))
            ring.append(p + sx * (ww * cx) + uz * (hh * cy))
        rings.append(ring)

    # ponta arredondada
    tip_c = pts[-1] + tans[-1] * 0.010
    side = normalize(np.cross(norms[-1], tans[-1]))
    up = normalize(np.cross(tans[-1], side))
    cap = []
    for k in range(nu_ring):
        a = 2.0 * math.pi * k / nu_ring
        cap.append(tip_c + side * (width * 0.5 * 0.44 * math.cos(a))
                   + up * (thick * 0.5 * 0.44 * math.sin(a)))
    pole = tip_c + tans[-1] * 0.006

    verts = [v for ring in rings for v in ring] + cap + [pole]
    pole_i = len(verts) - 1
    root_i = len(verts)
    verts.append(pts[0] - tans[0] * 0.006)

    tris = []
    for i in range(len(rings) - 1):
        a0, b0 = i * nu_ring, (i + 1) * nu_ring
        for k in range(nu_ring):
            k2 = (k + 1) % nu_ring
            tris += [(a0 + k, a0 + k2, b0 + k2), (a0 + k, b0 + k2, b0 + k)]
    last = (len(rings) - 1) * nu_ring
    cap0 = len(rings) * nu_ring
    for k in range(nu_ring):
        k2 = (k + 1) % nu_ring
        tris += [(last + k, last + k2, cap0 + k2), (last + k, cap0 + k2, cap0 + k)]
        tris.append((cap0 + k, cap0 + k2, pole_i))
    for k in range(nu_ring):
        tris.append((k, (k + 1) % nu_ring, root_i))

    m = Mesh(np.array(verts), np.array(tris, np.int32), [mat] * len(tris),
             np.array([False] * len(tris)), "strand")
    return _orient_outward(m)


# --------------------------------------------------------------------------- #
# organização das mechas
# --------------------------------------------------------------------------- #
def _rnd(i: int, salt: float = 0.0) -> float:
    """Ruído determinístico 0..1 (deixa as mechas irregulares, sem aleatoriedade real)."""
    v = math.sin(i * 12.9898 + salt * 78.233) * 43758.5453
    return v - math.floor(v)


def _lerp(a, b, t):
    return a + (b - a) * t


def _tier(n, t_lo, t_hi, az_lo, az_hi, drop, length_scale, off, salt, mats,
          sweep=1.0, wscale=1.0, floor=-0.008, fjit=0.020):
    """Gera `n` mechas de uma camada com variação suave e determinística."""
    out = []
    for k in range(n):
        u = (k + 0.5) / n
        az = _lerp(az_lo, az_hi, u) + (_rnd(k, salt) - 0.5) * 16.0
        t = _lerp(t_lo, t_hi, _rnd(k, salt + 1.0))
        span = _lerp(0.65, 1.35, _rnd(k, salt + 2.0)) * length_scale
        w = _lerp(0.072, 0.094, _rnd(k, salt + 3.0)) * wscale
        th = w * _lerp(0.94, 1.14, _rnd(k, salt + 4.0))
        daz = (span * 30.0 * sweep) * (1.0 if az >= 0 else -1.0) * _lerp(0.55, 1.20, _rnd(k, salt + 5.0))
        dt = -span * drop
        out.append((az, t, daz, dt, w, th,
                    off * 0.55 + _rnd(k, salt + 6.0) * 0.004,
                    off * 0.55 + 0.006 + _rnd(k, salt + 7.0) * 0.006,
                    _lerp(0.002, 0.007, _rnd(k, salt + 8.0)),
                    (_rnd(k, salt + 9.0) - 0.5) * 0.34,
                    mats[k % len(mats)], floor + (_rnd(k, salt + 11.0) - 0.5) * fjit,
                    _lerp(0.002, 0.009, _rnd(k, salt + 12.0)), _rnd(k, salt + 13.0) * 6.0))
    return out


def strand_layout():
    """Camadas de mechas grandes, irregulares e sobrepostas."""
    D = math.radians
    mats = ("hair", "hair", "hair_hi", "hair", "hair")
    out = []
    # topo / coroa: mechas que escorrem do redemoinho para frente e para os lados
    out += _tier(10, 0.74, 0.95, -50.0, 150.0, 0.55, 0.82, 0.026, 2.0, mats, sweep=0.55)
    # camada média alta
    out += _tier(16, 0.45, 0.80, -162.0, 162.0, 0.55, 0.95, 0.020, 5.0, mats, sweep=0.55)
    # camada média baixa, contorna as têmporas
    out += _tier(16, 0.15, 0.50, -178.0, 178.0, 0.50, 0.85, 0.012, 9.0, mats, sweep=0.40)
    # franja: mechas curtas sobre a testa, pontas acima das sobrancelhas
    out += _tier(11, 0.50, 0.66, -68.0, 68.0, 0.42, 0.70, 0.016, 13.0, ("hair", "hair", "hair_hi"),
                 sweep=1.0, floor=-0.004, fjit=0.050)
    # nuca
    out += _tier(7, 0.00, -0.12, 155.0, 205.0, 0.35, 0.60, 0.008, 17.0, ("hair", "hair", "hair"),
                 sweep=0.25, wscale=0.85)
    return out


def hair_meshes() -> Mesh:
    """Uma casca discreta (só para fechar o couro) + mechas grandes sobrepostas."""
    parts = [base_mass(), fringe_curtain(), crown_curls()]
    for (az, t, daz, dt, w, th, l0, l1, fl, roll, mat, flr, wv, ph) in strand_layout():
        parts.append(strand(math.radians(az), t, math.radians(daz), dt, w, th,
                            lift0=l0, lift1=l1, flick=fl, roll=roll, mat=mat,
                            floor=flr, wave=wv, phase=ph))
    return merge(*parts, name="hair")
