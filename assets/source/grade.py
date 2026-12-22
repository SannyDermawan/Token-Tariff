"""Grade rendered frames and write them as WebP for the site.

    python grade.py FRAMES_DIR ../../site/public/film

Deepens the shadows and warms the highlights a little. The backdrop is left alone, so it stays #FF0005.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def grade(im):
    a = np.asarray(im.convert("RGB"), np.float32) / 255
    lum = a @ np.array([0.30, 0.59, 0.11], np.float32)
    s = np.clip(lum, 1e-4, 1)
    curve = s ** 1.26 * (1 + 0.50 * (1 - s) * np.sqrt(s))          # darker shadows, same whites
    out = a * (curve / s)[..., None]
    grey = out.mean(-1, keepdims=True)
    out = grey + (out - grey) * 1.12
    out *= np.array([1.03, 1.0, 0.95], np.float32)
    red = np.clip((a[..., 0] - 0.62) / 0.2, 0, 1) * np.clip((0.42 - a[..., 1:].max(-1)) / 0.3, 0, 1)
    red = np.maximum(red, np.clip((a[..., 0] - 0.93) / 0.05, 0, 1))[..., None]  # backdrop, glow and highlights untouched
    out = out * (1 - red) + a * red
    return Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8))


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    dst.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.glob("*.png")):
        o = dst / f"{f.stem}.webp"
        if not o.exists() or o.stat().st_mtime < f.stat().st_mtime:
            grade(Image.open(f)).save(o, quality=82, method=5)
