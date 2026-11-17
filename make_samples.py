#!/usr/bin/env python3
"""
Creates a "Sample Media" folder of original, computer-generated photos, videos and
documents to try in Lumen File Explorer. Everything is drawn from code - no stock
or copyrighted material.

Run:   python make_samples.py
Needs: pillow, numpy, opencv-python
"""

import os
import math
import random

import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Sample Media")
W, H = 1600, 1000
random.seed(7)
np.random.seed(7)


def vgrad(top, bottom, w=W, h=H):
    """Vertical gradient as a float32 HxWx3 array (RGB 0-255)."""
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    return np.broadcast_to(np.array(top, np.float32) * (1 - t) + np.array(bottom, np.float32) * t, (h, w, 3)).copy()


def to_img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def glow(img, radius):
    return Image.blend(img, img.filter(ImageFilter.GaussianBlur(radius)), 0.5)


def font(size):
    try:
        return ImageFont.truetype("segoeuib.ttf", size)
    except OSError:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()


# ----------------------------------------------------------------- photos --
def aurora_night():
    a = vgrad((6, 10, 30), (18, 30, 60))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for k, col in enumerate(((60, 255, 170), (120, 120, 255), (200, 90, 255))):
        center = 300 + 80 * k + 90 * np.sin(xx / 260 + k * 1.7) + 40 * np.sin(xx / 90 + k)
        band = np.exp(-((yy - center) / (70 + 30 * k)) ** 2)
        streaks = 0.6 + 0.4 * np.sin(xx / 7 + k * 3) ** 2
        a += band[..., None] * streaks[..., None] * np.array(col, np.float32) * 0.75
    img = to_img(a)
    d = ImageDraw.Draw(img)
    for _ in range(450):
        x, y, r = random.randrange(W), random.randrange(int(H * 0.7)), random.choice((1, 1, 1, 2))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255))
    pts = [(0, H)] + [(x, int(H * 0.78 - 120 * abs(math.sin(x / 210)) - 50 * math.sin(x / 63)))
                      for x in range(0, W + 20, 20)] + [(W, H)]
    d.polygon(pts, fill=(5, 6, 16))
    return glow(img, 6)


def sunset_hills():
    a = vgrad((255, 120, 80), (90, 40, 130))
    img = to_img(a)
    sun = Image.new("RGB", (W, H))
    ImageDraw.Draw(sun).ellipse((W / 2 - 170, 330, W / 2 + 170, 670), fill=(255, 230, 140))
    img = Image.composite(sun, img, sun.convert("L").point(lambda v: 255 if v else 0))
    img = glow(img, 30)
    d = ImageDraw.Draw(img)
    for k, col in enumerate(((150, 60, 120), (105, 40, 105), (70, 25, 85), (40, 15, 60))):
        base = H * (0.58 + 0.1 * k)
        pts = [(0, H)] + [(x, int(base - 60 * math.sin(x / (180 + 40 * k) + k * 2)
                                  - 25 * math.sin(x / 70 + k))) for x in range(0, W + 10, 10)] + [(W, H)]
        d.polygon(pts, fill=col)
    return img


def ocean_waves():
    a = vgrad((10, 40, 90), (0, 120, 160))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for k in range(14):
        y0 = 120 + k * 65
        crest = y0 + 22 * np.sin(xx / (80 + 9 * k) + k) + 10 * np.sin(xx / 31 + k * 2)
        a += (np.exp(-((yy - crest) / 6) ** 2) * (90 - k * 3))[..., None] * np.array((0.6, 0.9, 1.0), np.float32)
    return to_img(a)


def neon_grid():
    a = vgrad((20, 0, 50), (255, 60, 150), h=H // 2)
    img = Image.new("RGB", (W, H), (12, 0, 30))
    img.paste(to_img(a), (0, 0))
    d = ImageDraw.Draw(img)
    cx, cy, r = W / 2, H / 2, 230
    d.ellipse((cx - r, cy - r - 120, cx + r, cy + r - 120), fill=(255, 200, 70))
    for i in range(6):                                   # sun stripes
        y = cy - 140 + i * 36
        sky = tuple(int(v) for v in a[min(int(y), H // 2 - 1), 0])
        d.rectangle((cx - r, y, cx + r, y + 6 + i * 3), fill=sky)
    d.rectangle((0, H / 2, W, H), fill=(12, 0, 30))
    for i in range(-20, 21):                             # perspective lines
        d.line((cx + i * 20, H / 2, cx + i * 260, H), fill=(255, 40, 200), width=2)
    for j in range(1, 16):
        y = H / 2 + (j / 15) ** 2.2 * H / 2
        d.line((0, y, W, y), fill=(255, 40, 200), width=2)
    return glow(img, 8)


def bokeh_lights():
    img = Image.fromarray(vgrad((15, 10, 35), (35, 15, 40)).astype(np.uint8))
    layer = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(layer)
    palette = [(255, 180, 80), (255, 90, 140), (120, 200, 255), (180, 120, 255), (255, 240, 170)]
    for _ in range(90):
        x, y, r = random.randrange(W), random.randrange(H), random.randint(20, 95)
        c = random.choice(palette)
        f = random.uniform(0.25, 0.8)
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(v * f) for v in c))
    layer = layer.filter(ImageFilter.GaussianBlur(9))
    return Image.fromarray(np.clip(np.asarray(img, np.int16) + np.asarray(layer, np.int16), 0, 255).astype(np.uint8))


def mosaic():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    pal = [(124, 92, 255), (34, 211, 238), (61, 220, 151), (168, 85, 247), (255, 95, 109), (255, 195, 113)]
    s = 100
    for gy in range(0, H, s):
        for gx in range(0, W, s):
            a, b = random.sample(pal, 2)
            shade = 0.55 + 0.45 * (gx / W)
            a = tuple(int(v * shade) for v in a)
            b = tuple(int(v * shade) for v in b)
            if random.random() < 0.5:
                d.polygon([(gx, gy), (gx + s, gy), (gx, gy + s)], fill=a)
                d.polygon([(gx + s, gy), (gx + s, gy + s), (gx, gy + s)], fill=b)
            else:
                d.polygon([(gx, gy), (gx + s, gy), (gx + s, gy + s)], fill=a)
                d.polygon([(gx, gy), (gx + s, gy + s), (gx, gy + s)], fill=b)
    return img


def spinner_gif(path):
    frames = []
    for f in range(36):
        im = Image.new("RGB", (360, 360), (13, 14, 28))
        d = ImageDraw.Draw(im)
        for k in range(5):
            r = 40 + k * 28
            start = f * 10 * (1 + k * 0.4) + k * 40
            col = [(124, 92, 255), (34, 211, 238), (61, 220, 151), (168, 85, 247), (255, 95, 109)][k]
            d.arc((180 - r, 180 - r, 180 + r, 180 + r), start, start + 220, fill=col, width=12)
        frames.append(im)
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=40, loop=0)


# ----------------------------------------------------------------- videos --
VW, VH, FPS, SECS = 1280, 720, 30, 8


def writer(path):
    for fourcc in ("avc1", "mp4v"):                      # H.264 if available, else MPEG-4
        w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*fourcc), FPS, (VW, VH))
        if w.isOpened():
            return w
        w.release()
    raise RuntimeError("OpenCV could not open a video writer")


def video_aurora(path):
    w = writer(path)
    yy, xx = np.mgrid[0:VH, 0:VW].astype(np.float32)
    stops = np.array([(255, 92, 124), (238, 211, 34), (151, 220, 61), (247, 85, 168)], np.float32)  # BGR
    for f in range(FPS * SECS):
        t = f / FPS
        v = (np.sin(xx / 180 + t * 1.3) + np.sin(yy / 140 - t * 0.9) + np.sin((xx + yy) / 260 + t * 0.6)) / 6 + 0.5
        v = (v + t * 0.05) % 1.0 * 4
        i = v.astype(np.int32) % 4
        frac = (v - np.floor(v))[..., None]
        frame = stops[i] * (1 - frac) + stops[(i + 1) % 4] * frac
        w.write(frame.astype(np.uint8))
    w.release()


def video_orbs(path):
    w = writer(path)
    cols = [(255, 92, 124), (238, 211, 34), (151, 220, 61), (247, 85, 168), (109, 95, 255), (113, 195, 255)]
    orbs = [[random.uniform(80, VW - 80), random.uniform(80, VH - 80), random.uniform(-9, 9),
             random.uniform(-7, 7), random.randint(22, 46), cols[i % len(cols)]] for i in range(14)]
    trail = np.zeros((VH, VW, 3), np.float32)
    for _ in range(FPS * SECS):
        trail *= 0.86
        layer = np.zeros((VH, VW, 3), np.uint8)
        for o in orbs:
            o[0] += o[2]
            o[1] += o[3]
            o[3] += 0.25                                  # gravity
            if not o[4] < o[0] < VW - o[4]:
                o[2] *= -1
                o[0] = min(max(o[0], o[4]), VW - o[4])
            if o[1] > VH - o[4]:
                o[3] *= -0.92
                o[1] = VH - o[4]
            cv2.circle(layer, (int(o[0]), int(o[1])), o[4], o[5], -1, cv2.LINE_AA)
        trail = np.maximum(trail, layer.astype(np.float32))
        frame = trail + cv2.GaussianBlur(trail, (0, 0), 18) * 0.8
        frame[..., :] += (28, 14, 13)
        w.write(np.clip(frame, 0, 255).astype(np.uint8))
    w.release()


def video_starfield(path):
    w = writer(path)
    n = 700
    xs, ys = np.random.uniform(-1, 1, n), np.random.uniform(-1, 1, n)
    zs = np.random.uniform(0.05, 1, n)
    for f in range(FPS * SECS):
        frame = np.zeros((VH, VW, 3), np.uint8)
        frame[:] = (30, 12, 14)
        pz = zs.copy()
        zs -= 0.012
        reset = zs <= 0.02
        zs[reset] = 1.0
        xs[reset], ys[reset] = np.random.uniform(-1, 1, reset.sum()), np.random.uniform(-1, 1, reset.sum())
        for x, y, z, z0 in zip(xs, ys, zs, pz):
            sx, sy = int(VW / 2 + x / z * VW * 0.3), int(VH / 2 + y / z * VH * 0.3)
            px, py = int(VW / 2 + x / z0 * VW * 0.3), int(VH / 2 + y / z0 * VH * 0.3)
            b = int(255 * (1 - z))
            hue = (f + int(x * 100)) % 180
            col = cv2.cvtColor(np.uint8([[[hue, 120, max(b, 40)]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()
            cv2.line(frame, (px, py), (sx, sy), col, 2, cv2.LINE_AA)
        w.write(frame)
    w.release()


# ------------------------------------------------------------------ music --
SR = 44100                                                # samples per second


def mtof(m):
    """MIDI note number -> frequency in Hz (69 = A4 = 440 Hz)."""
    return 440.0 * 2 ** ((m - 69) / 12)


def tone(freq, dur, kind="soft", vol=0.3, decay=3.0):
    t = np.arange(int(SR * dur)) / SR
    if kind == "square":
        w = np.sign(np.sin(2 * np.pi * freq * t)) * 0.5
    else:                                                 # warm tone: sine plus soft overtones
        w = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(4 * np.pi * freq * t) + 0.12 * np.sin(6 * np.pi * freq * t)
    env = np.minimum(1, t / 0.01) * np.exp(-t * decay)
    return w * env * vol


def mix(buf, sound, at):
    i = int(at * SR)
    j = min(len(buf), i + len(sound))
    buf[i:j] += sound[:j - i]


def write_wav(path, data):
    import wave
    data = data / max(1e-9, np.abs(data).max()) * 0.8
    pcm = (data * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def music_calm_piano(path, secs=24):
    buf = np.zeros(SR * secs)
    chords = [(60, 64, 67), (57, 60, 64), (53, 57, 60), (55, 59, 62)]      # C, Am, F, G
    step, t = 0.375, 0.0
    while t < secs - 2:
        chord = chords[int(t // 3) % 4]
        for k, n in enumerate((chord[0] - 12,) + chord + (chord[1] + 12,)):
            if t + k * step >= secs - 2:
                break
            mix(buf, tone(mtof(n), 2.2, vol=0.22, decay=2.2), t + k * step * 0.5)
        mix(buf, tone(mtof(chord[0] - 24), 3.0, vol=0.25, decay=1.2), t)
        t += 3.0
    write_wav(path, buf)


def music_arcade(path, secs=20):
    buf = np.zeros(SR * secs)
    melody = [72, 76, 79, 76, 74, 77, 81, 77, 72, 76, 79, 84, 83, 79, 76, 74]
    bass = [48, 48, 53, 55]
    beat = 0.2
    for i in range(int((secs - 1) / beat)):
        mix(buf, tone(mtof(melody[i % 16]), beat * 0.9, "square", vol=0.12, decay=6), i * beat)
        if i % 4 == 0:
            mix(buf, tone(mtof(bass[(i // 16) % 4]), beat * 3.5, "square", vol=0.10, decay=2), i * beat)
    write_wav(path, buf)


def music_ocean(path, secs=24):
    n = SR * secs
    t = np.arange(n) / SR
    noise = np.random.randn(n)
    k = 400
    soft = np.convolve(noise, np.ones(k) / k, mode="same")                  # smooth noise = surf
    waves = 0.55 + 0.45 * np.sin(2 * np.pi * t / 6.0 - np.pi / 2)            # a wave every 6 s
    pad = sum(np.sin(2 * np.pi * mtof(m) * t) for m in (57, 64, 69, 72)) * 0.04
    fade = np.minimum(1, t / 2) * np.minimum(1, (secs - t) / 2)
    write_wav(path, (soft * 6 * waves + pad) * fade)


# -------------------------------------------------------------- documents --
def pdf_doc(path):
    pages = []
    for n, (title, body) in enumerate((
            ("Lumen Sample Document", "This PDF was generated for testing the file explorer.\n"
                                      "Use the .pdf filter chip to find it, then press Open."),
            ("Page 2", "Sample content only - no real data."))):
        im = Image.new("RGB", (1240, 1754), "white")
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 1240, 180), fill=(124, 92, 255))
        d.text((80, 60), title, fill="white", font=font(56))
        d.multiline_text((80, 260), body, fill=(40, 40, 60), font=font(34), spacing=18)
        d.text((80, 1660), f"Page {n + 1}", fill=(140, 140, 160), font=font(26))
        pages.append(im)
    pages[0].save(path, save_all=True, append_images=pages[1:])


def main():
    for sub in ("Photos", "Videos", "Music", "Documents"):
        os.makedirs(os.path.join(OUT, sub), exist_ok=True)

    def todo(*parts):                                     # skip files that already exist
        p = os.path.join(OUT, *parts)
        if os.path.exists(p):
            print("exists  ", parts[-1])
            return None
        return p

    photos = [("aurora_night.jpg", aurora_night), ("sunset_hills.jpg", sunset_hills),
              ("ocean_waves.png", ocean_waves), ("neon_grid.png", neon_grid),
              ("bokeh_lights.jpg", bokeh_lights), ("mosaic_tiles.png", mosaic)]
    for name, fn in photos:
        p = todo("Photos", name)
        if p:
            fn().save(p, quality=92) if name.endswith(".jpg") else fn().save(p)
            print("photo   ", name)
    p = todo("Photos", "spinning_rings.gif")
    if p:
        spinner_gif(p)
        print("gif      spinning_rings.gif")
    for name, fn in (("aurora_flow.mp4", video_aurora), ("bouncing_orbs.mp4", video_orbs),
                     ("starfield.mp4", video_starfield)):
        p = todo("Videos", name)
        if p:
            fn(p)
            print("video   ", name)
    for name, fn in (("calm_piano.wav", music_calm_piano), ("arcade_tune.wav", music_arcade),
                     ("ocean_ambience.wav", music_ocean)):
        p = todo("Music", name)
        if p:
            fn(p)
            print("music   ", name)
    p = todo("Documents", "sample_document.pdf")
    if p:
        pdf_doc(p)
        print("doc      sample_document.pdf")
    p = todo("Documents", "notes.txt")
    if p:
        with open(p, "w", encoding="utf-8") as f:
            f.write("Lumen File Explorer - sample notes\n\nTry searching for  .mp4  or  aurora\n"
                    "Tick 'Search subfolders' to search inside Photos, Videos, Music and Documents.\n")
        print("doc      notes.txt")
    p = todo("Documents", "hello.py")
    if p:
        with open(p, "w", encoding="utf-8") as f:
            f.write('def greet(name):\n    # say hello\n    return f"Hello, {name}!"\n\n\n'
                    'if __name__ == "__main__":\n    print(greet("Lumen"))\n')
        print("doc      hello.py")
    print("Done ->", OUT)


if __name__ == "__main__":
    main()
