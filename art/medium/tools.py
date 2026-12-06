"""The tools, as physical models. Each turns a stroke's path into deposit (or removal) on the paper.

- pencil: graphite catches the raised grain; light pressure gives a broken, grainy line, heavy pressure fills it.
  Harder leads deposit less.
- charcoal: like graphite but far more grain-dependent, with soft edges; repeated passes build up dark.
- ink: smooth, little affected by grain; width follows pressure (and a fast hand thins it); ink pools a little
  at the edges; with dryness, the pen runs dry along a long stroke and the paper's tooth starts to show.
- brush: paint carried on a set of bristles across the brush's width, each following the path with its own small
  offset; the paint runs out along the stroke so it breaks into streaks, and wet paint picks up a little of
  whatever is underneath. Opaque: it covers what's below.
- watercolour: transparent pigment in water. It glazes over what's below rather than covering it, darkens where
  the wash dries at its edges, and settles into the hollows of the paper (granulation).
- eraser: lifts deposit, more from the raised grain than from the hollows.
- smudge: drags what's already on the paper along the stroke, softening and blending it.
Nothing here knows what a drawing should look like."""
from __future__ import annotations

import numpy as np

from .stroke import path


def _smooth(edge0, edge1, x):
    t = np.clip((x - edge0) / np.maximum(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _box_blur(a: np.ndarray, r: int) -> np.ndarray:
    if r < 1:
        return a
    k = 2 * r + 1
    p = np.pad(a, r, mode="edge")
    c = np.cumsum(np.cumsum(p, axis=0), axis=1)
    c = np.pad(c, ((1, 0), (1, 0)))
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def _footprint(xy, radius, strength, load, softness, shape, soft_floor=0.06):
    """Stamps soft discs along the path into a mask over the stroke's own box. Returns (box, mask, load map)."""
    h, w = shape
    pad = float(radius.max()) + 3
    x0, y0 = max(0, int(xy[:, 0].min() - pad)), max(0, int(xy[:, 1].min() - pad))
    x1, y1 = min(w, int(xy[:, 0].max() + pad) + 1), min(h, int(xy[:, 1].max() + pad) + 1)
    if x1 <= x0 or y1 <= y0:
        return None, None, None
    m = np.zeros((y1 - y0, x1 - x0), dtype=np.float32)
    ld = np.zeros_like(m)
    edge = soft_floor + 0.9 * softness
    for (x, y), r, s, l in zip(xy, radius, strength, load):
        ax, ay = int(max(x0, x - r - 2)), int(max(y0, y - r - 2))
        bx, by = int(min(x1, x + r + 3)), int(min(y1, y + r + 3))
        if bx <= ax or by <= ay:
            continue
        yy, xx = np.ogrid[ay:by, ax:bx]
        d = np.sqrt((xx - x) ** 2 + (yy - y) ** 2) / r
        prof = _smooth(0.0, 1.0, (1.0 - d) / edge).astype(np.float32)
        win = (slice(ay - y0, by - y0), slice(ax - x0, bx - x0))
        np.maximum(m[win], prof * s, out=m[win])
        np.maximum(ld[win], prof * l, out=ld[win])
    return (y0, y1, x0, x1), m, ld


def apply(canvas, s: dict, index: int) -> None:
    tool, prm = s["tool"], s["params"]
    scale = canvas.scale
    size_px = max(1.0, s["size"] * scale)
    base_r = size_px / 2
    xy, pr, sp, along = path(s["points"], scale, max(0.35, base_r * 0.3), prm["tremor"], size_px,
                             seed=canvas.seed * 7919 + index)
    pr = np.clip(pr, 0, 1) ** prm["pressure_curve"]
    load = np.ones_like(pr)
    if tool == "pencil":
        radius, strength = base_r * (0.8 + 0.35 * pr), 0.3 + 0.7 * pr
    elif tool == "charcoal":
        radius, strength = base_r * (0.6 + 0.6 * pr), 0.25 + 0.75 * pr
    elif tool == "brush":
        _brush(canvas, s, xy, pr, along, base_r, index)
        return
    elif tool == "smudge":
        _smudge(canvas, s, xy, pr, base_r)
        return
    elif tool == "watercolour":
        radius, strength = base_r * (0.75 + 0.25 * pr), np.ones_like(pr)
    elif tool == "ink":
        fast = np.clip(sp - 1.0, 0.0, 2.0) / 2.0
        radius = base_r * (0.12 + 0.88 * pr) * (1.0 - 0.45 * prm["speed_thinning"] * fast)
        strength = np.ones_like(pr)
        load = np.clip(1.0 - prm["dryness"] * along * 1.6, 0.0, 1.0)
    else:  # eraser
        radius, strength = base_r * (0.7 + 0.3 * pr), 0.4 + 0.6 * pr
    radius = np.maximum(radius, 0.6)
    box, m, ld = _footprint(xy, radius, strength, load, prm["softness"], canvas.height.shape)
    if box is None:
        return
    y0, y1, x0, x1 = box
    hgt = canvas.height[y0:y1, x0:x1]
    grain, op = prm["grain"], s["opacity"]
    if tool in ("pencil", "charcoal"):
        # how far into the hollows heavy pressure can push: soft leads (the B grades) reach further
        reach = (0.6 + 0.35 * (1.0 - prm["hardness"])) if tool == "pencil" else 0.95
        band = 0.07 + 0.2 * (1.0 - grain)
        bar = 1.0 - m * reach
        caught = _smooth(bar - band, bar + band, hgt)  # heavier pressure lowers the bar, filling the tooth
        a = (1.0 - grain) * m + grain * caught * np.minimum(1.0, m * 1.6)
        if tool == "pencil":
            a = np.minimum(1.0, a * (0.22 + 1.1 * (1.0 - prm["hardness"])))  # hard leads lay down far less graphite
        a *= op
    elif tool == "ink":
        a = m * (1.0 - 0.5 * grain * (1.0 - hgt))
        if prm["dryness"] > 0:
            dry = _smooth((1.0 - ld) - 0.25, (1.0 - ld) + 0.25, hgt)
            a *= np.where(ld < 0.999, np.clip(ld * 1.3, 0, 1) * dry, 1.0)
        if prm["pooling"] > 0:
            rim = np.clip(m - _box_blur(m, max(1, int(size_px * 0.15))), 0.0, 1.0) * np.clip(ld * 1.3, 0, 1)
            a = a + prm["pooling"] * rim * 1.5
        a = np.clip(a * op, 0.0, 1.0)
    elif tool == "watercolour":
        wet = prm["wetness"]
        if wet > 0:  # wetter washes spread a little, with an uneven edge where the water reached
            m = _box_blur(m, max(1, int(size_px * 0.04 * wet)))
            m = np.clip((m - 0.35 * (hgt - 0.5) * wet) * 1.3, 0.0, 1.0)
        a = m * (1.0 - 0.4 * grain * hgt)
        if prm["granulation"] > 0:  # pigment settles in the hollows of the paper
            a *= 1.0 + prm["granulation"] * (0.5 - hgt) * 1.2
        if prm["edge"] > 0:  # where the wash dries, pigment gathers at its edge
            rim = np.clip(m - _box_blur(m, max(1, int(size_px * 0.2))), 0.0, 1.0)
            a = a + prm["edge"] * rim * 1.6
        a = np.clip(a * op, 0.0, 1.0).astype(np.float32)
        c = np.array([int(s["color"][i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255.0
        under = canvas.composite((y0, y1, x0, x1))
        canvas.deposit_rgb((y0, y1, x0, x1), a, under * c[None, None, :])  # a glaze: multiplies what's below
        return
    else:
        e = op * m * ((1.0 - grain) + grain * (0.35 + 0.65 * hgt))
        canvas.lift((y0, y1, x0, x1), np.clip(e, 0.0, 1.0))
        return
    canvas.deposit((y0, y1, x0, x1), np.clip(a, 0.0, 1.0).astype(np.float32), s["color"])


def _resample(xy, pr, along, spacing):
    """The same path at a finer, even spacing (for tools whose marks are smaller than the stroke's width)."""
    if len(xy) < 2:
        return xy, pr, along
    step = np.hypot(*np.diff(xy, axis=0).T)
    arc = np.concatenate([[0.0], np.cumsum(step)])
    n = max(2, int(arc[-1] / max(0.3, spacing)) + 1)
    at = np.linspace(0.0, arc[-1], n)
    return (np.column_stack([np.interp(at, arc, xy[:, 0]), np.interp(at, arc, xy[:, 1])]),
            np.interp(at, arc, pr), np.interp(at, arc, along))


def _normals(xy: np.ndarray) -> np.ndarray:
    if len(xy) < 2:
        return np.tile([0.0, 1.0], (len(xy), 1))
    t = np.gradient(xy, axis=0)
    n = np.column_stack([-t[:, 1], t[:, 0]])
    return n / np.maximum(1e-6, np.hypot(n[:, 0], n[:, 1]))[:, None]


def _brush(canvas, s: dict, xy, pr, along, base_r, index) -> None:
    prm, op = s["params"], s["opacity"]
    n = int(round(prm["bristles"]))
    rng = np.random.default_rng(canvas.seed * 104729 + index)
    offsets = (np.linspace(-1.0, 1.0, n) + rng.normal(0, 0.12, n)) * base_r * 0.9
    dry_rate = prm["dryness"] * (0.5 + rng.random(n))
    bristle_r = max(0.6, base_r * 2.0 / n + 0.5)
    xy, pr, along = _resample(xy, pr, along, bristle_r * 0.4)
    nor = _normals(xy)
    spread = 0.55 + 0.45 * pr  # pressing harder splays the bristles
    pts, rad, strength = [], [], []
    for b in range(n):
        wobble = np.cumsum(rng.normal(0, 0.04, len(xy))) * base_r * 0.15
        pos = xy + nor * (offsets[b] * spread + wobble)[:, None]
        paint = np.clip(prm["load"] * (1.0 - dry_rate[b] * along * 1.4), 0.0, 1.0)
        keep = paint > 0.02
        pts.append(pos[keep])
        rad.append(np.full(keep.sum(), bristle_r))
        strength.append((paint * (0.5 + 0.5 * pr))[keep])
    if not any(len(p) for p in pts):
        return
    xyb, rb, sb = np.vstack(pts), np.concatenate(rad), np.concatenate(strength)
    box, m, ld = _footprint(xyb, rb, sb, sb, prm["softness"], canvas.height.shape)
    if box is None:
        return
    y0, y1, x0, x1 = box
    hgt = canvas.height[y0:y1, x0:x1]
    grain = prm["grain"]
    bar = 1.0 - m * 0.9
    caught = _smooth(bar - 0.15, bar + 0.15, hgt)  # a drying brush skips over the hollows
    a = np.clip(op * m * ((1.0 - grain) + grain * caught) * 1.2, 0.0, 1.0).astype(np.float32)
    c = np.array([int(s["color"][i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255.0
    w = prm["wetness"] * 0.6
    under = canvas.composite(box)
    canvas.deposit_rgb(box, a, (1.0 - w) * c[None, None, :] + w * under)


def _smudge(canvas, s: dict, xy, pr, base_r) -> None:
    """Carries what's under the tool along the path, mixing it into where it goes."""
    prm = s["params"]
    r = max(2, int(round(base_r)))
    size = 2 * r + 1
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    edge = 0.06 + 0.9 * prm["softness"]
    prof = _smooth(0.0, 1.0, (1.0 - np.sqrt(xx ** 2 + yy ** 2) / r) / edge).astype(np.float32)
    h, w = canvas.cov.shape
    carried_pig = carried_cov = None
    xy, pr, _ = _resample(xy, pr, np.zeros(len(xy)), max(1.0, r * 0.15))
    for i in range(len(xy)):
        cx, cy = int(round(xy[i][0])), int(round(xy[i][1]))
        y0, x0 = cy - r, cx - r
        if y0 < 0 or x0 < 0 or y0 + size > h or x0 + size > w:
            carried_pig = carried_cov = None
            continue
        win = (slice(y0, y0 + size), slice(x0, x0 + size))
        if carried_pig is None:
            carried_pig, carried_cov = canvas.pig[win].copy(), canvas.cov[win].copy()
            continue
        k = (prm["strength"] * s["opacity"] * (0.4 + 0.6 * pr[i]) * prof).astype(np.float32)
        canvas.pig[win] = canvas.pig[win] * (1.0 - k)[..., None] + carried_pig * k[..., None]
        canvas.cov[win] = canvas.cov[win] * (1.0 - k) + carried_cov * k
        carried_pig = carried_pig * 0.7 + canvas.pig[win] * 0.3
        carried_cov = carried_cov * 0.7 + canvas.cov[win] * 0.3
