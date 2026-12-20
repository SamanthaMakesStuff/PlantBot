"""The medium's command line, used by the main program (it never imports numpy or Pillow itself).

    art/.venv/bin/python art/medium_cli.py --check
    art/.venv/bin/python art/medium_cli.py render drawing.json final.png [--look look.png] [--region x0,y0,x1,y1] [--grid]
        prints a JSON summary of the canvas
    art/.venv/bin/python art/medium_cli.py thumb final.png thumb.png [longest side, default 320]
    art/.venv/bin/python art/medium_cli.py sheet out.png thumb1.png thumb2.png ...   a contact sheet of thumbnails
    art/.venv/bin/python art/medium_cli.py chart chart.json out.png          their soil chart
    art/.venv/bin/python art/medium_cli.py reference NAME out.png
    art/.venv/bin/python art/medium_cli.py compare reference.png attempt.png      prints a JSON list of plain words
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

try:
    from PIL import Image
    from medium import chart, look as looking, workshop
    from medium.canvas import Canvas
    from plantagent import drawspec
except ImportError as e:  # pragma: no cover
    print(f"The drawing medium needs numpy and Pillow ({e}). Run: bash art/setup.sh", file=sys.stderr)
    sys.exit(3)


def main(argv) -> int:
    args = argv[1:]
    if args == ["--check"]:
        print("OK")
        return 0
    try:
        if args and args[0] == "render" and len(args) >= 3:
            spec = drawspec.drawing(json.loads(Path(args[1]).read_text(encoding="utf-8")))
            canvas = Canvas(spec["canvas"])
            canvas.draw(spec["strokes"])
            img = canvas.image()
            img.save(args[2], "PNG")
            if "--look" in args:
                region = None
                if "--region" in args:
                    region = [float(v) for v in args[args.index("--region") + 1].split(",")][:4]
                looking.look(canvas, img, region, "--grid" in args).save(args[args.index("--look") + 1], "PNG")
            sm = looking.summary(canvas)
            sm["words"] = looking.summary_words(sm)
            print(json.dumps(sm))
            return 0
        if args and args[0] == "chart" and len(args) == 3:
            chart.draw_chart(chart.check(json.loads(Path(args[1]).read_text(encoding="utf-8")))).save(args[2], "PNG")
            return 0
        if args and args[0] == "sheet" and 3 <= len(args) <= 14:
            thumbs = []
            for p in args[2:]:
                with Image.open(p) as im:
                    im = im.convert("RGB")
                    im.thumbnail((300, 300), Image.LANCZOS)
                    thumbs.append(im.copy())
            cols = min(3, len(thumbs))
            rows = (len(thumbs) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * 310 + 10, rows * 310 + 10), (255, 255, 255))
            for n, im in enumerate(thumbs):
                sheet.paste(im, (10 + (n % cols) * 310, 10 + (n // cols) * 310))
            sheet.save(args[1], "PNG")
            return 0
        if args and args[0] == "thumb" and len(args) in (3, 4):
            side = max(16, min(4096, int(args[3]))) if len(args) == 4 else 320  # 4th: the longest side wanted
            im = Image.open(args[1])
            if im.mode not in ("RGB", "RGBA", "L"):
                im = im.convert("RGB")  # a museum's JPEG can be CMYK, which PNG can't hold
            im.thumbnail((side, side), Image.LANCZOS)
            im.save(args[2], "PNG")
            return 0
        if args and args[0] == "reference" and len(args) == 3:
            ref = workshop.reference(args[1])
            if ref is None:
                print("null")
                return 0
            ref.save(args[2], "PNG")
            print('"ok"')
            return 0
        if args and args[0] == "compare" and len(args) == 3:
            print(json.dumps(workshop.compare(Image.open(args[1]), Image.open(args[2]))))
            return 0
    except (drawspec.SpecError, ValueError, KeyError, OSError) as e:
        print(f"Couldn't draw that: {e}", file=sys.stderr)
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
