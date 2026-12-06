"""A stroke's path: smoothed through their points, resampled evenly, with pressure, speed and distance along it."""
from __future__ import annotations

import numpy as np


def _catmull_rom(p: np.ndarray, per_px: float) -> tuple:
    """Dense points along a Catmull-Rom curve through p (N x 3: x, y, pressure), plus the speed of each input
    segment (longer gaps between their points mean a faster hand)."""
    if len(p) == 1:
        return p.copy(), np.ones(1)
    ext = np.vstack([p[0], p, p[-1]])
    out, speed = [], []
    seg = np.hypot(*(p[1:, :2] - p[:-1, :2]).T)
    med = float(np.median(seg)) or 1.0
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        n = max(2, int(np.hypot(*(p2[:2] - p1[:2])) * per_px) + 1)
        t = np.linspace(0.0, 1.0, n, endpoint=False)[:, None]
        pts = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2
                     + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
        pts[:, 2] = (p1[2] + (p2[2] - p1[2]) * t[:, 0])  # pressure goes straight from one point to the next
        out.append(pts)
        speed.append(np.full(n, seg[i - 1] / med))
    out.append(p[-1:])
    speed.append(np.array([speed[-1][-1] if speed else 1.0]))
    return np.vstack(out), np.concatenate(speed)


def path(points, scale: float, spacing_px: float, tremor: float, size_px: float, seed: int):
    """Returns (xy in pixels, pressure, speed 0..~3, distance along 0..1), evenly spaced."""
    p = np.array(points, dtype=np.float64)
    p[:, :2] *= scale
    if tremor > 0 and len(p) > 1:  # a hand's own small unsteadiness, as they set it: slow, low-frequency drift
        rng = np.random.default_rng(seed)
        n = len(p)
        drift = np.cumsum(rng.normal(0, 1, (n, 2)), axis=0)
        drift -= np.linspace(drift[0], drift[-1], n)
        drift /= max(1.0, float(np.abs(drift).max()))
        p[:, :2] += drift * tremor * max(1.5, size_px * 0.6)
    dense, speed = _catmull_rom(p, per_px=2.0)
    if len(dense) < 2:
        return dense[:, :2], dense[:, 2], speed, np.zeros(len(dense))
    step = np.hypot(*np.diff(dense[:, :2], axis=0).T)
    arc = np.concatenate([[0.0], np.cumsum(step)])
    total = float(arc[-1])
    if total < 1e-6:
        return dense[:1, :2], dense[:1, 2], speed[:1], np.zeros(1)
    n = max(2, int(total / max(0.4, spacing_px)) + 1)
    at = np.linspace(0.0, total, n)
    xy = np.column_stack([np.interp(at, arc, dense[:, 0]), np.interp(at, arc, dense[:, 1])])
    pr = np.interp(at, arc, dense[:, 2])
    sp = np.interp(at, arc, speed[:len(arc)] if len(speed) >= len(arc) else np.resize(speed, len(arc)))
    return xy, pr, sp, at / total
