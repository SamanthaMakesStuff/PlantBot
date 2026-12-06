"""Workshop references, made by code (nothing downloaded), and the objective comparison of an attempt with its
reference. The comparison looks only at heavily shrunk and blurred greyscale versions, so the kind of mark, line
quality and texture never count: only where things are, their proportion and the light and dark. It reports in
plain words and never gives a single score to chase."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

SIDE = 768
EXERCISES = ("control", "form", "placement", "texture", "observation", "own", "grades", "ink", "brush",
             "watercolour", "smudge", "colour", "contour", "gesture", "stippling", "massing")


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
    return None  # texture, own and the ways of working: no reference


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
