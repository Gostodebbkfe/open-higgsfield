#!/usr/bin/env python3
"""Render "A invenção do Wi-Fi em 90 segundos" — dialogued YouTube Short.

Two voices reconstruct the invention as a timeline: ALOHAnet (1971), the FCC's
unlicensed ISM bands (1985), CSIRO's FFT patent (1996), IEEE 802.11 (1997) and
the Wi-Fi Alliance name/certification (1999). Motion is fluid rather than
mechanical: curved 3D ribbons with eased rotation, breathing scale, drifting
particles, a camera push on every cut, sliding type and kinetic captions synced
to each spoken line. Date cards and an accumulating concept trail support the
story. No studio, tool, model or agent name appears in any frame.

Narration MP3s in content/shorts/audio are pre-timed (leading/trailing silence
trimmed, 1.16x tempo) so the two-voice dialogue fits exactly ninety seconds.

Usage:
  .venv/bin/python scripts/shorts-video/render.py
  SHORTS_SMOKE=1 .venv/bin/python scripts/shorts-video/render.py  # stills only
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
STORYBOARD = ROOT / "src" / "shorts" / "storyboard.json"
TIMELINE = ROOT / "src" / "shorts" / "timeline.json"
SCENES_DIR = ROOT / "public" / "shorts" / "scenes"
AUDIO_DIR = ROOT / "content" / "shorts" / "audio"
FONT_PATH = ROOT / "public" / "wifi" / "Inter.ttf"
OUT_DIR = ROOT / "public" / "shorts"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

W, H, FPS = 1080, 1920, 30
SR = 48000
TOTAL = 90.0
TOTAL_FRAMES = int(TOTAL * FPS)  # 2700 — exactly ninety seconds
LEAD = 0.55                     # beat before the first line
GAP = 0.22                      # conversational pause between turns
TAIL = 1.10                     # fixation beat after the last line
FADE = 0.12                     # quick dip on each cut
BIG_SCALE = 1.22

GROUND = (10, 10, 11)
ACCENT = (209, 254, 23)
WHITE = (247, 248, 244)
SOFT = (203, 208, 198)
DIM = (120, 124, 116)

_FONT_CACHE: dict[tuple[int, str], ImageFont.FreeTypeFont] = {}


def font(size: int, weight: str = "Regular") -> ImageFont.FreeTypeFont:
    key = (size, weight)
    if key not in _FONT_CACHE:
        f = ImageFont.truetype(str(FONT_PATH), size)
        try:
            f.set_variation_by_name(weight.encode("ascii"))
        except (AttributeError, OSError, ValueError):
            pass
        _FONT_CACHE[key] = f
    return _FONT_CACHE[key]


def alpha(color, a: int = 255):
    return (*color, a)


def draw_tracked(draw, x, y, text, fnt, fill, spacing=2.0):
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + spacing
    return x - spacing


def tracked_width(draw, text, fnt, spacing=2.0):
    return sum(draw.textlength(ch, font=fnt) + spacing for ch in text) - spacing


def wrap(draw, text, fnt, max_width, max_lines=3):
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=fnt) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines[:max_lines]


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    src, dst = img.width / img.height, w / h
    if src > dst:
        nw = round(img.height * dst)
        left = (img.width - nw) // 2
        img = img.crop((left, 0, left + nw, img.height))
    else:
        nh = round(img.width / dst)
        top = (img.height - nh) // 2
        img = img.crop((0, top, img.width, top + nh))
    return img.resize((w, h), Image.Resampling.LANCZOS)


def make_overlay() -> Image.Image:
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    top = np.clip((0.34 - ys) / 0.34, 0.0, 1.0) ** 1.2 * 200
    bottom = np.clip((ys - 0.58) / 0.42, 0.0, 1.0) ** 1.3 * 230
    sides = np.clip((np.abs(xs - 0.5) - 0.30) / 0.20, 0.0, 1.0) ** 1.4 * 68
    a = np.clip(np.maximum(np.broadcast_to(top, (H, W)),
                           np.broadcast_to(bottom, (H, W))) + sides + 16,
                0, 242).astype(np.uint8)
    rgba = np.empty((H, W, 4), dtype=np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = GROUND
    rgba[..., 3] = a
    return Image.fromarray(rgba, "RGBA")


# ---------------------------------------------------------------------------
# Organic 3D: smooth ribbons and soft rings, eased rotation, breathing scale.
# ---------------------------------------------------------------------------

def geometry(mode: str, t: float):
    ph = t * 0.62
    lines, dots = [], []

    if mode == "wave":
        for i in range(7):
            v = -0.95 + 0.32 * i
            lines.append([(float(-1.35 + 2.7 * j / 44), v,
                           0.23 * math.sin(2.5 * (-1.35 + 2.7 * j / 44) + ph + i * 0.5)
                           * math.cos(0.8 * v + ph * 0.35))
                          for j in range(45)])
            dots.append((-1.35 + 2.7 * (i * 6) / 44, v, 0.0))
        for k in range(3):
            lines.append([(0.92 * math.cos(2 * math.pi * j / 48),
                           -0.15 + 0.30 * k + 0.22 * math.sin(2 * math.pi * j / 48),
                           0.60 * math.sin(2 * math.pi * j / 48) + 0.10 * k)
                          for j in range(49)])

    elif mode == "packets":
        for i in range(4):
            row = []
            for j in range(45):
                u = -1.35 + 2.7 * j / 44
                row.append((u, -0.85 + 0.50 * i + 0.16 * math.sin(2.4 * u + ph + i),
                            0.24 * math.sin(2.0 * u + ph + i * 0.7)))
            lines.append(row)
            dots.append(row[10 + 8 * i])
        for k in range(8):
            cx = 1.05 * math.cos(2 * math.pi * k / 8 + ph * 0.4)
            cy = -1.15 + 2.4 * ((k / 8 + t * 0.075) % 1.0)
            cz = 0.45 * math.sin(2 * math.pi * k / 8 + ph)
            lines.append([(cx + 0.13 * math.cos(2 * math.pi * j / 24),
                           cy + 0.13 * math.sin(2 * math.pi * j / 24), cz)
                          for j in range(25)])
            dots.append((cx, cy, cz))

    elif mode == "lanes":
        for i in range(8):
            y = -0.95 + 0.27 * i
            lines.append([(float(-1.35 + 2.7 * j / 44),
                           y + 0.11 * math.sin(2.1 * (-1.35 + 2.7 * j / 44) + ph + i * 0.55),
                           0.17 * math.sin(2.7 * (-1.35 + 2.7 * j / 44) + ph + i * 0.4))
                          for j in range(45)])
            dots.append((0.0, y, 0.0))

    elif mode == "nodes":
        centre = (0.0, 0.0, 0.0)
        dots = [centre]
        for k in range(6):
            a = 2 * math.pi * k / 6 + ph * 0.28
            end = (1.05 * math.cos(a), 1.05 * math.sin(a) * 0.92,
                   0.72 * math.sin(a))
            bend = 0.26 * math.sin(ph + k)
            lines.append([(end[0] * j / 30 + bend * math.sin(math.pi * j / 30),
                           end[1] * j / 30 + bend * math.cos(math.pi * j / 30),
                           end[2] * j / 30) for j in range(31)])
            lines.append([(end[0] + 0.15 * math.cos(2 * math.pi * j / 22),
                           end[1] + 0.15 * math.sin(2 * math.pi * j / 22), end[2])
                          for j in range(23)])
            dots.append(end)
        lines.append([(0.55 * math.cos(2 * math.pi * j / 48),
                       0.55 * math.sin(2 * math.pi * j / 48), 0.0)
                      for j in range(49)])

    else:  # recap — three slow, differently tilted ellipses
        for k in range(3):
            tilt = ph * 0.32 + k * 2.05
            lines.append([(0.90 * math.cos(2 * math.pi * j / 56),
                           0.90 * math.sin(2 * math.pi * j / 56) * math.cos(tilt),
                           0.90 * math.sin(2 * math.pi * j / 56) * math.sin(tilt))
                          for j in range(57)])
            dots.append((0.90, 0.0, 0.0))

    return lines, dots


def project(points, t):
    arr = np.asarray(points, dtype=np.float64)
    # Eased rotation and a slow breathing scale — never a constant spin.
    ry = 0.32 + 0.28 * math.sin(0.24 * t + 0.4)
    rx = 0.40 + 0.13 * math.sin(0.19 * t)
    breath = 1.0 + 0.045 * math.sin(0.5 * t)
    cy, sy, cx, sx = math.cos(ry), math.sin(ry), math.cos(rx), math.sin(rx)
    x = (arr[:, 0] * cy + arr[:, 2] * sy) * breath
    z = -arr[:, 0] * sy + arr[:, 2] * cy
    y = (arr[:, 1] * cx - z * sx) * breath
    z = arr[:, 1] * sx + z * cx
    f = 1250.0 / np.clip(3.6 - z, 1.2, 8.0)
    return np.stack([540.0 + x * f, 960.0 - y * f], axis=1), z


def draw_3d(t: float, mode: str, strength: float = 1.0) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lines, dots = geometry(mode, t)
    flat, spans = [], []
    for line in lines:
        spans.append((len(flat), len(line)))
        flat.extend(line)
    dot_start = len(flat)
    flat.extend(dots)
    coords, depth = project(flat, t)

    glow = alpha(ACCENT, int(22 * strength))
    core = alpha(ACCENT, int(104 * strength))
    for start, count in spans:
        d.line([tuple(map(float, p)) for p in coords[start:start + count]],
               fill=glow, width=10, joint="curve")
    for start, count in spans:
        d.line([tuple(map(float, p)) for p in coords[start:start + count]],
               fill=core, width=3, joint="curve")
    for i in range(dot_start, len(flat)):
        r = min(9.0, 3.5 + max(0.0, depth[i] + 0.4) * 2.6)
        x, y = coords[i]
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=alpha((228, 255, 150), int(150 * strength)))

    # Slow drifting motes: depth without a rigid grid.
    for i in range(34):
        x = 540 + 455 * math.sin(i * 1.73 + t * 0.13 + i * 0.31)
        y = 960 + 690 * math.cos(i * 2.27 + t * 0.09)
        r = 1.4 + 2.0 * (0.5 + 0.5 * math.sin(i + t * 0.7))
        a = int((28 + 48 * (0.5 + 0.5 * math.sin(i * 0.9 + t * 0.5))) * strength)
        d.ellipse([x - r, y - r, x + r, y + r], fill=alpha(ACCENT, a))
    return layer


# ---------------------------------------------------------------------------
# Type layers
# ---------------------------------------------------------------------------

def static_layer(scene: dict, index: int, total: int) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    f_step = font(26, "SemiBold")
    label = f"PASSO {index + 1:02d} / {total:02d}  ·  {scene['phase']}"
    draw_tracked(d, (W - tracked_width(d, label, f_step, 2.2)) / 2, 178,
                 label, f_step, alpha(ACCENT), 2.2)
    d.rectangle([120, 248, 960, 251], fill=alpha((52, 54, 50)))
    d.rectangle([120, 248, 120 + 840 * (index + 1) / total, 251], fill=alpha(ACCENT))

    f_title = font(84, "Bold")
    y = 388
    for line in wrap(d, scene["title"].upper(), f_title, 880, 2):
        d.text(((W - d.textlength(line, font=f_title)) / 2, y), line,
               font=f_title, fill=alpha(WHITE))
        y += 96

    f_an = font(38, "Medium")
    y = 686
    for line in wrap(d, scene["analogy"], f_an, 880, 2):
        d.text(((W - d.textlength(line, font=f_an)) / 2, y), line,
               font=f_an, fill=alpha(SOFT))
        y += 50

    fact = scene.get("fact", "")
    if fact:
        f_fact = font(29, "Medium")
        fw = d.textlength(fact, font=f_fact) + 44
        left = (W - fw) / 2
        d.rounded_rectangle([left, 810, left + fw, 866], radius=28,
                            outline=alpha(ACCENT, 120), width=1,
                            fill=alpha((14, 16, 12), 190))
        d.text((left + 22, 822), fact, font=f_fact, fill=alpha(ACCENT))
    return layer


def caption_layer(text: str) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lines, f = [], font(48, "Medium")
    for size in (48, 44, 40, 36):
        f = font(size, "Medium")
        lines = wrap(d, text, f, 880, 4)
        if len(lines) <= 2:
            break
    lines = lines[:2]
    line_h = f.size + 14
    box_h = len(lines) * line_h + 38
    width = max(d.textlength(line, font=f) for line in lines) + 62
    left, top = (W - width) / 2, H - 230 - box_h
    d.rounded_rectangle([left, top, left + width, top + box_h], radius=16,
                        fill=(6, 7, 8, 226))
    y = top + 17
    for line in lines:
        d.text(((W - d.textlength(line, font=f)) / 2, y), line, font=f,
               fill=alpha(WHITE))
        y += line_h
    return layer


def draw_keywords(d, t, reveal_times, keywords):
    f = font(26, "SemiBold")
    widths = [d.textlength(k, font=f) + 46 for k in keywords]
    total_w = sum(widths) + 14 * (len(widths) - 1)
    x, y = (W - total_w) / 2, 1320
    for i, (k, w) in enumerate(zip(keywords, widths)):
        active = t >= reveal_times[i]
        if 0 <= t - reveal_times[i] < 0.75:
            d.rounded_rectangle([x - 5, y - 5, x + w + 5, y + 61], radius=33,
                                outline=ACCENT, width=3)
        d.rounded_rectangle([x, y, x + w, y + 56], radius=28,
                            outline=ACCENT if active else (58, 60, 52), width=2,
                            fill=(18, 20, 15) if active else (14, 15, 14))
        d.text((x + 23, y + 12), k, font=f, fill=ACCENT if active else DIM)
        x += w + 14


def draw_quiz(d, quiz):
    d.rounded_rectangle([110, 1010, 970, 1240], radius=26,
                        fill=(15, 16, 14), outline=ACCENT, width=3)
    f_lab = font(28, "Bold")
    label = quiz["label"]
    d.text(((W - d.textlength(label, font=f_lab)) / 2, 1052), label,
           font=f_lab, fill=ACCENT)
    f_ans = font(44, "Medium")
    y = 1110
    for line in wrap(d, quiz["answer"], f_ans, 800, 2):
        d.text(((W - d.textlength(line, font=f_ans)) / 2, y), line,
               font=f_ans, fill=WHITE)
        y += 56


def split_captions(text: str, max_chars: int = 44) -> list[str]:
    chunks: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        parts, rest = [], sentence.strip()
        while len(rest) > max_chars:
            candidates = [rest.rfind(mark, 0, max_chars + 10)
                          for mark in ("; ", ": ", ", ")]
            best = max((c for c in candidates if c >= max_chars * 0.40), default=-1)
            cut = best + 2 if best >= 0 else rest.rfind(" ", 0, max_chars)
            if cut < 12:
                cut = max_chars
            parts.append(rest[:cut].strip())
            rest = rest[cut:].strip()
        if rest:
            parts.append(rest)
        if len(parts) > 1 and len(parts[-1]) < 14:
            merged = f"{parts[-2]} {parts[-1]}"
            if len(merged) <= max_chars + 18:
                parts[-2:] = [merged]
        chunks.extend(parts)
    return chunks


def decode_audio(path: Path, speed: float = 1.0) -> np.ndarray:
    cmd = [FFMPEG, "-v", "error", "-i", str(path)]
    if speed != 1.0:
        cmd += ["-filter:a", f"atempo={speed:.4f}"]
    cmd += ["-f", "f32le", "-ac", "1", "-ar", str(SR), "-"]
    return np.frombuffer(subprocess.run(cmd, check=True, stdout=subprocess.PIPE).stdout,
                         dtype="<f4").copy()


def ambient_bed(samples: int, starts: list[float]) -> np.ndarray:
    t = np.arange(samples, dtype=np.float32) / SR
    bed = np.zeros(samples, dtype=np.float32)
    for i, f in enumerate((55.0, 82.41, 110.0, 164.81, 220.0)):
        lfo = 0.55 + 0.45 * np.sin(2 * np.pi * (0.043 + i * 0.011) * t + i)
        bed += (0.42 / (i + 1)) * lfo * np.sin(2 * np.pi * f * t + i * 0.6)
    bed *= 0.030
    bed *= np.clip(t / 2.0, 0, 1) * np.clip((TOTAL - t) / 3.0, 0, 1)

    rng = np.random.default_rng(11)
    kernel = np.ones(64, dtype=np.float32) / 64
    for start in starts[1:]:
        first = int(start * SR)
        n = min(int(0.40 * SR), max(0, samples - first))
        if n <= 0:
            continue
        q = np.arange(n, dtype=np.float32) / SR
        noise = rng.standard_normal(n).astype(np.float32)
        air = np.convolve(noise, kernel, mode="same")
        env = np.sin(np.pi * q / 0.40) ** 2 * np.exp(-2.5 * q)
        bed[first:first + n] += 0.020 * air * env
        ping = 0.024 * np.exp(-9 * q) * np.sin(2 * np.pi * 523.25 * q)
        bed[first:first + n] += ping
    return bed


def vtt_time(s: float) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d}.{ms:03d}"


def build() -> None:
    story = json.loads(STORYBOARD.read_text(encoding="utf-8"))
    scenes = story["scenes"]
    keywords = story["keywords"]
    overlay = make_overlay()
    files = [AUDIO_DIR / line["audio"] for scene in scenes for line in scene["lines"]]
    line_counts = [len(scene["lines"]) for scene in scenes]

    speed = 1.0
    while True:
        voices = [decode_audio(path, speed) for path in files]
        lengths = [len(v) / SR for v in voices]
        speech_total = sum(lengths) + GAP * (len(files) - len(scenes))
        used = speech_total + len(scenes) * LEAD + (len(scenes) - 1) * TAIL
        if TOTAL - used >= 1.2 or speed >= 1.02:
            break
        speed = min(1.02, speed + 0.02)

    planned, cursor, vi = [], 0.0, 0
    for i, scene in enumerate(scenes):
        n = line_counts[i]
        speech = sum(lengths[vi:vi + n]) + GAP * (n - 1)
        tail = TAIL if i < len(scenes) - 1 else TOTAL - cursor - LEAD - speech
        duration = LEAD + speech + tail
        spans, at = [], cursor + LEAD
        for j in range(n):
            line = scene["lines"][j]
            d = lengths[vi + j]
            spans.append({"voice": line["voice"], "text": line["text"],
                          "start": at, "end": at + d, "audio": voices[vi + j]})
            at += d + GAP
        img = Image.open(SCENES_DIR / scene["image"]).convert("RGB")
        planned.append({
            "scene": scene, "index": i, "start": cursor,
            "end": cursor + duration, "duration": duration,
            "spans": spans, "voice_start": spans[0]["start"],
            "voice_end": spans[-1]["end"],
            "bg": cover(img, round(W * BIG_SCALE), round(H * BIG_SCALE)),
            "static": static_layer(scene, i, len(scenes)),
            "pan": 1 if i % 2 == 0 else -1,
        })
        vi += n
        cursor += duration
    assert abs(cursor - TOTAL) < 0.001, cursor

    # Five historical concepts light up after the opening question.
    reveal_times = [p["spans"][0]["start"] +
                    0.35 * (p["spans"][0]["end"] - p["spans"][0]["start"])
                    for p in planned[1:]]

    cues: list[dict] = []
    for p in planned:
        windows = []
        for span in p["spans"]:
            chunks = split_captions(span["text"])
            weights = [max(len(c), 22) for c in chunks]
            total_w = sum(weights) or 1
            at = span["start"]
            for chunk, weight in zip(chunks, weights):
                length = (span["end"] - span["start"]) * weight / total_w
                window = {"start": at, "end": at + length,
                          "layer": caption_layer(chunk), "text": chunk}
                windows.append(window)
                cues.append({"start": at, "end": at + length, "text": chunk,
                             "scene": p["scene"]["id"]})
                at += length
        p["captions"] = windows

    n_samples = round(TOTAL * SR)
    master = np.zeros(n_samples, dtype=np.float32)
    for p in planned:
        for span in p["spans"]:
            first = int(span["start"] * SR)
            last = min(n_samples, first + len(span["audio"]))
            master[first:last] += span["audio"][: last - first]
    master += ambient_bed(n_samples, [p["start"] for p in planned])
    peak = float(np.max(np.abs(master))) or 1.0
    if peak > 0.94:
        master *= 0.94 / peak
    stereo = np.repeat(np.clip(master, -1, 1)[:, None], 2, axis=1)
    pcm = (stereo * 32767.0).astype("<i2")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = Path(tmp.name)
    with wave.open(str(wav_path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SR)
        wav.writeframes(pcm.tobytes())

    video_path = OUT_DIR / "wifi-90s-shorts.mp4"
    cmd = [FFMPEG, "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", str(wav_path),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
           "-movflags", "+faststart", str(video_path)]

    def frame_at(t: float) -> Image.Image:
        p = planned[min(len(planned) - 1,
                        next((i for i, q in enumerate(planned) if t < q["end"]),
                             len(planned) - 1))]
        local = min(max(t - p["start"], 0.0), p["duration"] - 1 / FPS)
        k = min(max(local / p["duration"], 0.0), 1.0)
        # A camera push settles in the first fifth of a second, then drifts.
        zoom = 1.0 + 0.055 * k + 0.10 * math.exp(-local / 0.20)
        big = p["bg"]
        cw, ch = W / zoom, H / zoom
        max_x, max_y = big.width - cw, big.height - ch
        fx = 0.30 + 0.40 * k if p["pan"] > 0 else 0.70 - 0.40 * k
        fy = 0.35 + 0.28 * k if p["pan"] > 0 else 0.63 - 0.28 * k
        x, y = max_x * fx, max_y * fy
        crop = big.crop((round(x), round(y), round(x + cw), round(y + ch)))
        frame = crop.resize((W, H), Image.Resampling.BILINEAR).convert("RGB")

        last = p["index"] == len(planned) - 1
        first_line = p["spans"][0]
        learner_line = p["spans"][1] if len(p["spans"]) > 1 else first_line
        question_at = first_line["start"] + 0.55 * (first_line["end"] - first_line["start"])
        answer_at = learner_line["start"] - 0.10
        show_question = last and question_at <= t < answer_at
        show_answer = last and t >= answer_at
        card_time = show_question or show_answer
        three_d = draw_3d(local, p["scene"]["geometry"], 0.30 if card_time else 1.0)
        frame.paste(three_d, (0, 0), three_d)
        frame.paste(overlay, (0, 0), overlay)

        if local < 0.50:
            e = 1 - (1 - local / 0.50) ** 3
            sl = p["static"].copy()
            sl.putalpha(sl.getchannel("A").point(lambda v: int(v * e)))
            frame.paste(sl, (0, int(34 * (1 - e))), sl)
        else:
            frame.paste(p["static"], (0, 0), p["static"])

        for cue in p["captions"]:
            if cue["start"] <= t < cue["end"]:
                cap, age = cue["layer"], t - cue["start"]
                if age < 0.20:
                    e = age / 0.20
                    cap = cap.copy()
                    cap.putalpha(cap.getchannel("A").point(lambda v: int(v * e)))
                    frame.paste(cap, (0, int(16 * (1 - e))), cap)
                else:
                    frame.paste(cap, (0, 0), cap)
                break

        d = ImageDraw.Draw(frame)
        draw_keywords(d, t, reveal_times, keywords)
        if show_question:
            draw_quiz(d, {"label": "PERGUNTA", "answer": p["scene"]["quiz"]["question"]})
        elif show_answer:
            draw_quiz(d, p["scene"]["quiz"])
        d.rectangle([0, H - 7, W, H - 3], fill=(42, 44, 40))
        d.rectangle([0, H - 7, round(W * (t / TOTAL)), H - 3], fill=ACCENT)

        fade = 1.0
        if local < FADE:
            fade = local / FADE
        if p["duration"] - local < FADE:
            fade = min(fade, (p["duration"] - local) / FADE)
        if fade < 1.0:
            frame = Image.blend(Image.new("RGB", (W, H), GROUND), frame, max(fade, 0.0))
        return frame

    frame_at(3.0).save(OUT_DIR / "poster.jpg", "JPEG", quality=90, optimize=True)

    if os.environ.get("SHORTS_SMOKE"):
        for t in (3.0, 20.0, 47.0, 70.0, 78.0, 88.5):
            frame_at(t).save(f"/tmp/organic-{int(t * 10)}.png")
        wav_path.unlink(missing_ok=True)
        print("smoke frames written to /tmp/organic-*.png")
        return

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(TOTAL_FRAMES):
        proc.stdin.write(frame_at(i / FPS).tobytes())
        if i % 450 == 0:
            print(f"  frame {i}/{TOTAL_FRAMES} ({i / FPS:.0f}s)", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the Short")
    wav_path.unlink(missing_ok=True)

    vtt = ["WEBVTT", ""]
    for cue in cues:
        vtt += [f"{vtt_time(cue['start'])} --> {vtt_time(cue['end'])}",
                cue["text"], ""]
    (OUT_DIR / "legendas.vtt").write_text("\n".join(vtt), encoding="utf-8")

    TIMELINE.write_text(json.dumps({
        "duration": TOTAL, "fps": FPS, "width": W, "height": H,
        "scenes": [{
            "id": p["scene"]["id"], "phase": p["scene"]["phase"],
            "start": round(p["start"], 3), "end": round(p["end"], 3),
            "voiceStart": round(p["voice_start"], 3),
            "voiceEnd": round(p["voice_end"], 3),
            "lines": [{"voice": s["voice"], "text": s["text"],
                       "start": round(s["start"], 3), "end": round(s["end"], 3)}
                      for s in p["spans"]],
            "captions": [{"start": round(c["start"], 3),
                          "end": round(c["end"], 3), "text": c["text"]}
                         for c in p["captions"]],
        } for p in planned],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"done — {TOTAL:.1f}s, {TOTAL_FRAMES} frames, "
          f"{video_path.stat().st_size / 1024 / 1024:.1f} MB, speed={speed:.2f}")


if __name__ == "__main__":
    build()
