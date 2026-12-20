"""Workshop references, made by code (nothing downloaded), and the objective comparison of an attempt with its
reference. The comparison looks only at heavily shrunk and blurred greyscale versions, so the kind of mark, line
quality and texture never count: only where things are, their proportion and the light and dark. It reports in
plain words and never gives a single score to chase."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

SIDE = 768
EXERCISES = ("control", "form", "placement", "texture", "observation", "own", "grades", "ink", "brush",
             "watercolour", "smudge", "colour", "contour", "gesture", "stippling", "massing",
             "anatomy", "venation", "shapes", "leaflight", "greens", "leafpaint", "sprig", "varieties")


def _img(a: np.ndarray) -> Image.Image:
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "L").convert("RGB")


def _rgb(a: np.ndarray) -> Image.Image:
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "RGB")


def _hsv(h, s, v):
    """Hue 0..1, saturation, value -> RGB, for the colour references."""
    i = int(h * 6) % 6
    f = h * 6 - int(h * 6)
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    return [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i]


def _grid():
    y, x = np.mgrid[0:SIDE, 0:SIDE].astype(np.float32)
    return x / SIDE * 1000, y / SIDE * 1000


def _shade_sphere(img, x, y, cx, cy, r, light):
    dx, dy = (x - cx) / r, (y - cy) / r
    inside = dx * dx + dy * dy <= 1
    dz = np.sqrt(np.clip(1 - dx * dx - dy * dy, 0, 1))
    lam = np.clip(dx * light[0] + dy * light[1] + dz * light[2], 0, 1)
    img[inside] = (0.18 + 0.75 * lam)[inside]


def reference(name: str) -> Image.Image | None:
    x, y = _grid()
    light = np.array([-0.5, -0.6, 0.62])
    light /= np.linalg.norm(light)
    if name == "control":
        img = np.ones((SIDE, SIDE), np.float32) * 0.96
        for i in range(7):  # a tone ramp in seven steps
            img[(y > 80) & (y < 200) & (x > 70 + i * 125) & (x < 180 + i * 125)] = 0.92 - i * 0.13
        img[(np.abs(y - 300) < 2.5) & (x > 80) & (x < 920)] = 0.15  # a straight line
        img[(np.abs(y - (430 + 60 * np.sin(x / 90))) < 2.5) & (x > 80) & (x < 920)] = 0.15  # a curve
        for k in range(30):  # a light-to-heavy ramp along a line
            img[(np.abs(y - 540) < 1 + k * 0.25) & (x > 80 + k * 28) & (x < 108 + k * 28)] = 0.15
        hatch = (np.abs(((x + y) % 26) - 13) < 1.5)
        cross = hatch | (np.abs(((x - y) % 26) - 13) < 1.5)
        img[(y > 640) & (y < 900) & (x > 100) & (x < 450) & hatch] = 0.2
        img[(y > 640) & (y < 900) & (x > 550) & (x < 900) & cross] = 0.2
        return _img(img)
    if name == "form":
        img = np.ones((SIDE, SIDE), np.float32) * 0.9
        _shade_sphere(img, x, y, 200, 500, 140, light)
        # a cube: three faces
        top = (y > 330) & (y < 400) & (x > 400 + (400 - y) * 0) & (x < 620)
        img[(y > 400) & (y < 640) & (x > 390) & (x < 560)] = 0.62
        img[(y > 400) & (y < 640) & (x >= 560) & (x < 640) & (y > 400 + (x - 560) * -0.9 + 0)] = 0.38
        img[top & (x > 390 + (400 - y) * 1.1) & (x < 560 + (400 - y) * 1.1)] = 0.85
        # a cylinder
        cyl = (x > 720) & (x < 900) & (y > 360) & (y < 640)
        t = (x - 810) / 90
        img[cyl] = (0.25 + 0.6 * np.clip(-t * 0.6 + 0.55, 0, 1))[cyl]
        img[((x - 810) / 90) ** 2 + ((y - 360) / 30) ** 2 <= 1] = 0.88
        return _img(img)
    if name == "placement":
        img = np.ones((SIDE, SIDE), np.float32) * 0.95
        img[(x > 150) & (x < 520) & (y > 200) & (y < 520)] = 0.55
        img[((x - 600) ** 2 + (y - 520) ** 2) < 200 ** 2] = 0.3
        img[(y > 600) & (y < 880) & (np.abs(x - 300) < (y - 600) * 0.6)] = 0.7
        return _img(img)
    if name == "observation":
        img = np.ones((SIDE, SIDE), np.float32) * 0.82
        img[y > 600] = 0.68  # a table
        for cx, rx in ((300, 150), (690, 110)):
            img[((x - cx - 60) / rx) ** 2 + ((y - 690) / 30) ** 2 <= 1] = 0.45  # cast shadows
        _shade_sphere(img, x, y, 300, 560, 120, light)
        cup = (x > 600) & (x < 760) & (y > 380) & (y < 680)
        t = (x - 680) / 80
        img[cup] = (0.3 + 0.55 * np.clip(-t * 0.6 + 0.5, 0, 1))[cup]
        img[(x > 420) & (x < 560) & (y > 520) & (y < 680)] = 0.5
        img[(x > 420) & (x < 560) & (y > 490) & (y <= 520)] = 0.75
        return _img(img)
    if name == "grades":  # a tone ramp from light to dark, and one shaded sphere
        img = np.ones((SIDE, SIDE), np.float32) * 0.97
        for i in range(9):
            img[(y > 90) & (y < 260) & (x > 60 + i * 100) & (x < 150 + i * 100)] = 0.93 - i * 0.095
        _shade_sphere(img, x, y, 500, 630, 220, light)
        return _img(img)
    if name == "ink":  # a line swelling from thin to thick and back, hatching, and dots
        img = np.ones((SIDE, SIDE), np.float32) * 0.97
        cy = 220 + 50 * np.sin(x / 120)
        width = 2 + 14 * np.sin(np.clip((x - 80) / 840, 0, 1) * np.pi)
        img[(np.abs(y - cy) < width / 2) & (x > 80) & (x < 920)] = 0.08
        img[(y > 420) & (y < 860) & (x > 80) & (x < 440) & (np.abs(((x - 0.4 * y) % 22) - 11) < 1.6)] = 0.1
        rng = np.random.default_rng(1)
        for px, py in rng.random((900, 2)) * [360, 440] + [540, 420]:
            dens = (px - 540) / 360  # dots get denser to the right
            if rng.random() < 0.25 + 0.75 * dens:
                img[(x - px) ** 2 + (y - py) ** 2 < 16] = 0.1
        return _img(img)
    if name == "smudge":  # a smooth gradient band and a soft sphere, the kind of tone blending makes
        img = np.ones((SIDE, SIDE), np.float32) * 0.96
        band = (y > 100) & (y < 280) & (x > 80) & (x < 920)
        img[band] = (0.95 - 0.75 * (x - 80) / 840)[band]
        _shade_sphere(img, x, y, 500, 620, 210, light)
        return _img(img)
    if name in ("brush", "watercolour"):
        img = np.ones((SIDE, SIDE, 3), np.float32) * 0.98
        if name == "brush":  # broad opaque bands, a light colour laid over a dark one
            for i, (top, col) in enumerate(((140, (0.2, 0.35, 0.6)), (320, (0.75, 0.3, 0.2)), (500, (0.25, 0.5, 0.3)))):
                img[(y > top) & (y < top + 130) & (x > 80) & (x < 920)] = col
            img[(y > 180) & (y < 560) & (x > 600) & (x < 700)] = (0.95, 0.85, 0.4)
            return _rgb(img)
        img[(y > 90) & (y < 270) & (x > 80) & (x < 440)] = (0.55, 0.7, 0.88)  # a flat wash
        band = (y > 90) & (y < 270) & (x > 540) & (x < 920)  # a graded wash
        t = ((x - 540) / 380)[band][:, None]
        img[band] = (1 - t) * np.array([0.98, 0.98, 0.98]) + t * np.array([0.35, 0.5, 0.75])
        for cx, cy, col in ((380, 600, (0.95, 0.8, 0.35)), (600, 600, (0.45, 0.6, 0.9))):  # two glazes overlapping
            inside = (x - cx) ** 2 + (y - cy) ** 2 < 190 ** 2
            img[inside] *= np.array(col)
        return _rgb(img)
    if name == "colour":  # a ring of twelve hues, and one hue from light to dark
        img = np.ones((SIDE, SIDE, 3), np.float32) * 0.97
        ang = (np.arctan2(y - 420, x - 500) / (2 * np.pi)) % 1.0
        dist = np.hypot(x - 500, y - 420)
        ring = (dist > 200) & (dist < 330)
        hue = np.floor(ang * 12) / 12
        for k in range(12):
            img[ring & (hue == k / 12)] = _hsv(k / 12, 0.75, 0.9)
        for i in range(7):
            img[(y > 820) & (y < 940) & (x > 80 + i * 125) & (x < 190 + i * 125)] = _hsv(0.58, 0.7, 0.95 - i * 0.12)
        return _rgb(img)
    leaf = _leaf_refs(name, x, y)
    if leaf is not None:
        return leaf
    return None  # texture, own and the ways of working: no reference


# ---------------------------------------------------------------- leaves (references for the leaf workshop)
# These are teaching references, made by code like the spheres and cups above: plain shapes in grey or colour that
# show a leaf's structure, its shapes, light on it and its colour. They are never used by the medium itself.

def _seg(img, x, y, x0, y0, x1, y1, width, value):
    """A straight line of the given width (canvas units) from (x0, y0) to (x1, y1), painted with value."""
    pad = width + 2
    sel = (x > min(x0, x1) - pad) & (x < max(x0, x1) + pad) & (y > min(y0, y1) - pad) & (y < max(y0, y1) + pad)
    if not sel.any():
        return
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((x - x0) * dx + (y - y0) * dy) / max(dx * dx + dy * dy, 1e-6), 0, 1)
    d = np.hypot(x - (x0 + t * dx), y - (y0 + t * dy))
    img[sel & (d < width / 2)] = value


def _curve(img, x, y, pts, width, value, taper=False):
    """A polyline; with taper, the line thins towards its end (like a vein)."""
    for i in range(len(pts) - 1):
        w = width * (1 - 0.7 * i / max(1, len(pts) - 1)) if taper else width
        _seg(img, x, y, *pts[i], *pts[i + 1], max(w, 1.2), value)


def _local(x, y, bx, by, ang):
    """Leaf coordinates: u along the midrib from the base, v across it (canvas units)."""
    c, s = np.cos(ang), np.sin(ang)
    return (x - bx) * c + (y - by) * s, -(x - bx) * s + (y - by) * c


def _to_canvas(bx, by, ang, u, v):
    c, s = np.cos(ang), np.sin(ang)
    return bx + u * c - v * s, by + u * s + v * c


def _profile(kind, t):
    """Half-width of a leaf blade along its length (t from 0 at the base to 1 at the tip), as a share of the width."""
    if kind != "cordate":
        t = np.clip(t, 0, 1)
    if kind == "ovate":  # widest below the middle
        return np.sin(np.pi * t ** 0.8) ** 0.85
    if kind == "elliptic":
        return np.sin(np.pi * t) ** 0.9
    if kind == "lanceolate":  # long and narrow, widest a third of the way up
        return np.clip(2.2 * t ** 0.5 * (1 - t) ** 1.3, 0, None) * 0.55
    if kind == "linear":
        return np.clip(np.minimum(t * 12, 1) * (1 - t ** 6), 0, None) * 0.18
    if kind == "cordate":  # heart: two rounded lobes reaching back past the stalk, a point at the tip
        s = np.clip((t + 0.16) / 1.16, 0, 1)
        return np.clip(3.1 * np.sqrt(s) * (1 - s) ** 1.5, 0, None)
    return np.sin(np.pi * t)


def _blade(x, y, bx, by, length, width, ang, kind="ovate", teeth=0):
    """A mask of a leaf blade from its base point, and (u, v) leaf coordinates."""
    u, v = _local(x, y, bx, by, ang)
    t = u / length
    half = _profile(kind, t) * width / 2
    if teeth:  # a toothed (serrate) edge: small saw teeth pointing towards the tip
        half = half * (1 - 0.07 * ((t * teeth) % 1.0))
    inside = (t >= (-0.16 if kind == "cordate" else 0)) & (t <= 1) & (np.abs(v) <= half)
    if kind == "cordate":  # the notch between the two lobes, where the stalk joins
        inside &= ~((t < 0.03) & (np.abs(v) < width * 0.45 * (0.03 - t)))
    return inside, u, v


def _pinnate_veins(img, x, y, bx, by, length, width, ang, kind, value, pairs=6, mid=5.0, side=2.4):
    """A midrib with side veins in alternate pairs, curving gently towards the tip and stopping short of the edge."""
    _curve(img, x, y, [_to_canvas(bx, by, ang, length * k / 10, 0) for k in range(11)], mid, value, taper=True)
    for i in range(pairs):
        t0 = 0.12 + 0.72 * i / max(1, pairs - 1)
        for sgn in (-1, 1):
            t0s = t0 + (0.04 if sgn > 0 else 0)
            reach = float(_profile(kind, np.array(t0s + 0.12))) * width / 2 * 0.85
            pts = [_to_canvas(bx, by, ang, length * (t0s + 0.14 * k / 4) , sgn * reach * (k / 4) ** 0.8) for k in range(5)]
            _curve(img, x, y, pts, side, value, taper=True)


def _leaf_shaded(x, y, bx, by, length, width, ang, kind="ovate", light_side=-1):
    """A leaf folded slightly along its midrib, lit from one side: (mask, tone) with tone from 0 (dark) to 1."""
    inside, u, v = _blade(x, y, bx, by, length, width, ang, kind)
    t = np.clip(u / length, 0, 1)
    half = np.maximum(_profile(kind, t) * width / 2, 1e-3)
    across = v / half  # -1 .. 1 across the blade
    lit = np.where(np.sign(across) == light_side, 0.82 - 0.22 * np.abs(across), 0.48 - 0.16 * (1 - np.abs(across)))
    lit = lit - 0.08 * t  # a little darker towards the tip, where the leaf turns away
    return inside, np.clip(lit, 0, 1)


def _leaf_refs(name, x, y):
    if name == "anatomy":  # parts of a leaf: blade, edge, tip, base, midrib, side veins, veinlets, stalk, stem, node
        img = np.ones((SIDE, SIDE), np.float32) * 0.97
        _seg(img, x, y, 150, 940, 330, 60, 10, 0.35)  # the stem it grows from
        _seg(img, x, y, 262, 395, 300, 300, 6, 0.3)  # a node with a small bud
        img[((x - 258) ** 2 + (y - 400) ** 2) < 14 ** 2] = 0.35
        bx, by, ang = 266, 520, -0.5  # the stalk (petiole) runs out from the stem to the base of the blade
        _seg(img, x, y, bx, by, 360, 470, 7, 0.3)
        inside, u, v = _blade(x, y, 360, 470, 560, 330, -0.42, "ovate")
        img[inside] = 0.86
        inner = _blade(x, y, 368, 467, 548, 312, -0.42, "ovate")[0]
        img[inside & ~inner] = 0.25  # the edge (margin)
        _pinnate_veins(img, x, y, 360, 470, 560, 330, -0.42, "ovate", 0.4, pairs=6)
        rng = np.random.default_rng(7)  # a few veinlets between the side veins
        for _ in range(60):
            t, side = rng.uniform(0.15, 0.85), rng.choice([-1, 1])
            reach = float(_profile("ovate", np.array(t))) * 330 / 2
            a = _to_canvas(360, 470, -0.42, 560 * t, side * reach * rng.uniform(0.2, 0.6))
            b = _to_canvas(360, 470, -0.42, 560 * (t + 0.04), side * reach * rng.uniform(0.3, 0.75))
            _seg(img, x, y, *a, *b, 1.2, 0.7)
        return _img(img)
    if name == "venation":  # four patterns: pinnate, palmate, parallel, and peltate (like a Chinese money plant)
        img = np.ones((SIDE, SIDE), np.float32) * 0.97
        inside, _, _ = _blade(x, y, 110, 440, 340, 210, -1.2, "elliptic")  # pinnate, top left
        img[inside] = 0.8
        _pinnate_veins(img, x, y, 110, 440, 340, 210, -1.2, "elliptic", 0.3, pairs=7)
        cx, cy = 750, 270  # palmate, top right: lobes, with the main veins spreading from the base
        cy += 40
        r = np.hypot(x - cx, y - cy)
        th = np.arctan2(y - cy, x - cx)
        lobes = 175 * (0.6 + 0.4 * (0.5 + 0.5 * np.cos(5 * (th + np.pi / 2))))
        lobes = np.where(np.abs(th - np.pi / 2) < 0.45, 175 * 0.3, lobes)  # a gap at the base, by the stalk
        img[r < lobes] = 0.8
        for k in range(-2, 3):
            a = -np.pi / 2 + k * 2 * np.pi / 5
            _curve(img, x, y, [(cx, cy), (cx + 160 * np.cos(a), cy + 160 * np.sin(a))], 4, 0.3, True)
        _seg(img, x, y, cx, cy, cx, cy + 110, 5, 0.3)
        inside, u, v = _blade(x, y, 250, 940, 430, 110, -1.35, "lanceolate")  # parallel, bottom left
        inside |= _blade(x, y, 250, 940, 430, 110, -1.35, "linear")[0]
        img[inside] = 0.8
        for off in (-22, -12, -4, 4, 12, 22):
            pts = [_to_canvas(250, 940, -1.35, 430 * k / 8, off * float(_profile("lanceolate", np.array(k / 8))) / 0.55)
                   for k in range(9)]
            _curve(img, x, y, pts, 2.2 if off not in (-4, 4) else 3.2, 0.32)
        cx, cy, rad = 720, 730, 175  # peltate, bottom right: the stalk joins under the blade, inside the edge
        img[np.hypot(x - cx, y - cy) < rad] = 0.8
        px, py = cx - 25, cy + 30  # the stalk point, a little off centre
        for k in range(9):
            a = k * 2 * np.pi / 9 + 0.2
            end = (cx + rad * 0.88 * np.cos(a), cy + rad * 0.88 * np.sin(a))
            mid = ((px + end[0]) / 2 + 12 * np.sin(a), (py + end[1]) / 2 - 12 * np.cos(a))
            _curve(img, x, y, [(px, py), mid, end], 3.4, 0.3, True)
        img[np.hypot(x - px, y - py) < 9] = 0.3
        return _img(img)
    if name == "shapes":  # silhouettes: ovate, lanceolate, heart, round, lobed and a toothed edge
        img = np.ones((SIDE, SIDE), np.float32) * 0.97
        cells = [("ovate", 170, 440, 300, 190), ("lanceolate", 500, 440, 380, 150), ("cordate", 830, 440, 290, 250)]
        for kind, bx, by, length, width in cells:
            img[_blade(x, y, bx, by, length, width, -np.pi / 2, kind)[0]] = 0.3
        img[np.hypot(x - 170, y - 740) < 125] = 0.3  # round (orbicular)
        cx, cy = 500, 760  # lobed
        r, th = np.hypot(x - cx, y - cy), np.arctan2(y - cy, x - cx)
        img[r < 150 * (0.5 + 0.5 * np.abs(np.cos(2.5 * th)))] = 0.3
        img[_blade(x, y, 830, 900, 310, 190, -np.pi / 2, "elliptic", teeth=14)[0]] = 0.3  # toothed (serrate)
        return _img(img)
    if name == "leaflight":  # one leaf lit from the top left: a lit half, a shade half, a cast shadow, a turned tip
        img = np.ones((SIDE, SIDE), np.float32) * 0.9
        shadow, _, _ = _blade(x - 34, y - 30, 230, 800, 620, 360, -0.78, "ovate")
        img[shadow] = 0.62
        inside, tone = _leaf_shaded(x, y, 230, 800, 620, 360, -0.78, "ovate", light_side=-1)
        img[inside] = tone[inside]
        _curve(img, x, y, [_to_canvas(230, 800, -0.78, 620 * k / 10, 0) for k in range(11)], 4, 0.3, True)
        _seg(img, x, y, 140, 900, 230, 800, 8, 0.32)
        return _img(img)
    if name == "sprig":  # a stem with leaves in turn up its length, at different angles, some seen edge-on
        img = np.ones((SIDE, SIDE), np.float32) * 0.96
        stem = [(480 + 40 * np.sin(k / 3), 960 - k * 85) for k in range(11)]
        _curve(img, x, y, stem, 8, 0.3)
        for i, (k, side, length, width, tilt) in enumerate(((2, -1, 250, 150, 0.5), (3, 1, 260, 150, 0.4),
                                                             (5, -1, 230, 120, 0.7), (6, 1, 220, 50, 0.6),
                                                             (8, -1, 180, 100, 0.8), (9, 1, 150, 70, 0.9))):
            bx, by = stem[k]
            ang = (-np.pi / 2 + side * (np.pi / 2 - tilt))
            inside, tone = _leaf_shaded(x, y, bx, by, length, width, ang, "ovate", light_side=-1)
            img[inside] = (0.25 + 0.6 * tone)[inside]
            _curve(img, x, y, [(bx, by), _to_canvas(bx, by, ang, length * 0.95, 0)], 2.5, 0.28, True)
        img[np.hypot(x - stem[-1][0], y - stem[-1][1]) < 16] = 0.4  # the bud at the top
        return _img(img)
    if name in ("greens", "leafpaint"):
        img = np.ones((SIDE, SIDE, 3), np.float32) * 0.97
        if name == "greens":  # one leaf: yellow-green in the light, blue-green in shade, paler veins; two swatch rows
            inside, tone = _leaf_shaded(x, y, 140, 560, 520, 300, -0.55, "ovate", light_side=-1)
            lit = np.array([0.62, 0.78, 0.30]) # warm yellow-green
            shade = np.array([0.12, 0.33, 0.30])  # cool blue-green
            mix = np.clip((tone - 0.3) / 0.55, 0, 1)[..., None]
            img[inside] = (shade * (1 - mix) + lit * mix)[inside]
            veins = np.zeros((SIDE, SIDE), np.float32)
            _pinnate_veins(veins, x, y, 140, 560, 520, 300, -0.55, "ovate", 1.0, pairs=6, mid=4, side=2)
            img[(veins > 0) & inside] = img[(veins > 0) & inside] * 0.6 + np.array([0.85, 0.9, 0.6]) * 0.4
            for i in range(7):  # greens, from yellow-green to blue-green and light to dark
                img[(y > 700) & (y < 790) & (x > 70 + i * 125) & (x < 175 + i * 125)] = _hsv(0.20 + i * 0.045, 0.65, 0.85 - i * 0.08)
            autumn = ((0.35, 0.55, 0.2), (0.8, 0.75, 0.2), (0.9, 0.55, 0.15), (0.75, 0.2, 0.12), (0.45, 0.3, 0.18))
            for i, col in enumerate(autumn):  # the same leaf through autumn: green, yellow, orange, red, brown
                img[(y > 840) & (y < 930) & (x > 70 + i * 175) & (x < 220 + i * 175)] = col
            return _rgb(img)
        # leafpaint: watercolour layers, a pale wash, a stronger glaze on the shade side, veins left pale, and a
        # second, warmer leaf overlapping so the overlap shows both
        wash1, tone = _leaf_shaded(x, y, 160, 820, 600, 340, -0.85, "ovate", light_side=-1)
        img[wash1] *= np.array([0.70, 0.88, 0.55])
        glaze = wash1 & (tone < 0.6)
        img[glaze] *= np.array([0.62, 0.78, 0.72])
        veins = np.zeros((SIDE, SIDE), np.float32)
        _pinnate_veins(veins, x, y, 160, 820, 600, 340, -0.85, "ovate", 1.0, pairs=6, mid=6, side=3)
        img[(veins > 0) & wash1] = np.array([0.82, 0.9, 0.7])
        second, _, _ = _blade(x, y, 520, 900, 420, 250, -1.9, "cordate")
        img[second] *= np.array([0.95, 0.82, 0.45])
        return _rgb(img)
    return None  # varieties: no reference; they compare their own two tries


def _darkness(im: Image.Image) -> np.ndarray:
    small = im.convert("L").resize((48, 48), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2.5))
    return 1.0 - np.asarray(small, dtype=np.float32) / 255.0


def _where(v: float, axis: str) -> str:
    if abs(v) < 40:
        return ""
    return {("x", True): "to the right", ("x", False): "to the left", ("y", True): "lower", ("y", False): "higher"}[(axis, v > 0)]


def compare(ref: Image.Image, attempt: Image.Image) -> list:
    """Plain-words differences in placement, proportion and tone. Never one number."""
    a, b = _darkness(ref), _darkness(attempt)
    # take the paper away: tone relative to each image's own lightest part
    a, b = a - np.percentile(a, 5), b - np.percentile(b, 5)
    yy, xx = np.mgrid[0:48, 0:48]
    out = []

    def centre(d):
        wgt = np.clip(d, 0, None)
        tot = wgt.sum() or 1.0
        return (wgt * xx).sum() / tot / 48 * 1000, (wgt * yy).sum() / tot / 48 * 1000
    (ax, ay), (bx, by) = centre(a), centre(b)
    moves = [m for m in (_where(bx - ax, "x"), _where(by - ay, "y")) if m]
    out.append("The weight of your marks sits " + (" and ".join(moves) + " than in the reference" if moves
                                                   else "in about the same place as in the reference") + ".")
    ma, mb = float(a.mean()), float(b.mean())
    out.append("Overall your drawing is " + ("lighter than" if mb < ma - 0.04 else "darker than" if mb > ma + 0.04
                                             else "about as dark as") + " the reference.")
    names = ("top left", "top", "top right", "left", "middle", "right", "bottom left", "bottom", "bottom right")

    def darkest(d):
        cells = [d[r * 16:(r + 1) * 16, c * 16:(c + 1) * 16].mean() for r in range(3) for c in range(3)]
        return names[int(np.argmax(cells))]
    da, db = darkest(a), darkest(b)
    out.append(f"The darkest area is the {da} in the reference" + (", and in yours too." if da == db else f"; in yours it's the {db}."))
    if a.std() > 1e-6 and b.std() > 1e-6:
        r = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
        out.append("The pattern of light and dark " + ("matches closely." if r > 0.7 else "partly matches." if r > 0.4
                                                         else "matches only a little."))
    sa, sb = float(a.std()), float(b.std())
    out.append("You use " + ("a narrower range of tones than" if sb < sa * 0.7 else "a wider range of tones than"
                             if sb > sa * 1.4 else "a similar range of tones to") + " the reference.")

    def extent(d):
        on = np.argwhere(d > max(0.08, d.max() * 0.25))
        if not len(on):
            return None
        (y0, x0), (y1, x1) = on.min(axis=0), on.max(axis=0)
        return (x1 - x0 + 1) / 48 * 1000, (y1 - y0 + 1) / 48 * 1000
    ea, eb = extent(a), extent(b)
    if ea and eb:
        wide = "wider" if eb[0] > ea[0] * 1.2 else "narrower" if eb[0] < ea[0] * 0.8 else ""
        tall = "taller" if eb[1] > ea[1] * 1.2 else "shorter" if eb[1] < ea[1] * 0.8 else ""
        out.append("The marked area is " + (" and ".join(x for x in (wide, tall) if x) + " than in the reference."
                                            if wide or tall else "about the same size as in the reference."))
    out += _colour_words(ref, attempt)
    return out


def _colour_words(ref: Image.Image, attempt: Image.Image) -> list:
    """For colour work: warmer or cooler, stronger or quieter colour, and where colour differs most. Words only."""
    a = np.asarray(ref.convert("RGB").resize((48, 48), Image.LANCZOS), dtype=np.float32) / 255.0
    b = np.asarray(attempt.convert("RGB").resize((48, 48), Image.LANCZOS), dtype=np.float32) / 255.0

    def sat(img):
        return float((img.max(axis=2) - img.min(axis=2)).mean())
    if max(sat(a), sat(b)) < 0.06:
        return []
    out = []
    warm = float((b[..., 0] - b[..., 2]).mean() - (a[..., 0] - a[..., 2]).mean())
    out.append("Your colours are " + ("warmer than" if warm > 0.06 else "cooler than" if warm < -0.06 else
                                      "about as warm as") + " the reference's.")
    sa, sb = sat(a), sat(b)
    out.append("Your colour is " + ("stronger than" if sb > sa * 1.3 else "quieter than" if sb < sa * 0.7 else
                                    "about as strong as") + " the reference's.")
    names = ("top left", "top", "top right", "left", "middle", "right", "bottom left", "bottom", "bottom right")
    diffs = [np.abs(a[r * 16:(r + 1) * 16, c * 16:(c + 1) * 16].mean((0, 1)) - b[r * 16:(r + 1) * 16, c * 16:(c + 1) * 16].mean((0, 1))).sum()
             for r in range(3) for c in range(3)]
    k = int(np.argmax(diffs))
    if diffs[k] > 0.15:
        r, c = divmod(k, 3)
        d = b[r * 16:(r + 1) * 16, c * 16:(c + 1) * 16].mean((0, 1)) - a[r * 16:(r + 1) * 16, c * 16:(c + 1) * 16].mean((0, 1))
        which = ("redder", "greener", "bluer")[int(np.argmax(d))]
        out.append(f"The colour differs most in the {names[k]}, where yours is {which}.")
    return out
