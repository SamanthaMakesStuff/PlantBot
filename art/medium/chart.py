"""Their soil chart: stacked line charts, one panel per measure, with real dates along the bottom."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont


def _rgb(hexcode: str, alpha: int = 255):
    h = hexcode.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def check(spec) -> dict:
    if not isinstance(spec, dict) or spec.get("kind") != "chart" or not isinstance(spec.get("panels"), list) \
            or not 1 <= len(spec["panels"]) <= 4:
        raise ValueError("not a chart")
    return spec


def draw_chart(spec):
    """Stacked line charts, one panel per measure, with real dates along the bottom."""
    w, panel_h, pad_l, pad_r = 900, 200, 70, 20
    panels = spec["panels"]
    h = 50 + panel_h * len(panels) + 40
    img = Image.new("RGB", (w, h), _rgb("#fbfaf6")[:3])
    d = ImageDraw.Draw(img)
    small, mid = _font(13), _font(16)
    d.text((pad_l, 14), spec.get("title", "Soil readings")[:90], fill=_rgb("#1f2430")[:3], font=mid)
    t0, t1 = float(spec["t0"]), float(spec["t1"])
    span = max(1.0, t1 - t0)

    def x_of(t):
        return pad_l + (float(t) - t0) / span * (w - pad_l - pad_r)

    for i, p in enumerate(panels):
        top = 50 + i * panel_h
        bottom = top + panel_h - 30
        vals = [float(v) for _, v in p["points"]]
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            lo, hi = lo - 1, hi + 1
        pad = (hi - lo) * 0.1
        lo, hi = lo - pad, hi + pad

        def y_of(v):
            return bottom - (float(v) - lo) / (hi - lo) * (bottom - top - 18)
        d.text((pad_l, top - 2), f"{p['name']} ({p['unit']})" if p.get("unit") else p["name"], fill=_rgb("#4a5260")[:3], font=small)
        d.line([(pad_l, bottom), (w - pad_r, bottom)], fill=_rgb("#cfd3d8")[:3])
        for frac in (0, 0.5, 1):
            v = lo + (hi - lo) * frac
            y = y_of(v)
            d.line([(pad_l, y), (w - pad_r, y)], fill=_rgb("#e6e8eb")[:3])
            d.text((8, y - 7), f"{v:.0f}" if hi - lo > 10 else f"{v:.1f}", fill=_rgb("#4a5260")[:3], font=small)
        for t in p.get("marks", []):
            d.line([(x_of(t), top + 12), (x_of(t), bottom)], fill=_rgb("#8ec5e8")[:3], width=2)
        pts = [(x_of(t), y_of(v)) for t, v in p["points"]]
        if len(pts) > 1:
            d.line(pts, fill=_rgb(p.get("colour", "#3a7d44"))[:3], width=2, joint="curve")
        for x, y in pts[-1:]:
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=_rgb(p.get("colour", "#3a7d44"))[:3])
    for t, label in spec.get("day_labels", []):
        x = x_of(t)
        d.line([(x, h - 40), (x, h - 34)], fill=_rgb("#4a5260")[:3])
        d.text((x - 24, h - 30), label, fill=_rgb("#4a5260")[:3], font=small)
    return img


