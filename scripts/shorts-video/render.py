#!/usr/bin/env python3
"""Render "Wi-Fi em 90 segundos" — a vertical YouTube Short.

Everything is composed locally from the storyboard: six generated 3D stills,
six narration clips, a real rotating 3D wireframe (perspective projection),
kinetic captions, and an educational scaffold (question → one idea per beat
with an analogy → accumulating keyword trail → retrieval question + answer).

No studio, tool, model or agent name is drawn anywhere in the frames.

Usage:
  python3 -m venv .venv
  .venv/bin/pip install -r scripts/wifi-video/requirements.txt
  .venv/bin/python scripts/shorts-video/render.py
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
LEAD = 1.10                     # reveal beat before the voice
TAIL = 3.20                     # fixation beat after the voice
FADE = 0.16                     # quick dip to black on each cut
BIG_SCALE = 1.20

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
    """Top and bottom scrims keep type readable over the 3D artwork."""
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    top = np.clip((0.34 - ys) / 0.34, 0.0, 1.0) ** 1.2 * 205
    bottom = np.clip((ys - 0.58) / 0.42, 0.0, 1.0) ** 1.3 * 232
    sides = np.clip((np.abs(xs - 0.5) - 0.30) / 0.20, 0.0, 1.0) ** 1.4 * 70
    a = np.clip(np.maximum(np.broadcast_to(top, (H, W)),
                           np.broadcast_to(bottom, (H, W)))
                + sides + 18, 0, 244).astype(np.uint8)
    rgba = np.empty((H, W, 4), dtype=np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = GROUND
    rgba[..., 3] = a
    return Image.fromarray(rgba, "RGBA")


# ---------------------------------------------------------------------------
# Real 3D: geometry in world space, rotated on two axes, perspective-projected.
# ---------------------------------------------------------------------------

def geometry(mode: str, t: float):
    phase = t * 0.85
    lines, dots = [], []

    if mode == "wave":
        us = np.linspace(-1.25, 1.25, 13)
        vs = np.linspace(-1.55, 1.55, 17)
        rows = []
        for v in vs:
            rows.append([(float(u), float(v),
                          0.27 * math.sin(3.1 * u + phase) * math.cos(2.3 * v + phase * 0.7))
                         for u in us])
        lines.extend(rows)
        for i in range(len(us)):
            lines.append([row[i] for row in rows])
        dots = [row[i] for row in rows[::3] for i in range(0, len(us), 3)]

    elif mode == "packets":
        for k in range(13):
            a = 2 * math.pi * k / 13 + phase * 0.5
            cyc = (k / 13 + t * 0.11) % 1.0
            x = 1.02 * math.cos(a)
            y = -1.5 + 3.0 * cyc
            z = 0.55 * math.sin(a + phase)
            s = 0.10
            corners = [(x + dx * s, y + dy * s, z + dz * s)
                       for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)]
            edges = [(0, 1), (0, 2), (0, 4), (1, 3), (1, 5), (2, 3),
                     (2, 6), (3, 7), (4, 5), (4, 6), (5, 7), (6, 7)]
            lines.extend([[corners[i], corners[j]] for i, j in edges])
            dots.append((x, y, z))

    elif mode == "lanes":
        for k in range(11):
            y = -1.5 + 0.30 * k
            row = []
            for j in range(21):
                u = -1.5 + 3.0 * j / 20
                row.append((u, y, 0.20 * math.sin(2.4 * u + phase + k * 0.4)))
            lines.append(row)
            dots.append(row[10])

    elif mode == "nodes":
        centre = (0.0, 0.0, 0.0)
        dots = [centre]
        ring = []
        for k in range(9):
            a = 2 * math.pi * k / 9 + phase * 0.35
            p = (1.12 * math.cos(a),
                 1.12 * math.sin(a) * 0.92 + 0.18 * math.sin(phase + k),
                 0.80 * math.sin(a))
            ring.append(p)
            dots.append(p)
            lines.append([centre, p])
        lines.append(ring + [ring[0]])

    else:  # recap — three orbiting rings
        for k in range(3):
            tilt = phase * 0.45 + k * 2.1
            ring = []
            for j in range(41):
                a = 2 * math.pi * j / 40
                ring.append((0.88 * math.cos(a),
                             0.88 * math.sin(a) * math.cos(tilt),
                             0.88 * math.sin(a) * math.sin(tilt)))
            lines.append(ring)
            dots.append(ring[0])

    return lines, dots


def project(points, t, mode):
    arr = np.asarray(points, dtype=np.float64)
    ry = 0.28 + 0.20 * t + (0.25 if mode == "packets" else 0.0)
    rx = 0.44 + 0.10 * math.sin(t * 0.7)
    cy, sy, cx, sx = math.cos(ry), math.sin(ry), math.cos(rx), math.sin(rx)
    x = arr[:, 0] * cy + arr[:, 2] * sy
    z = -arr[:, 0] * sy + arr[:, 2] * cy
    y = arr[:, 1] * cx - z * sx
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
    coords, depth = project(flat, t, mode)

    glow = alpha(ACCENT, int(26 * strength))
    core = alpha(ACCENT, int(115 * strength))
    for start, count in spans:
        pts = [tuple(map(float, p)) for p in coords[start:start + count]]
        d.line(pts, fill=glow, width=8, joint="curve")
    for start, count in spans:
        pts = [tuple(map(float, p)) for p in coords[start:start + count]]
        d.line(pts, fill=core, width=2, joint="curve")

    for i in range(dot_start, len(flat)):
        r = 3.0 + max(0.0, depth[i] + 0.4) * 2.4
        r = min(8.0, r)
        x, y = coords[i]
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=alpha((228, 255, 150), int(170 * strength)))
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
    learned = sum(1 for r in reveal_times if t >= r)
    f = font(26, "SemiBold")
    widths = [d.textlength(k, font=f) + 46 for k in keywords]
    total_w = sum(widths) + 14 * (len(widths) - 1)
    x, y = (W - total_w) / 2, 1320
    for k, w in zip(keywords, widths):
        active = learned > keywords.index(k)
        d.rounded_rectangle([x, y, x + w, y + 56], radius=28,
                            outline=ACCENT if active else (58, 60, 52),
                            width=2,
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
    """Short kinetic cues: a caption should read in one glance."""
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
    for start in starts[1:]:
        first = int(start * SR)
        n = min(int(0.35 * SR), max(0, samples - first))
        if n > 0:
            q = np.arange(n, dtype=np.float32) / SR
            bed[first:first + n] += 0.030 * np.exp(-9 * q) * np.sin(2 * np.pi * 660 * q)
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

    # A too-long read is nudged faster, never cut: ninety seconds is a contract.
    speed = 1.0
    while True:
        voices = [decode_audio(AUDIO_DIR / s["audio"], speed) for s in scenes]
        lengths = [len(v) / SR for v in voices]
        used = sum(lengths) + len(scenes) * LEAD + (len(scenes) - 1) * TAIL
        if TOTAL - used >= 1.2 or speed >= 1.18:
            break
        speed = min(1.18, speed + 0.04)

    planned, cursor = [], 0.0
    for i, scene in enumerate(scenes):
        voice_len = lengths[i]
        tail = TAIL if i < len(scenes) - 1 else TOTAL - cursor - LEAD - voice_len
        duration = LEAD + voice_len + tail
        img = Image.open(SCENES_DIR / scene["image"]).convert("RGB")
        planned.append({
            "scene": scene, "index": i, "start": cursor,
            "end": cursor + duration, "duration": duration,
            "voice": voices[i], "voice_start": cursor + LEAD,
            "voice_end": cursor + LEAD + voice_len,
            "bg": cover(img, round(W * BIG_SCALE), round(H * BIG_SCALE)),
            "static": static_layer(scene, i, len(scenes)),
            "pan": 1 if i % 2 == 0 else -1,
        })
        cursor += duration
    assert abs(cursor - TOTAL) < 0.001, cursor

    # Keywords light up while their idea is being explained — scaffolding made
    # visible instead of dumping all four at once.
    reveal_times = [p["voice_start"] + 0.35 * (p["voice_end"] - p["voice_start"])
                    for p in planned[1:5]]

    cues: list[dict] = []
    for p in planned:
        chunks = split_captions(p["scene"]["narration"])
        weights = [max(len(c), 22) for c in chunks]
        total_w = sum(weights) or 1
        at, windows = p["voice_start"], []
        for chunk, weight in zip(chunks, weights):
            length = (p["voice_end"] - p["voice_start"]) * weight / total_w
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
        first = int(p["voice_start"] * SR)
        last = min(n_samples, first + len(p["voice"]))
        master[first:last] += p["voice"][: last - first]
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
        zoom = 1.0 + 0.075 * k
        big = p["bg"]
        cw, ch = W / zoom, H / zoom
        max_x, max_y = big.width - cw, big.height - ch
        fx = 0.30 + 0.40 * k if p["pan"] > 0 else 0.70 - 0.40 * k
        fy = 0.35 + 0.28 * k if p["pan"] > 0 else 0.63 - 0.28 * k
        x, y = max_x * fx, max_y * fy
        crop = big.crop((round(x), round(y), round(x + cw), round(y + ch)))
        frame = crop.resize((W, H), Image.Resampling.BILINEAR).convert("RGB")
        quiz_time = (p["index"] == len(planned) - 1 and t > p["voice_end"] + 0.20)
        # The wireframe sits under the scrim, so it stays vivid in the middle
        # band but never competes with the title or the captions.
        three_d = draw_3d(local, p["scene"]["geometry"], 0.30 if quiz_time else 1.0)
        frame.paste(three_d, (0, 0), three_d)
        frame.paste(overlay, (0, 0), overlay)
        frame.paste(p["static"], (0, 0), p["static"])

        for cue in p["captions"]:
            if cue["start"] <= t < cue["end"]:
                cap = cue["layer"]
                age = t - cue["start"]
                if age < 0.14:
                    cap = cap.copy()
                    cap.putalpha(cap.getchannel("A").point(
                        lambda v: int(v * (age / 0.14))))
                frame.paste(cap, (0, 0), cap)
                break

        d = ImageDraw.Draw(frame)
        draw_keywords(d, t, reveal_times, keywords)
        if quiz_time:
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

    frame_at(2.4).save(OUT_DIR / "poster.jpg", "JPEG", quality=90, optimize=True)

    # Preview mode: a handful of stills, no encode. Useful before committing to
    # the full 2700-frame render.
    if os.environ.get("SHORTS_SMOKE"):
        for t in (2.4, 20.0, 47.0, 70.0, 88.5):
            frame_at(t).save(f"/tmp/short-{int(t * 10)}.png")
        wav_path.unlink(missing_ok=True)
        print("smoke frames written to /tmp/short-*.png")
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
            "captions": [{"start": round(c["start"], 3),
                          "end": round(c["end"], 3), "text": c["text"]}
                         for c in p["captions"]],
        } for p in planned],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"done — {TOTAL:.1f}s, {TOTAL_FRAMES} frames, "
          f"{video_path.stat().st_size / 1024 / 1024:.1f} MB, speed={speed:.2f}")


if __name__ == "__main__":
    build()
