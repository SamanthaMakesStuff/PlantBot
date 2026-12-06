"""Paper: a height map made of layered noise, fixed for a canvas by its seed. Raised grain catches graphite and
charcoal; the tone of the sheet is the colour chosen at new_canvas."""
from __future__ import annotations

import numpy as np
from PIL import Image


def height_map(w: int, h: int, roughness: float, seed: int) -> np.ndarray:
    """0..1 heights. Rougher paper puts more weight on the fine octaves, so the tooth is coarser and stronger."""
    rng = np.random.default_rng(seed)
    total = np.zeros((h, w), dtype=np.float32)
    weight_sum = 0.0
    for cells, base in ((6, 0.35), (24, 0.25), (90, 0.45), (260, 0.7), (520, 0.5)):
        fine = cells >= 90
        wgt = base * (0.4 + 1.2 * roughness if fine else 1.0)
        grid = rng.random((max(2, round(cells * h / max(w, h))) + 1, cells + 1)).astype(np.float32)
        layer = np.asarray(Image.fromarray(grid, mode="F").resize((w, h), Image.BICUBIC), dtype=np.float32)
        total += wgt * layer
        weight_sum += wgt
    # the tooth itself: fibre-scale bumps, one or two pixels across
    tooth = rng.random((h, w)).astype(np.float32)
    tooth = 0.6 * tooth + 0.4 * np.asarray(Image.fromarray(rng.random((h // 2 + 1, w // 2 + 1)).astype(np.float32), mode="F")
                                         .resize((w, h), Image.BILINEAR), dtype=np.float32)
    wgt = 0.25 + 0.55 * roughness
    total += wgt * tooth
    weight_sum += wgt
    total /= weight_sum
    lo, hi = np.percentile(total, 1), np.percentile(total, 99)
    return np.clip((total - lo) / max(1e-6, hi - lo), 0.0, 1.0)


def sheet(colour: str, height: np.ndarray, roughness: float) -> np.ndarray:
    """The paper's own colour: plain and flat, with no visible texture (a clean canvas, like a paint program's). The height map still decides how pencil, charcoal and paint catch, but it isn't drawn."""
    rgb = np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255.0
    return np.broadcast_to(rgb[None, None, :], (*height.shape, 3)).astype(np.float32).copy()
