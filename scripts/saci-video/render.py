#!/usr/bin/env python3
'''Render 'A história do Saci' — 90s paper-cutout vertical film.

Layered cardstock stills, cut-paper leaves with offset shadows, paper grain,
12 fps stop-motion jitter, gentle parallax camera push, kinetic captions and
an accumulating concept trail. One storyteller voice. No studio, tool, model
or agent name appears in any frame.

Usage:
  .venv/bin/python scripts/saci-video/render.py
  SACI_SMOKE=1 .venv/bin/python scripts/saci-video/render.py  # stills only
'''

from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
STORYBOARD = ROOT / 'src' / 'saci' / 'storyboard.json'
TIMELINE = ROOT / 'src' / 'saci' / 'timeline.json'
SCENES_DIR = ROOT / 'public' / 'saci' / 'scenes'
AUDIO_DIR = ROOT / 'content' / 'saci' / 'audio'
FONT_PATH = ROOT / 'public' / 'wifi' / 'Inter.ttf'
OUT_DIR = ROOT / 'public' / 'saci'
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

W, H, FPS = 1080, 1920, 30
SR = 48000
TOTAL = 90.0
TOTAL_FRAMES = int(TOTAL * FPS)
LEAD = 0.55
GAP = 0.22
TAIL = 1.10
FADE = 0.12
BIG_SCALE = 1.18

BG = (20, 16, 24)
CREAM = (243, 231, 207)
RED = (216, 69, 47)
OCHRE = (224, 166, 59)
GREEN = (53, 92, 69)
INK = (28, 24, 30)
DIM = (122, 112, 104)

_FONT_CACHE: dict[tuple[int, str], ImageFont.FreeTypeFont] = {}


def font(size: int, weight: str = 'Regular') -> ImageFont.FreeTypeFont:
    key = (size, weight)
    if key not in _FONT_CACHE:
        f = ImageFont.truetype(str(FONT_PATH), size)
        try:
            f.set_variation_by_name(weight.encode('ascii'))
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
    lines, current = [], ''
    for word in text.split():
        trial = f'{current} {word}'.strip()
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
    top = np.clip((0.34 - ys) / 0.34, 0.0, 1.0) ** 1.2 * 190
    bottom = np.clip((ys - 0.58) / 0.42, 0.0, 1.0) ** 1.3 * 215
    sides = np.clip((np.abs(xs - 0.5) - 0.30) / 0.20, 0.0, 1.0) ** 1.4 * 52
    a = np.clip(np.maximum(np.broadcast_to(top, (H, W)),
                           np.broadcast_to(bottom, (H, W))) + sides + 14,
                0, 225).astype(np.uint8)
    rgba = np.empty((H, W, 4), dtype=np.uint8)
    rgba[..., :3] = BG
    rgba[..., 3] = a
    return Image.fromarray(rgba, 'RGBA')


OVERLAY = make_overlay()
_noise = np.random.default_rng(3).integers(0, 255, (H, W), dtype=np.uint8)
GRAIN = Image.fromarray(_noise, 'L').convert('RGBA')
GRAIN.putalpha(10)


def paper_layer(t: float, mode: str, strength: float = 1.0) -> Image.Image:
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    tq = round(t * 12) / 12  # stop-motion: 12 distinct poses per second
    palettes = {
        'whirl': [RED, OCHRE, CREAM, GREEN],
        'forest': [GREEN, OCHRE, CREAM],
        'roda': [RED, OCHRE, INK],
        'cap': [RED, CREAM, OCHRE],
        'letters': [CREAM, OCHRE, GREEN],
        'festival': [RED, OCHRE, CREAM, GREEN],
    }
    colors = palettes.get(mode, palettes['whirl'])
    rng = np.random.default_rng(7)
    main_a = int(230 * strength)
    shadow_a = int(90 * strength)
    edge_a = int(100 * strength)
    star_a = int(180 * strength)
    for i in range(18):
        bx = float(rng.uniform(-100, W + 100))
        by = float(rng.uniform(-100, H + 100))
        x = bx + 42 * math.sin(tq * 0.6 + i)
        y = (by + tq * 18 * (i % 3 + 1)) % (H + 200) - 100
        ang = tq * 0.5 + i
        size = 16 + (i % 5) * 7
        pts = []
        for j in range(5):
            a = ang + 2 * math.pi * j / 5
            rr = size * (1.0 if j % 2 == 0 else 0.55)
            pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
        shadow_pts = [(px + 7, py + 9) for px, py in pts]
        color = colors[i % len(colors)]
        d.polygon(shadow_pts, fill=(8, 6, 10, shadow_a))
        d.polygon(pts, fill=alpha(color, main_a))
        d.line(pts + [pts[0]], fill=alpha(CREAM, edge_a), width=2, joint='curve')
        if i % 4 == 0:
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=alpha(OCHRE, star_a))
    return layer


def static_layer(scene: dict, index: int, total: int) -> Image.Image:
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    phase = scene['phase']
    title = scene['title']
    analogy = scene['analogy']
    fact = scene.get('fact', '')
    f_step = font(24, 'SemiBold')
    label = f'CAMADA {index + 1:02d} / {total:02d}  ·  {phase}'
    draw_tracked(d, (W - tracked_width(d, label, f_step, 2.2)) / 2, 178,
                 label, f_step, alpha(RED), 2.2)
    d.rectangle([120, 248, 960, 251], fill=alpha((80, 66, 58)))
    d.rectangle([120, 248, 120 + 840 * (index + 1) / total, 251], fill=alpha(RED))

    f_title = font(78, 'Bold')
    y = 388
    for ln in wrap(d, title.upper(), f_title, 880, 2):
        d.text(((W - d.textlength(ln, font=f_title)) / 2, y), ln,
               font=f_title, fill=alpha(CREAM))
        y += 92

    f_an = font(36, 'Medium')
    y = 690
    for ln in wrap(d, analogy, f_an, 880, 2):
        d.text(((W - d.textlength(ln, font=f_an)) / 2, y), ln,
               font=f_an, fill=alpha(CREAM))
        y += 48

    if fact:
        f_fact = font(27, 'Medium')
        fw = d.textlength(fact, font=f_fact) + 44
        left = (W - fw) / 2
        d.rounded_rectangle([left, 812, left + fw, 868], radius=28,
                            outline=alpha(RED, 160), width=1,
                            fill=alpha(INK, 210))
        d.text((left + 22, 824), fact, font=f_fact, fill=alpha(CREAM))
    return layer


def caption_layer(text: str) -> Image.Image:
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lines, f = [], font(46, 'Medium')
    for size in (46, 42, 38, 34):
        f = font(size, 'Medium')
        lines = wrap(d, text, f, 880, 4)
        if len(lines) <= 2:
            break
    lines = lines[:2]
    line_h = f.size + 14
    box_h = len(lines) * line_h + 38
    width = max(d.textlength(ln, font=f) for ln in lines) + 62
    left, top = (W - width) / 2, H - 230 - box_h
    d.rounded_rectangle([left, top, left + width, top + box_h], radius=16,
                        fill=(6, 7, 8, 226))
    y = top + 17
    for ln in lines:
        d.text(((W - d.textlength(ln, font=f)) / 2, y), ln, font=f,
               fill=alpha(CREAM))
        y += line_h
    return layer


def draw_keywords(d, t, reveal_times, keywords):
    f = font(23, 'SemiBold')
    widths = [d.textlength(k, font=f) + 44 for k in keywords]
    total_w = sum(widths) + 12 * (len(widths) - 1)
    x, y = (W - total_w) / 2, 1320
    for i, (k, w) in enumerate(zip(keywords, widths)):
        active = t >= reveal_times[i]
        d.rounded_rectangle([x + 4, y + 5, x + w + 4, y + 61], radius=28,
                            fill=(12, 10, 14))
        d.rounded_rectangle([x, y, x + w, y + 56], radius=28,
                            outline=RED if active else (80, 70, 60), width=2,
                            fill=(36, 28, 30) if active else (28, 24, 28))
        d.text((x + 22, y + 12), k, font=f, fill=CREAM if active else DIM)
        x += w + 12


def draw_quiz(d, quiz):
    d.rounded_rectangle([110, 1010, 970, 1240], radius=26,
                        fill=INK, outline=RED, width=3)
    f_lab = font(27, 'Bold')
    label = quiz['label']
    answer = quiz['answer']
    d.text(((W - d.textlength(label, font=f_lab)) / 2, 1052), label,
           font=f_lab, fill=RED)
    f_ans = font(42, 'Medium')
    y = 1110
    for ln in wrap(d, answer, f_ans, 800, 2):
        d.text(((W - d.textlength(ln, font=f_ans)) / 2, y), ln,
               font=f_ans, fill=CREAM)
        y += 56


def split_captions(text: str, max_chars: int = 42) -> list[str]:
    chunks: list[str] = []
    marked = text.replace('? ', '?|').replace('! ', '!|').replace('. ', '.|')
    for sentence in marked.split('|'):
        parts, rest = [], sentence.strip()
        while len(rest) > max_chars:
            candidates = [rest.rfind(mark, 0, max_chars + 10)
                          for mark in ('; ', ': ', ', ')]
            best = max((c for c in candidates if c >= max_chars * 0.40), default=-1)
            cut = best + 2 if best >= 0 else rest.rfind(' ', 0, max_chars)
            if cut < 12:
                cut = max_chars
            parts.append(rest[:cut].strip())
            rest = rest[cut:].strip()
        if rest:
            parts.append(rest)
        if len(parts) > 1 and len(parts[-1]) < 14:
            merged = f'{parts[-2]} {parts[-1]}'
            if len(merged) <= max_chars + 18:
                parts[-2:] = [merged]
        chunks.extend(parts)
    return chunks


def decode_audio(path: Path, speed: float = 1.0) -> np.ndarray:
    cmd = [FFMPEG, '-v', 'error', '-i', str(path)]
    if speed != 1.0:
        cmd += ['-filter:a', f'atempo={speed:.4f}']
    cmd += ['-f', 'f32le', '-ac', '1', '-ar', str(SR), '-']
    raw = subprocess.run(cmd, check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, dtype='<f4').copy()


def ambient_bed(samples: int, starts: list[float]) -> np.ndarray:
    t = np.arange(samples, dtype=np.float32) / SR
    bed = np.zeros(samples, dtype=np.float32)
    for i, f in enumerate((55.0, 82.41, 110.0, 164.81, 220.0)):
        lfo = 0.55 + 0.45 * np.sin(2 * np.pi * (0.043 + i * 0.011) * t + i)
        bed += (0.40 / (i + 1)) * lfo * np.sin(2 * np.pi * f * t + i * 0.6)
    bed *= 0.028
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
        air = np.convolve(noise, kernel, mode='same')
        env = np.sin(np.pi * q / 0.40) ** 2 * np.exp(-2.5 * q)
        bed[first:first + n] += 0.018 * air * env
        ping = 0.020 * np.exp(-9 * q) * np.sin(2 * np.pi * 392.0 * q)
        bed[first:first + n] += ping
    return bed


def vtt_time(s: float) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{sec:02d}.{ms:03d}'


def build() -> None:
    story = json.loads(STORYBOARD.read_text(encoding='utf-8'))
    scenes = story['scenes']
    keywords = story['keywords']
    files = [AUDIO_DIR / line['audio'] for scene in scenes for line in scene['lines']]
    line_counts = [len(scene['lines']) for scene in scenes]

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
            line = scene['lines'][j]
            d = lengths[vi + j]
            spans.append({'voice': line['voice'], 'text': line['text'],
                          'start': at, 'end': at + d, 'audio': voices[vi + j]})
            at += d + GAP
        img = Image.open(SCENES_DIR / scene['image']).convert('RGB')
        planned.append({
            'scene': scene, 'index': i, 'start': cursor,
            'end': cursor + duration, 'duration': duration,
            'spans': spans, 'voice_start': spans[0]['start'],
            'voice_end': spans[-1]['end'],
            'bg': cover(img, round(W * BIG_SCALE), round(H * BIG_SCALE)),
            'static': static_layer(scene, i, len(scenes)),
            'pan': 1 if i % 2 == 0 else -1,
        })
        vi += n
        cursor += duration
    assert abs(cursor - TOTAL) < 0.001, cursor

    reveal_times = [p['spans'][0]['start'] +
                    0.35 * (p['spans'][0]['end'] - p['spans'][0]['start'])
                    for p in planned[1:]]

    cues: list[dict] = []
    for p in planned:
        windows = []
        for span in p['spans']:
            chunks = split_captions(span['text'])
            weights = [max(len(c), 22) for c in chunks]
            total_w = sum(weights) or 1
            at = span['start']
            for chunk, weight in zip(chunks, weights):
                length = (span['end'] - span['start']) * weight / total_w
                window = {'start': at, 'end': at + length,
                          'layer': caption_layer(chunk), 'text': chunk}
                windows.append(window)
                cues.append({'start': at, 'end': at + length, 'text': chunk,
                             'scene': p['scene']['id']})
                at += length
        p['captions'] = windows

    n_samples = round(TOTAL * SR)
    master = np.zeros(n_samples, dtype=np.float32)
    for p in planned:
        for span in p['spans']:
            first = int(span['start'] * SR)
            last = min(n_samples, first + len(span['audio']))
            master[first:last] += span['audio'][:last - first]
    master += ambient_bed(n_samples, [p['start'] for p in planned])
    peak = float(np.max(np.abs(master))) or 1.0
    if peak > 0.94:
        master *= 0.94 / peak
    stereo = np.repeat(np.clip(master, -1, 1)[:, None], 2, axis=1)
    pcm = (stereo * 32767.0).astype('<i2')

    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
        wav_path = Path(tmp.name)
    with wave.open(str(wav_path), 'wb') as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SR)
        wav.writeframes(pcm.tobytes())

    video_path = OUT_DIR / 'saci-90s.mp4'
    cmd = [FFMPEG, '-y', '-v', 'error',
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
           '-r', str(FPS), '-i', '-', '-i', str(wav_path),
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21',
           '-pix_fmt', 'yuv420p', '-profile:v', 'high',
           '-c:a', 'aac', '-b:a', '160k', '-ar', '48000',
           '-movflags', '+faststart', str(video_path)]

    def frame_at(t: float) -> Image.Image:
        p = planned[min(len(planned) - 1,
                        next((i for i, q in enumerate(planned) if t < q['end']),
                             len(planned) - 1))]
        local = min(max(t - p['start'], 0.0), p['duration'] - 1 / FPS)
        k = min(max(local / p['duration'], 0.0), 1.0)
        zoom = 1.0 + 0.045 * k + 0.075 * math.exp(-local / 0.22)
        big = p['bg']
        cw, ch = W / zoom, H / zoom
        max_x, max_y = big.width - cw, big.height - ch
        fx = 0.30 + 0.40 * k if p['pan'] > 0 else 0.70 - 0.40 * k
        fy = 0.35 + 0.28 * k if p['pan'] > 0 else 0.63 - 0.28 * k
        x, y = max_x * fx, max_y * fy
        crop = big.crop((round(x), round(y), round(x + cw), round(y + ch)))
        frame = crop.resize((W, H), Image.Resampling.BILINEAR).convert('RGB')

        tq = round(t * 12) / 12
        mode = p['scene']['geometry']
        last = p['index'] == len(planned) - 1
        first = p['spans'][0]
        second = p['spans'][1] if len(p['spans']) > 1 else first
        question_at = first['start'] + 0.55 * (first['end'] - first['start'])
        answer_at = second['start'] - 0.10
        show_question = last and question_at <= t < answer_at
        show_answer = last and t >= answer_at
        card_time = show_question or show_answer
        cutouts = paper_layer(tq, mode, 0.45 if card_time else 1.0)
        frame.paste(cutouts, (0, 0), cutouts)
        frame.paste(OVERLAY, (0, 0), OVERLAY)
        frame.paste(GRAIN, (0, 0), GRAIN)

        if local < 0.50:
            e = 1 - (1 - local / 0.50) ** 3
            sl = p['static'].copy()
            sl.putalpha(sl.getchannel('A').point(lambda v: int(v * e)))
            frame.paste(sl, (0, int(30 * (1 - e))), sl)
        else:
            frame.paste(p['static'], (0, 0), p['static'])

        for cue in p['captions']:
            if cue['start'] <= t < cue['end']:
                cap, age = cue['layer'], t - cue['start']
                if age < 0.20:
                    e = age / 0.20
                    cap = cap.copy()
                    cap.putalpha(cap.getchannel('A').point(lambda v: int(v * e)))
                    frame.paste(cap, (0, int(14 * (1 - e))), cap)
                else:
                    frame.paste(cap, (0, 0), cap)
                break

        d = ImageDraw.Draw(frame)
        draw_keywords(d, t, reveal_times, keywords)
        if show_question:
            quiz = p['scene']['quiz']
            draw_quiz(d, {'label': 'PERGUNTA', 'answer': quiz['question']})
        elif show_answer:
            draw_quiz(d, p['scene']['quiz'])
        d.rectangle([0, H - 7, W, H - 3], fill=(70, 58, 50))
        d.rectangle([0, H - 7, round(W * (t / TOTAL)), H - 3], fill=RED)

        fade = 1.0
        if local < FADE:
            fade = local / FADE
        if p['duration'] - local < FADE:
            fade = min(fade, (p['duration'] - local) / FADE)
        if fade < 1.0:
            frame = Image.blend(Image.new('RGB', (W, H), BG), frame, max(fade, 0.0))
        return frame

    frame_at(3.0).save(OUT_DIR / 'poster.jpg', 'JPEG', quality=90, optimize=True)

    if os.environ.get('SACI_SMOKE'):
        for t in (3.0, 20.0, 40.0, 60.0, 74.0, 78.0, 88.5):
            frame_at(t).save(f'/tmp/saci-{int(t * 10)}.png')
        wav_path.unlink(missing_ok=True)
        print('smoke frames written to /tmp/saci-*.png')
        return

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(TOTAL_FRAMES):
        proc.stdin.write(frame_at(i / FPS).tobytes())
        if i % 450 == 0:
            print(f'  frame {i}/{TOTAL_FRAMES} ({i / FPS:.0f}s)', flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError('ffmpeg failed while encoding the Saci short')
    wav_path.unlink(missing_ok=True)

    vtt = ['WEBVTT', '']
    for cue in cues:
        a = vtt_time(cue['start'])
        b = vtt_time(cue['end'])
        vtt += [f'{a} --> {b}', cue['text'], '']
    (OUT_DIR / 'legendas.vtt').write_text(chr(10).join(vtt), encoding='utf-8')

    data = {
        'duration': TOTAL, 'fps': FPS, 'width': W, 'height': H,
        'scenes': [{
            'id': p['scene']['id'], 'phase': p['scene']['phase'],
            'start': round(p['start'], 3), 'end': round(p['end'], 3),
            'voiceStart': round(p['voice_start'], 3),
            'voiceEnd': round(p['voice_end'], 3),
            'lines': [{'voice': s['voice'], 'text': s['text'],
                       'start': round(s['start'], 3), 'end': round(s['end'], 3)}
                      for s in p['spans']],
            'captions': [{'start': round(c['start'], 3),
                          'end': round(c['end'], 3), 'text': c['text']}
                         for c in p['captions']],
        } for p in planned],
    }
    TIMELINE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    print(f'done — {TOTAL:.1f}s, {TOTAL_FRAMES} frames, '
          f'{video_path.stat().st_size / 1024 / 1024:.1f} MB, speed={speed:.2f}')


if __name__ == '__main__':
    build()
