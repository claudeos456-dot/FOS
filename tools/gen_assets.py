#!/usr/bin/env python3
"""Generate Feather OS logo + icon set (SVG) and PNG logos.  Run from repo root."""
import math, os
from PIL import Image, ImageDraw

ICONS = "config/includes.chroot/usr/share/icons/hicolor/scalable/apps"
UI = "config/includes.chroot/usr/share/fos/ui"
BRAND = "branding"
for d in (ICONS, UI, BRAND):
    os.makedirs(d, exist_ok=True)

def w(path, text):
    with open(path, "w") as f:
        f.write(text)

def sq(gid, c1, c2, extra=""):
    return (f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>{extra}</defs>'
            f'<rect x="8" y="8" width="240" height="240" rx="56" fill="url(#{gid})"/>')

def svg(body, size=256):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">{body}</svg>\n'

# ---------- logo: the Feather OS feather (traced from tools/feather.json) on a dune-coloured squircle ----------
import json
FJ = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "feather.json")))
VB = " ".join(str(v) for v in FJ["viewbox"])
FPATH = (f'<g transform="translate(0 1024) scale(0.1 -0.1)"><path fill="{FJ["color"]}" d="{FJ["d"]}"/></g>')

def feather_svg(size, inner=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{VB}" width="{size}" height="{size}">{FPATH}</svg>\n')

def tile_svg(size=512):
    pad = size * 0.17
    box = size - 2 * pad
    fx, fy, fw, fh = FJ["viewbox"]
    k = box / fw
    tx, ty = pad - fx * k, pad - fy * k
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">'
            f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e3eefb"/>'
            f'<stop offset="0.6" stop-color="#f1ecf6"/><stop offset="1" stop-color="#f8e3cc"/></linearGradient></defs>'
            f'<rect width="{size}" height="{size}" rx="{size*0.226:.0f}" fill="url(#g)"/>'
            f'<g transform="translate({tx:.2f} {ty:.2f}) scale({k:.5f})">{FPATH}</g></svg>\n')

w(f"{ICONS}/feather-os.svg", tile_svg(512))
w(f"{BRAND}/logo.svg", tile_svg(512))
w(f"{BRAND}/feather.svg", feather_svg(512))

def png_logo(size):
    S = 4; N = size*S
    grad = Image.new("RGBA", (N, N))
    gp = grad.load()
    c0, c1, c2 = (227,238,251), (241,236,246), (248,227,204)
    for y in range(N):
        for x in range(N):
            t = (x+y)/(2*N)
            a, b = (c0, c1) if t < .6 else (c1, c2)
            u = t/.6 if t < .6 else (t-.6)/.4
            gp[x, y] = tuple(int(a[i]+(b[i]-a[i])*u) for i in range(3)) + (255,)
    mask = Image.new("L", (N, N), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, N-1, N-1), int(N*0.226), fill=255)
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    im.paste(grad, (0, 0), mask)
    here = os.path.dirname(os.path.abspath(__file__))
    f = Image.open(os.path.join(here, "feather.png")).convert("RGBA")
    fs = int(N * 0.66)
    f = f.resize((fs, fs), Image.LANCZOS)
    im.alpha_composite(f, ((N-fs)//2, (N-fs)//2))
    return im.resize((size, size), Image.LANCZOS)

for s in (512, 128, 64):
    png_logo(s).save(f"{BRAND}/logo-{s}.png")


# ---------- small UI glyphs (24x24, dark slate) ----------
def glyph(name, body):
    w(f"{UI}/{name}.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" '
      'stroke="#3a404a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + body + '</svg>\n')
w(f"{UI}/ring.svg", feather_svg(64))  # start button = feather logo
WIFI = '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.7 16a5 5 0 0 1 6.6 0"/><circle cx="12" cy="19.3" r="1" fill="#3a404a"/>'
glyph("wifi", WIFI)
glyph("wifi-off", '<g opacity=".4">' + WIFI + '</g><path d="M4 4L20 20" stroke="#3a404a"/>')
glyph("ethernet", '<rect x="4" y="5" width="16" height="10" rx="2"/><path d="M8 15v3M12 15v3M16 15v3M8 9v2M12 9v2M16 9v2"/>')
SPK = '<path d="M4 9.5h3.5L12 5.5v13L7.5 14.5H4z" fill="#3a404a"/>'
glyph("volume", SPK + '<path d="M15.5 9a4.5 4.5 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>')
glyph("volume-muted", SPK + '<path d="M16 9.5l5 5M21 9.5l-5 5"/>')
glyph("controls", '<path d="M3 8h18M3 16h18"/><circle cx="15" cy="8" r="2.6" fill="#f4f7fb"/><circle cx="9" cy="16" r="2.6" fill="#f4f7fb"/>')
print("assets written")
import shutil
CAL = "config/includes.chroot/usr/share/calamares/branding/fos"
if os.path.isdir(CAL):
    shutil.copy(f"{BRAND}/logo-128.png", f"{CAL}/logo.png")
