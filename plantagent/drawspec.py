"""The shape of a drawing: the canvas and the strokes the plant sends, checked before anything is drawn.

Shared by the artist layer (plantagent/artist.py, standard library) and the medium (art/medium, which runs in its
own environment with numpy and Pillow). Everything is plain data: points, numbers, colours and named physical
settings. Nothing here is ever run as code. Errors say what was wrong and how to fix it, so they can correct a call.
No opinions about how a drawing should look live here: only physical limits."""
from __future__ import annotations

import re

UNITS = 1000  # canvas units on the longer side
ASPECTS = {"square": (1000, 1000), "portrait": (750, 1000), "landscape": (1000, 750)}
TOOLS = ("pencil", "charcoal", "ink", "brush", "watercolour", "eraser", "smudge")
ALIASES = {"watercolor": "watercolour", "paint": "brush", "paintbrush": "brush", "graphite": "pencil", "pen": "ink"}
MAX_POINTS = 400        # per stroke
MAX_STROKES_PER_ROUND = 150
MAX_STROKES = 2500      # per drawing
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# Physical settings each tool understands: name -> (lowest, highest, neutral default).
COMMON = {"tremor": (0.0, 1.0, 0.0), "pressure_curve": (0.3, 3.0, 1.0)}
PARAMS = {
    "pencil": {"grain": (0.0, 1.0, 0.6), "hardness": (0.0, 1.0, 0.5), "softness": (0.0, 1.0, 0.25)},
    "charcoal": {"grain": (0.0, 1.0, 0.85), "softness": (0.0, 1.0, 0.6)},
    "ink": {"grain": (0.0, 1.0, 0.15), "softness": (0.0, 1.0, 0.1), "pooling": (0.0, 1.0, 0.4),
            "dryness": (0.0, 1.0, 0.0), "speed_thinning": (0.0, 1.0, 0.3)},
    "brush": {"bristles": (3.0, 40.0, 14.0), "load": (0.1, 1.0, 0.85), "dryness": (0.0, 1.0, 0.3),
              "wetness": (0.0, 1.0, 0.3), "grain": (0.0, 1.0, 0.3), "softness": (0.0, 1.0, 0.2)},
    "watercolour": {"wetness": (0.0, 1.0, 0.5), "edge": (0.0, 1.0, 0.5), "granulation": (0.0, 1.0, 0.4),
                    "grain": (0.0, 1.0, 0.3), "softness": (0.0, 1.0, 0.25)},
    "eraser": {"grain": (0.0, 1.0, 0.5), "softness": (0.0, 1.0, 0.4)},
    "smudge": {"strength": (0.0, 1.0, 0.6), "softness": (0.0, 1.0, 0.6)},
}
DEFAULT_SIZE = {"pencil": 3.0, "charcoal": 14.0, "ink": 4.0, "brush": 18.0, "watercolour": 30.0, "eraser": 20.0,
                "smudge": 20.0}
DEFAULT_OPACITY = {"pencil": 0.6, "charcoal": 0.55, "ink": 0.95, "brush": 0.9, "watercolour": 0.35, "eraser": 0.8,
                   "smudge": 1.0}

# Pencil grades, as on real pencils: 9H (hardest, lightest) through F and HB to 9B (softest, darkest).
GRADES = [f"{n}H" for n in range(9, 1, -1)] + ["H", "F", "HB", "B"] + [f"{n}B" for n in range(2, 10)]


def grade_hardness(grade: str) -> float:
    """A pencil grade -> the medium's hardness (1 is the hardest lead, 0 the softest)."""
    g = str(grade).strip().upper()
    if g not in GRADES:
        raise SpecError(f"grade should be a pencil grade from 9H to 9B, such as 2H, HB or 6B")
    return round(1.0 - GRADES.index(g) / (len(GRADES) - 1), 4)

# The standard web colour names, so a colour can be written as a word (steelblue, sienna) as well as #rrggbb.
# This is the whole standard list, not a palette chosen for them.
_NAMES = """aliceblue f0f8ff antiquewhite faebd7 aqua 00ffff aquamarine 7fffd4 azure f0ffff beige f5f5dc bisque ffe4c4
black 000000 blanchedalmond ffebcd blue 0000ff blueviolet 8a2be2 brown a52a2a burlywood deb887 cadetblue 5f9ea0
chartreuse 7fff00 chocolate d2691e coral ff7f50 cornflowerblue 6495ed cornsilk fff8dc crimson dc143c cyan 00ffff
darkblue 00008b darkcyan 008b8b darkgoldenrod b8860b darkgray a9a9a9 darkgreen 006400 darkgrey a9a9a9 darkkhaki bdb76b
darkmagenta 8b008b darkolivegreen 556b2f darkorange ff8c00 darkorchid 9932cc darkred 8b0000 darksalmon e9967a
darkseagreen 8fbc8f darkslateblue 483d8b darkslategray 2f4f4f darkslategrey 2f4f4f darkturquoise 00ced1 darkviolet 9400d3
deeppink ff1493 deepskyblue 00bfff dimgray 696969 dimgrey 696969 dodgerblue 1e90ff firebrick b22222 floralwhite fffaf0
forestgreen 228b22 fuchsia ff00ff gainsboro dcdcdc ghostwhite f8f8ff gold ffd700 goldenrod daa520 gray 808080 grey 808080
green 008000 greenyellow adff2f honeydew f0fff0 hotpink ff69b4 indianred cd5c5c indigo 4b0082 ivory fffff0 khaki f0e68c
lavender e6e6fa lavenderblush fff0f5 lawngreen 7cfc00 lemonchiffon fffacd lightblue add8e6 lightcoral f08080
lightcyan e0ffff lightgoldenrodyellow fafad2 lightgray d3d3d3 lightgreen 90ee90 lightgrey d3d3d3 lightpink ffb6c1
lightsalmon ffa07a lightseagreen 20b2aa lightskyblue 87cefa lightslategray 778899 lightslategrey 778899
lightsteelblue b0c4de lightyellow ffffe0 lime 00ff00 limegreen 32cd32 linen faf0e6 magenta ff00ff maroon 800000
mediumaquamarine 66cdaa mediumblue 0000cd mediumorchid ba55d3 mediumpurple 9370db mediumseagreen 3cb371
mediumslateblue 7b68ee mediumspringgreen 00fa9a mediumturquoise 48d1cc mediumvioletred c71585 midnightblue 191970
mintcream f5fffa mistyrose ffe4e1 moccasin ffe4b5 navajowhite ffdead navy 000080 oldlace fdf5e6 olive 808000
olivedrab 6b8e23 orange ffa500 orangered ff4500 orchid da70d6 palegoldenrod eee8aa palegreen 98fb98 paleturquoise afeeee
palevioletred db7093 papayawhip ffefd5 peachpuff ffdab9 peru cd853f pink ffc0cb plum dda0dd powderblue b0e0e6
purple 800080 rebeccapurple 663399 red ff0000 rosybrown bc8f8f royalblue 4169e1 saddlebrown 8b4513 salmon fa8072
sandybrown f4a460 seagreen 2e8b57 seashell fff5ee sienna a0522d silver c0c0c0 skyblue 87ceeb slateblue 6a5acd
slategray 708090 slategrey 708090 snow fffafa springgreen 00ff7f steelblue 4682b4 tan d2b48c teal 008080 thistle d8bfd8
tomato ff6347 turquoise 40e0d0 violet ee82ee wheat f5deb3 white ffffff whitesmoke f5f5f5 yellow ffff00
yellowgreen 9acd32""".split()
COLOUR_NAMES = {_NAMES[i]: "#" + _NAMES[i + 1] for i in range(0, len(_NAMES), 2)}


def colour(value, what: str = "color") -> str:
    """#rrggbb, or a standard colour name, -> #rrggbb."""
    v = str(value).strip().lower().replace(" ", "").replace("-", "")
    if v in COLOUR_NAMES:
        return COLOUR_NAMES[v]
    if _HEX.match(v):
        return v
    raise SpecError(f"{what} should be a colour like #2a2a2a or a colour name like steelblue")


class SpecError(ValueError):
    pass


def _num(v, name: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise SpecError(f"{name} should be a number, not {str(v)[:20]!r}")
    if v != v or v in (float("inf"), float("-inf")):
        raise SpecError(f"{name} should be an ordinary number")
    return float(v)


def size_of(aspect: str):
    return ASPECTS[aspect]


def canvas(raw) -> dict:
    """{"aspect", "paper_color", "paper_roughness", "seed"} -> checked canvas settings."""
    if not isinstance(raw, dict):
        raise SpecError('new_canvas needs an object like {"aspect": "square", "paper_color": "#ffffff", '
                        '"paper_roughness": 0.5, "seed": 7}')
    aspect = str(raw.get("aspect", "square")).lower()
    if aspect not in ASPECTS:
        raise SpecError("aspect should be square, portrait or landscape")
    colour_ = colour(raw.get("paper_color", "#ffffff"), "paper_color")
    rough = _num(raw.get("paper_roughness", 0.5), "paper_roughness")
    seed = raw.get("seed", 1)
    seed = int(_num(seed, "seed")) if not isinstance(seed, int) or isinstance(seed, bool) else seed
    return {"aspect": aspect, "paper_color": colour_, "paper_roughness": max(0.0, min(1.0, rough)),
            "seed": abs(seed) % 2_000_000_000}


def stroke(raw, aspect: str = "square") -> dict:
    """One stroke -> a checked stroke with every setting filled in. Points are clamped to the canvas."""
    if not isinstance(raw, dict):
        raise SpecError('a stroke is an object like {"points": [[100,100,0.4],[300,120,0.7]], "tool": "pencil"}')
    tool = str(raw.get("tool", "pencil")).lower().strip()
    tool = ALIASES.get(tool, tool)
    if tool not in TOOLS:
        raise SpecError(f"tool should be one of {', '.join(TOOLS)}")
    pts = raw.get("points")
    if not isinstance(pts, list) or not pts:
        raise SpecError("points should be a list of [x, y] or [x, y, pressure]")
    if len(pts) > MAX_POINTS:
        raise SpecError(f"a stroke can have at most {MAX_POINTS} points; split it into several strokes")
    w, h = ASPECTS[aspect]
    clean = []
    for p in pts:
        if not isinstance(p, (list, tuple)) or len(p) not in (2, 3):
            raise SpecError("each point should be [x, y] or [x, y, pressure], for example [120, 340, 0.6]")
        x, y = _num(p[0], "x"), _num(p[1], "y")
        pr = _num(p[2], "pressure") if len(p) == 3 else 0.5
        clean.append([round(min(max(x, 0.0), w), 2), round(min(max(y, 0.0), h), 2), round(min(max(pr, 0.0), 1.0), 3)])
    colour_ = colour(raw.get("color", raw.get("colour", "#222222")))
    size = _num(raw.get("size", DEFAULT_SIZE[tool]), "size")
    opacity = _num(raw.get("opacity", DEFAULT_OPACITY[tool]), "opacity")
    given = raw.get("params") or {}
    if not isinstance(given, dict):
        raise SpecError("params should be an object like {\"grain\": 0.7}")
    given = dict(given)
    grade = given.pop("grade", raw.get("grade"))
    if grade is not None:
        if tool != "pencil":
            raise SpecError("only the pencil has grades (9H to 9B)")
        given["hardness"] = grade_hardness(grade)
    known = {**COMMON, **PARAMS[tool]}
    unknown = [k for k in given if k not in known]
    if unknown:
        raise SpecError(f"{tool} doesn't have a setting called {unknown[0]!r}; it has {', '.join(sorted(known))}")
    params = {}
    for k, (lo, hi, default) in known.items():
        params[k] = round(min(max(_num(given.get(k, default), k), lo), hi), 4)
    out = {"points": clean, "tool": tool, "color": colour_, "size": round(min(max(size, 0.3), 200.0), 3),
           "opacity": round(min(max(opacity, 0.0), 1.0), 4), "params": params}
    if grade is not None:
        out["grade"] = str(grade).strip().upper()
    return out


def drawing(raw) -> dict:
    """A whole drawing read back from a file: canvas plus strokes, checked again before it's drawn."""
    if not isinstance(raw, dict):
        raise SpecError("not a drawing")
    c = canvas(raw.get("canvas", {}))
    strokes = raw.get("strokes", [])
    if not isinstance(strokes, list) or len(strokes) > MAX_STROKES:
        raise SpecError("too many strokes")
    return {"canvas": c, "strokes": [stroke(s, c["aspect"]) for s in strokes]}
