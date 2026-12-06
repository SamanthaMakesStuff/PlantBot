"""Milestone 1 check: a tree drawn only with stroke calls (no shapes, no fills), to see that the medium reads as
hand-made. This is a test of the medium, not an example of a style for the plant: it is never shown to it.

    art/.venv/bin/python art/examples/tree.py out.png"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from medium.canvas import Canvas  # noqa: E402

rnd = random.Random(11)
S = []
# ground: loose charcoal side strokes, then pencil hatching for the shadow
for i in range(6):
    y = 820 + i * 14
    S.append({"tool": "charcoal", "size": 40, "opacity": 0.25, "color": "#3a3530",
              "points": [[90, y, 0.2], [400, y - 6, 0.5], [700, y + 4, 0.4], [930, y, 0.15]]})
for k in range(40):
    x = 330 + k * 9
    S.append({"tool": "pencil", "size": 2.2, "opacity": 0.6, "color": "#2b2b2b",
              "points": [[x, 845, 0.6], [x + 40, 812, 0.3]]})
# trunk: several pencil and charcoal passes, darker on the right
for k in range(14):
    off = -22 + k * 3.4
    S.append({"tool": "pencil", "size": 3, "opacity": 0.55, "color": "#2b2622", "params": {"tremor": 0.3},
              "points": [[480 + off * 1.3, 830, 0.7], [485 + off, 700, 0.5], [490 + off * 0.8, 560, 0.4],
                         [495 + off * 0.6, 470, 0.3]]})
for k in range(5):
    S.append({"tool": "charcoal", "size": 12, "opacity": 0.4, "color": "#221e1b",
              "points": [[505 + k * 3, 830, 0.8], [508 + k * 2, 650, 0.6], [505 + k, 480, 0.3]]})
# branches: ink, pressure tapering out, leaving the trunk at different heights
for ang, length, at in ((-62, 200, 560), (-35, 230, 500), (-8, 170, 470), (22, 210, 490), (48, 190, 540),
                        (72, 150, 600), (-82, 130, 620)):
    a = math.radians(ang - 90)
    bx, by = 495, at
    mid = [bx + math.cos(a + 0.2) * length * 0.5, by + math.sin(a + 0.2) * length * 0.5]
    end = [bx + math.cos(a) * length, by + math.sin(a) * length]
    S.append({"tool": "ink", "size": 7, "color": "#1d1a18", "params": {"tremor": 0.4},
              "points": [[bx, by, 0.9], [mid[0], mid[1], 0.5], [end[0], end[1], 0.05]]})
# foliage: clusters of small looping pencil and charcoal strokes, layered for tone
for cluster in range(44):
    cx, cy = 495 + rnd.gauss(0, 135), 340 + rnd.gauss(0, 80)
    dark = cx > 520 or cy > 380
    for _ in range(9):
        pts = []
        x, y = cx + rnd.gauss(0, 30), cy + rnd.gauss(0, 25)
        for j in range(8):
            x += rnd.uniform(-14, 14)
            y += rnd.uniform(-10, 10)
            pts.append([x, y, rnd.uniform(0.3, 0.8 if dark else 0.55)])
        S.append({"tool": "pencil", "size": 3.2, "opacity": 0.6 if dark else 0.4, "color": "#2c2c28", "points": pts})
    if dark:
        S.append({"tool": "charcoal", "size": 30, "opacity": 0.22, "color": "#2a2925",
                  "points": [[cx - 30, cy, 0.4], [cx, cy - 12, 0.6], [cx + 30, cy + 5, 0.4]]})
# a little lifted light on the left of the crown
S.append({"tool": "eraser", "size": 40, "opacity": 0.35, "points": [[330, 280, 0.5], [380, 240, 0.5], [430, 260, 0.4]]})

if __name__ == "__main__":
    c = Canvas({"aspect": "square", "paper_color": "#ffffff", "paper_roughness": 0.55, "seed": 5})
    c.draw(S)
    c.image().save(sys.argv[1] if len(sys.argv) > 1 else "tree.png")
    print(len(S), "strokes")
