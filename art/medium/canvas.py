"""The canvas: paper plus float buffers of pigment. Every mark accumulates, so passes build tone. The final image
is the paper with the pigment over it, and nothing else: no sharpening, filters or grading."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from plantagent import drawspec  # noqa: E402

from . import paper, tools  # noqa: E402


def resolution() -> int:
    try:
        return max(384, min(2048, int(os.environ.get("ART_RESOLUTION", "") or 1024)))
    except ValueError:
        return 1024


class Canvas:
    def __init__(self, settings: dict, long_side: int | None = None) -> None:
        self.settings = drawspec.canvas(settings)
        self.seed = self.settings["seed"]
        uw, uh = drawspec.size_of(self.settings["aspect"])
        long_side = long_side or resolution()
        self.scale = long_side / drawspec.UNITS
        self.w, self.h = int(round(uw * self.scale)), int(round(uh * self.scale))
        rough = self.settings["paper_roughness"]
        self.height = paper.height_map(self.w, self.h, rough, self.seed)
        self.paper = paper.sheet(self.settings["paper_color"], self.height, rough)
        self.pig = np.zeros((self.h, self.w, 3), dtype=np.float32)  # pigment colour, already weighted by coverage
        self.cov = np.zeros((self.h, self.w), dtype=np.float32)      # how covered the paper is, 0..1
        self.count = 0

    def deposit(self, box, a: np.ndarray, colour: str) -> None:
        y0, y1, x0, x1 = box
        c = np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255.0
        pig, cov = self.pig[y0:y1, x0:x1], self.cov[y0:y1, x0:x1]
        pig *= (1.0 - a)[..., None]
        pig += a[..., None] * c[None, None, :]
        cov += a * (1.0 - cov)

    def deposit_rgb(self, box, a: np.ndarray, rgb: np.ndarray) -> None:
        """Like deposit, but with a colour for each pixel (wet paint picks up what's under it)."""
        y0, y1, x0, x1 = box
        pig, cov = self.pig[y0:y1, x0:x1], self.cov[y0:y1, x0:x1]
        pig *= (1.0 - a)[..., None]
        pig += a[..., None] * rgb
        cov += a * (1.0 - cov)

    def composite(self, box) -> np.ndarray:
        """What the paper looks like now in this box: the paper under whatever is on it."""
        y0, y1, x0, x1 = box
        return self.paper[y0:y1, x0:x1] * (1.0 - self.cov[y0:y1, x0:x1])[..., None] + self.pig[y0:y1, x0:x1]

    def lift(self, box, e: np.ndarray) -> None:
        y0, y1, x0, x1 = box
        self.pig[y0:y1, x0:x1] *= (1.0 - e)[..., None]
        self.cov[y0:y1, x0:x1] *= (1.0 - e)

    def draw(self, strokes: list) -> None:
        for s in strokes:
            tools.apply(self, drawspec.stroke(s, self.settings["aspect"]), self.count)
            self.count += 1

    def image(self) -> Image.Image:
        out = self.paper * (1.0 - self.cov)[..., None] + self.pig
        return Image.fromarray((np.clip(out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB")
