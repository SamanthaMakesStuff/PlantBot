"""What they see of their canvas: a smaller copy, optionally zoomed into one region and with a light labelled grid
so they can map what they see back to canvas units. The grid is only ever on this view, never on the drawing.
Also a plain-words summary of the canvas for a brain that can't see pictures."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

LOOK_SIDE = 768


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def look(canvas, image: Image.Image, region=None, grid: bool = False) -> Image.Image:
    """region: [x0, y0, x1, y1] in canvas units."""
    uw, uh = canvas.w / canvas.scale, canvas.h / canvas.scale
    x0, y0, x1, y1 = 0.0, 0.0, uw, uh
    if region:
        x0, y0 = max(0.0, min(region[0], region[2])), max(0.0, min(region[1], region[3]))
        x1, y1 = min(uw, max(region[0], region[2])), min(uh, max(region[1], region[3]))
        if x1 - x0 < 20 or y1 - y0 < 20:
            x0, y0, x1, y1 = 0.0, 0.0, uw, uh
    s = canvas.scale
    crop = image.crop((int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s)))
    k = LOOK_SIDE / max(crop.size)
    view = crop.resize((max(1, int(crop.width * k)), max(1, int(crop.height * k))), Image.LANCZOS).convert("RGBA")
    if grid:
        over = Image.new("RGBA", view.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        span = max(x1 - x0, y1 - y0)
        step = 100 if span > 500 else 50 if span > 200 else 20
        f = _font(12)
        px = view.width / (x1 - x0)
        for gx in range(int(np.ceil(x0 / step) * step), int(x1) + 1, step):
            X = (gx - x0) * px
            d.line([(X, 0), (X, view.height)], fill=(40, 90, 200, 70), width=1)
            d.text((X + 2, 2), str(gx), fill=(40, 90, 200, 200), font=f)
        for gy in range(int(np.ceil(y0 / step) * step), int(y1) + 1, step):
            Y = (gy - y0) * px
            d.line([(0, Y), (view.width, Y)], fill=(40, 90, 200, 70), width=1)
            d.text((2, Y + 2), str(gy), fill=(40, 90, 200, 200), font=f)
        view = Image.alpha_composite(view, over)
    return view.convert("RGB")


AREAS = ("top left", "top", "top right", "left", "middle", "right", "bottom left", "bottom", "bottom right")


def summary(canvas) -> dict:
    """Where the marks are and how dark, in words and canvas units: for blind mode, and for their records."""
    cov = canvas.cov
    h, w = cov.shape
    cells = []
    for r in range(3):
        for c in range(3):
            part = cov[r * h // 3:(r + 1) * h // 3, c * w // 3:(c + 1) * w // 3]
            cells.append(float(part.mean()))
    marked = np.argwhere(cov > 0.05)
    s = canvas.scale
    box = None
    if len(marked):
        (ya, xa), (yb, xb) = marked.min(axis=0), marked.max(axis=0)
        box = [round(xa / s), round(ya / s), round(xb / s), round(yb / s)]

    def word(v):
        return "bare" if v < 0.01 else "light" if v < 0.08 else "mid-toned" if v < 0.25 else "dark" if v < 0.5 else "very dark"
    return {"strokes": canvas.count, "covered": round(float(cov.mean()), 3), "box": box,
            "areas": {a: word(v) for a, v in zip(AREAS, cells)},
            "darkest": AREAS[int(np.argmax(cells))], "lightest": AREAS[int(np.argmin(cells))]}


def summary_words(sm: dict) -> str:
    if not sm["box"]:
        return f"The canvas is still bare ({sm['strokes']} strokes so far)."
    b = sm["box"]
    return (f"{sm['strokes']} strokes. Marks reach from x {b[0]} to {b[2]} and y {b[1]} to {b[3]}. By area: "
            + "; ".join(f"{a} {v}" for a, v in sm["areas"].items())
            + f". Darkest: {sm['darkest']}. Lightest: {sm['lightest']}.")
