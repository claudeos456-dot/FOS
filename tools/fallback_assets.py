#!/usr/bin/env python3
"""Create the binary images that are missing from the repo (dune wallpaper, installer art).

Only fills gaps: if config/.../dune.jpg or welcome.png already exist (e.g. you uploaded the
originals), they are left untouched.  Needs only Pillow.  Run from repo root after gen_assets.py.
"""
import math, os, shutil
from PIL import Image, ImageDraw, ImageFilter

BG = "config/includes.chroot/usr/share/backgrounds/fos/dune.jpg"
CAL = "config/includes.chroot/usr/share/calamares/branding/fos"


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make_dunes(w=1920, h=1080):
    im = Image.new("RGB", (w, h))
    px = ImageDraw.Draw(im)
    top, mid, low = (176, 205, 235), (232, 238, 244), (246, 232, 214)
    for y in range(h):                                   # pastel sky
        t = y / (h * 0.62)
        px.line([(0, y), (w, y)], fill=lerp(top, mid, t) if t < 1 else lerp(mid, low, min(1, t - 1)))
    layers = [  # (base y, amplitude, wavelength, phase, colour)
        (0.58, 0.05, 1.10, 0.3, (214, 224, 240)),
        (0.64, 0.07, 0.90, 1.7, (226, 220, 236)),
        (0.74, 0.08, 1.30, 2.9, (240, 226, 208)),
        (0.88, 0.07, 1.00, 4.4, (196, 214, 232)),
    ]
    for base, amp, wl, ph, col in layers:
        pts = [(0, h)]
        for x in range(0, w + 8, 8):
            u = x / w * 2 * math.pi / wl
            y = h * base - h * amp * (math.sin(u + ph) * 0.7 + math.sin(2.3 * u + ph * 1.3) * 0.3)
            pts.append((x, y))
        pts.append((w, h))
        layer = Image.new("L", (w, h), 0)
        ImageDraw.Draw(layer).polygon(pts, fill=255)
        layer = layer.filter(ImageFilter.GaussianBlur(3))
        shade = Image.new("RGB", (w, h))
        sp = ImageDraw.Draw(shade)
        for y in range(h):
            sp.line([(0, y), (w, y)], fill=lerp(col, tuple(max(0, c - 22) for c in col), y / h))
        im.paste(shade, (0, 0), layer)
    return im.filter(ImageFilter.GaussianBlur(1.2))


if not os.path.exists(BG):
    os.makedirs(os.path.dirname(BG), exist_ok=True)
    make_dunes().save(BG, quality=90, optimize=True)
    print("generated fallback wallpaper", BG)

os.makedirs(CAL, exist_ok=True)
if not os.path.exists(f"{CAL}/welcome.png"):
    Image.open(BG).convert("RGB").resize((800, 450), Image.LANCZOS).save(f"{CAL}/welcome.png")
    print("generated welcome.png")
if not os.path.exists(f"{CAL}/logo.png") and os.path.exists("branding/logo-128.png"):
    shutil.copy("branding/logo-128.png", f"{CAL}/logo.png")
    print("generated calamares logo.png")
