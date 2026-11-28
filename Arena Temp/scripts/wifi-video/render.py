#!/usr/bin/env python3
"""Render "Como o Wi-Fi foi inventado" from src/wifi/storyboard.json.

The storyboard is the single source of truth: one image, one narration clip and
one prompt per chapter. This script only composes what is already in the repo —
it does not call any generation service. Outputs:

  public/wifi/como-o-wifi-foi-inventado.mp4   H.264 + AAC, 1280x720 @ 24 fps
  public/wifi/poster.jpg                       player poster / share card
  public/wifi/legendas.vtt                     reusable caption file
  src/wifi/timeline.json                       chapter in/out points for the UI

Usage:
  python3 -m venv .venv
  .venv/bin/pip install -r scripts/wifi-video/requirements.txt
  .venv/bin/python scripts/wifi-video/render.py

ffmpeg comes from the imageio-ffmpeg wheel, so nothing has to be installed
system-wide. The look mirrors the studio: #0a0a0b ground, #d1fe17 accent, Inter.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
STORYBOARD = ROOT / "src" / "wifi" / "storyboard.json"
TIMELINE = ROOT / "src" / "wifi" / "timeline.json"
SCENES_DIR = ROOT / "public" / "wifi" / "scenes"
AUDIO_DIR = ROOT / "content" / "wifi" / "audio"
FONT_PATH = ROOT / "public" / "wifi" / "Inter.ttf"
OUT_DIR = ROOT / "public" / "wifi"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

W, H, FPS = 1280, 720, 24
SR = 48000
GROUND = (10, 10, 11)
ACCENT = (209, 254, 23)  # #d1fe17
WHITE = (245, 246, 242)
GREY = (163, 168, 160)
DIM = (118, 122, 116)

LEAD_IN = 0.80          # silence before the voice starts
LEAD_OUT = 1.00         # breathing room after the voice ends
INTRO_EXTRA = 1.00
OUTRO_EXTRA = 2.80
FADE = 0.30             # dip to black on each cut
BIG_SCALE = 1.26        # headroom for the Ken Burns pan/zoom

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


def draw_tracked(draw: ImageDraw.ImageDraw, x: float, y: float, text: str,
                 fnt: ImageFont.FreeTypeFont, fill, spacing: float = 2.0) -> float:
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + spacing
    return x - spacing


def tracked_width(draw: ImageDraw.ImageDraw, text: str,
                  fnt: ImageFont.FreeTypeFont, spacing: float = 2.0) -> float:
    return sum(draw.textlength(ch, font=fnt) + spacing for ch in text) - spacing


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont,
         max_width: float, max_lines: int = 3) -> list[str]:
    lines: list[str] = []
    current = ""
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


def alpha(color, a: int = 255):
    return (*color, a)


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    src = img.width / img.height
    dst = w / h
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
    """Darkens the left column (type) and the lower third (captions)."""
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    left = np.clip(1.0 - xs / 0.82, 0.0, 1.0) ** 1.35 * 218.0
    bottom = np.clip((ys - 0.52) / 0.48, 0.0, 1.0) ** 1.4 * 226.0
    vign = ((xs - 0.72) ** 2 + (ys - 0.5) ** 2) * 26.0
    a = np.clip(np.maximum(np.broadcast_to(left, (H, W)),
                           np.broadcast_to(bottom, (H, W))) + vign + 16.0,
                0, 242).astype(np.uint8)
    rgba = np.empty((H, W, 4), dtype=np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = GROUND
    rgba[..., 3] = a
    return Image.fromarray(rgba, "RGBA")


def static_layer(scene: dict, index: int, total: int) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    d.rectangle([56, 49, 67, 60], fill=alpha(ACCENT))
    f_tag = font(15, "SemiBold")
    draw_tracked(d, 82, 45, "OPENHIGGSFIELD AI", f_tag, alpha((222, 226, 218)), 2.1)

    f_tiny = font(14, "Medium")
    right = "DOCUMENTÁRIO · PT-BR"
    draw_tracked(d, W - 56 - tracked_width(d, right, f_tiny, 1.7), 47,
                 right, f_tiny, alpha(DIM), 1.7)

    year = scene["year"]
    f_year = font(78 if len(year) > 5 else 94, "Bold")
    d.text((52, 128), year, font=f_year, fill=alpha(ACCENT))
    rule_y = d.textbbox((52, 128), year, font=f_year)[3] + 20
    d.rectangle([56, rule_y, 148, rule_y + 3], fill=alpha(ACCENT))

    f_title = font(50 if index == 0 else 45, "Bold")
    ty = rule_y + 32
    for line in wrap(d, scene["title"].upper(), f_title, 770, 3):
        d.text((52, ty), line, font=f_title, fill=alpha(WHITE))
        ty += f_title.size + 9

    d.text((56, ty + 14), scene["kicker"], font=font(23), fill=alpha((190, 194, 186)))

    fact = scene.get("fact", "")
    if fact:
        f_fact = font(17, "Medium")
        tw = d.textlength(fact, font=f_fact)
        box = [56, ty + 62, 56 + tw + 36, ty + 100]
        d.rounded_rectangle(box, radius=19, outline=alpha(ACCENT, 130), width=1)
        d.text((74, ty + 70), fact, font=f_fact, fill=alpha(ACCENT))

    f_foot = font(17, "Medium")
    d.text((56, H - 44), f"{index + 1:02d} / {total:02d}", font=f_foot, fill=alpha(GREY))
    tail = "OPEN SOURCE AI STUDIO"
    draw_tracked(d, W - 56 - tracked_width(d, tail, f_foot, 1.6), H - 44,
                 tail, f_foot, alpha(DIM), 1.6)
    return layer


def caption_layer(text: str) -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    # Shrink rather than truncate: a cue must never lose words.
    lines: list[str] = []
    f = font(34, "Medium")
    for size in (34, 31, 28, 26):
        f = font(size, "Medium")
        lines = wrap(d, text, f, W - 260, 4)
        if len(lines) <= 2:
            break
    lines = lines[:2]
    line_h = f.size + 12
    box_h = len(lines) * line_h + 34
    width = max(d.textlength(line, font=f) for line in lines) + 58
    left = (W - width) / 2
    top = H - 74 - box_h
    d.rounded_rectangle([left, top, left + width, top + box_h], radius=12,
                        fill=(6, 7, 8, 214))
    y = top + 15
    for line in lines:
        d.text(((W - d.textlength(line, font=f)) / 2, y), line, font=f, fill=alpha(WHITE))
        y += line_h
    return layer


def outro_layer() -> Image.Image:
    """A fully opaque end card — the chapter typography must not ghost through."""
    layer = Image.new("RGBA", (W, H), (*GROUND, 255))
    d = ImageDraw.Draw(layer)
    d.rectangle([W / 2 - 34, 246, W / 2 + 34, 249], fill=alpha(ACCENT))
    f_tag = font(16, "SemiBold")
    tag = "OPENHIGGSFIELD AI · DOCUMENTÁRIO"
    draw_tracked(d, (W - tracked_width(d, tag, f_tag, 2.4)) / 2, 278,
                 tag, f_tag, alpha(DIM), 2.4)
    f_title = font(52, "Bold")
    title = "NENHUM INVENTOR SOZINHO"
    d.text(((W - d.textlength(title, font=f_title)) / 2, 320), title,
           font=f_title, fill=alpha(WHITE))
    f_sub = font(22)
    for text, y in [("Um filme feito no estúdio aberto", 408),
                    ("Roteiro, transcrição e fontes em /wifi", 444)]:
        d.text(((W - d.textlength(text, font=f_sub)) / 2, y), text,
               font=f_sub, fill=alpha(GREY))
    return layer


def split_captions(text: str, max_chars: int = 112) -> list[str]:
    """Sentence-first chunks, then clause boundaries, so a cue never starts in
    the middle of a thought. A short tail is folded back into the chunk before
    it instead of flashing a two-word subtitle for a second."""
    chunks: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        parts: list[str] = []
        rest = sentence.strip()
        while len(rest) > max_chars:
            candidates = [rest.rfind(mark, 0, max_chars + 18)
                          for mark in ("; ", ": ", ", ", " — ")]
            best = max((c for c in candidates if c >= max_chars * 0.45), default=-1)
            if best >= 0:
                cut = best + (2 if rest[best:best + 2] in ("; ", ": ", ", ") else 4)
            else:
                cut = rest.rfind(" ", 0, max_chars)
                if cut < 20:
                    cut = max_chars
            parts.append(rest[:cut].strip())
            rest = rest[cut:].strip()
        if rest:
            parts.append(rest)
        if len(parts) > 1 and len(parts[-1]) < 34:
            merged = f"{parts[-2]} {parts[-1]}"
            if len(merged) <= 132:
                parts[-2:] = [merged]
        chunks.extend(parts)
    return chunks


def decode_audio(path: Path) -> np.ndarray:
    raw = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(path), "-f", "f32le",
         "-ac", "1", "-ar", str(SR), "-"],
        check=True, stdout=subprocess.PIPE,
    ).stdout
    return np.frombuffer(raw, dtype="<f4").copy()


def ambient_bed(samples: int, starts: list[float]) -> np.ndarray:
    """A very quiet low drone plus a soft ping on each cut. No music library."""
    t = np.arange(samples, dtype=np.float32) / SR
    bed = np.zeros(samples, dtype=np.float32)
    for i, f in enumerate((55.0, 82.41, 110.0, 164.81)):
        lfo = 0.55 + 0.45 * np.sin(2 * np.pi * (0.021 + i * 0.007) * t + i)
        bed += (0.45 / (i + 1)) * lfo * np.sin(2 * np.pi * f * t + i * 0.6)
    bed *= 0.038
    fade_in = np.clip(t / 3.0, 0.0, 1.0)
    fade_out = np.clip((samples / SR - t) / 4.0, 0.0, 1.0)
    bed *= fade_in * fade_out

    for start in starts[1:]:
        first = int(start * SR)
        n = min(int(0.55 * SR), max(0, samples - first))
        if n <= 0:
            continue
        ping_t = np.arange(n, dtype=np.float32) / SR
        ping = 0.026 * np.exp(-7.0 * ping_t) * np.sin(2 * np.pi * 523.25 * ping_t)
        bed[first:first + n] += ping
    return bed.astype(np.float32)


def vtt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def build() -> None:
    story = json.loads(STORYBOARD.read_text(encoding="utf-8"))
    scenes = story["scenes"]
    overlay = make_overlay()
    outro = outro_layer()

    planned: list[dict] = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        voice = decode_audio(AUDIO_DIR / scene["audio"])
        voice_len = len(voice) / SR
        lead = LEAD_IN + (INTRO_EXTRA if i == 0 else 0.0)
        tail = LEAD_OUT + (OUTRO_EXTRA if i == len(scenes) - 1 else 0.0)
        duration = lead + voice_len + tail
        voice_start = cursor + lead
        img = Image.open(SCENES_DIR / scene["image"]).convert("RGB")
        planned.append({
            "scene": scene,
            "index": i,
            "start": cursor,
            "end": cursor + duration,
            "duration": duration,
            "voice": voice,
            "voice_start": voice_start,
            "voice_end": voice_start + voice_len,
            "bg": cover(img, round(W * BIG_SCALE), round(H * BIG_SCALE)),
            "static": static_layer(scene, i, len(scenes)),
            "pan": 1 if i % 2 == 0 else -1,
        })
        cursor += duration

    total = cursor
    total_frames = math.ceil(total * FPS)
    exact_duration = total_frames / FPS

    # Captions are split so each cue fits two lines, then spread over the voice.
    caption_cues: list[dict] = []
    for p in planned:
        chunks = split_captions(p["scene"]["narration"])
        weights = [max(len(chunk), 38) for chunk in chunks]
        total_weight = sum(weights) or 1
        at = p["voice_start"]
        windows = []
        for chunk, weight in zip(chunks, weights):
            length = (p["voice_end"] - p["voice_start"]) * weight / total_weight
            start, end = at, at + length
            windows.append({
                "start": start,
                "end": end,
                "layer": caption_layer(chunk),
                "text": chunk,
            })
            caption_cues.append({
                "start": start,
                "end": end,
                "text": chunk,
                "scene": p["scene"]["id"],
            })
            at = end
        p["captions"] = windows

    # Master audio: narration placed at its scene offset, quiet bed underneath.
    n_samples = round(exact_duration * SR)
    master = np.zeros(n_samples, dtype=np.float32)
    for p in planned:
        first = int(p["voice_start"] * SR)
        last = min(n_samples, first + len(p["voice"]))
        master[first:last] += p["voice"][: last - first]
    master += ambient_bed(n_samples, [p["start"] for p in planned])
    peak = float(np.max(np.abs(master))) or 1.0
    if peak > 0.94:
        master *= 0.94 / peak
    stereo = np.repeat(np.clip(master, -1.0, 1.0)[:, None], 2, axis=1)
    pcm = (stereo * 32767.0).astype("<i2")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = Path(tmp.name)
    with wave.open(str(wav_path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SR)
        wav.writeframes(pcm.tobytes())

    video_path = OUT_DIR / "como-o-wifi-foi-inventado.mp4"
    cmd = [
        FFMPEG, "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-",
        "-i", str(wav_path),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.0",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-movflags", "+faststart", str(video_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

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
        fx = 0.28 + 0.44 * k if p["pan"] > 0 else 0.72 - 0.44 * k
        fy = 0.34 + 0.30 * k if p["pan"] > 0 else 0.66 - 0.30 * k
        x, y = max_x * fx, max_y * fy
        crop = big.crop((round(x), round(y), round(x + cw), round(y + ch)))
        frame = crop.resize((W, H), Image.Resampling.BILINEAR).convert("RGB")
        frame.paste(overlay, (0, 0), overlay)
        show_outro = p["index"] == len(planned) - 1 and t > p["voice_end"] + 0.35
        if show_outro:
            frame.paste(outro, (0, 0), outro)
        else:
            frame.paste(p["static"], (0, 0), p["static"])
            for cue in p["captions"]:
                if cue["start"] <= t < cue["end"]:
                    frame.paste(cue["layer"], (0, 0), cue["layer"])
                    break
        fade = 1.0
        if local < FADE:
            fade = local / FADE
        if p["duration"] - local < FADE:
            fade = min(fade, (p["duration"] - local) / FADE)
        if fade < 1.0:
            frame = Image.blend(Image.new("RGB", (W, H), GROUND), frame, max(fade, 0.0))
        d = ImageDraw.Draw(frame)
        d.rectangle([0, H - 4, W, H - 2], fill=(40, 42, 40))
        d.rectangle([0, H - 4, round(W * (t / exact_duration)), H - 2], fill=ACCENT)
        return frame

    # Poster first: the opening frame is also the share/thumbnail asset.
    frame_at(1.35).save(OUT_DIR / "poster.jpg", "JPEG", quality=90, optimize=True)

    for i in range(total_frames):
        proc.stdin.write(frame_at(i / FPS).tobytes())
        if i % 480 == 0:
            print(f"  frame {i}/{total_frames} ({i / FPS:.0f}s)", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the video")
    wav_path.unlink(missing_ok=True)

    vtt = ["WEBVTT", ""]
    for cue in caption_cues:
        vtt += [f"{vtt_time(cue['start'])} --> {vtt_time(cue['end'])}",
                cue["text"], ""]
    (OUT_DIR / "legendas.vtt").write_text("\n".join(vtt), encoding="utf-8")

    TIMELINE.write_text(json.dumps({
        "duration": round(exact_duration, 3),
        "fps": FPS,
        "width": W,
        "height": H,
        "scenes": [{
            "id": p["scene"]["id"],
            "start": round(p["start"], 3),
            "end": round(p["end"], 3),
            "voiceStart": round(p["voice_start"], 3),
            "voiceEnd": round(p["voice_end"], 3),
            "captions": [{"start": round(c["start"], 3),
                          "end": round(c["end"], 3),
                          "text": c["text"]} for c in p["captions"]],
        } for p in planned],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"done — {exact_duration:.1f}s, {total_frames} frames, "
          f"{video_path.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    build()
