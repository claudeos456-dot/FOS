#!/usr/bin/env python3
"""Build the default 'Dune' wallpaper from docs/design-mockup.jpeg.

The mockup has the dock baked into its bottom strip; we cut that strip off,
mirror the clean pixels above it to refill the gap, blur the seam and upscale.
"""
import sys
import numpy as np
from PIL import Image, ImageFilter

SRC = sys.argv[1] if len(sys.argv) > 1 else "docs/design-mockup.jpeg"
DST = sys.argv[2] if len(sys.argv) > 2 else \
    "config/includes.chroot/usr/share/backgrounds/fos/dune.jpg"
CLEAN_BOTTOM = 680          # last row that is free of dock / dock shadow

im = Image.open(SRC).convert("RGB")
w, h = im.size
clean = im.crop((0, 0, w, CLEAN_BOTTOM))
gap = h - CLEAN_BOTTOM
mirror = clean.crop((0, CLEAN_BOTTOM - gap, w, CLEAN_BOTTOM)).transpose(Image.FLIP_TOP_BOTTOM)
out = Image.new("RGB", (w, h))
out.paste(clean, (0, 0))
out.paste(mirror, (0, CLEAN_BOTTOM))
# soften only the seam area
band = out.crop((0, CLEAN_BOTTOM - 30, w, h)).filter(ImageFilter.GaussianBlur(7))
out.paste(band, (0, CLEAN_BOTTOM - 30))
out = out.resize((1920, 1080), Image.LANCZOS)
# light dither noise so the long gradients do not band on 8-bit panels
a = np.asarray(out).astype(np.float32)
a += np.random.default_rng(7).normal(0, 0.7, a.shape)
Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(DST, quality=90, optimize=True)
print("wrote", DST)
