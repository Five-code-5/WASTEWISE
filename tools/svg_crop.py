"""Cut one illustration out of a Figma SVG export, as its own file.

Keeps every shape whose outline lies inside the box (x y w h, in design pixels),
drops shapes drawn in any --skip color (text, buttons on top of the art), and copies
the gradients/clip paths they use. The result's viewBox is the box itself.

    python tools/svg_crop.py "<design.svg>" out.svg 760 100 632 150 --skip "#15382A,white"
    python tools/svg_crop.py "<design.svg>" - 760 100 632 150 --list     # show what is inside
"""
import argparse
import re
import sys

NUM = re.compile(r"-?\d*\.?\d+(?:e-?\d+)?")
TOK = re.compile(r"[MLCHVZQSAmlchvzqsa]|-?\d*\.?\d+(?:e-?\d+)?")
ELEMENT = re.compile(r"<(path|rect|circle|ellipse|line|g|/g|image)\b[^>]*?(/?)>", re.S)


def path_points(d):
    """(x, y) points of an absolute-coordinate path (Figma exports absolute commands)."""
    pts, cmd, vals, x, y = [], "", [], 0.0, 0.0
    for t in TOK.findall(d) + ["Z"]:
        if t.isalpha():
            if cmd in ("M", "L", "C", "Q", "S"):
                pts += list(zip(vals[0::2], vals[1::2]))
                if len(vals) >= 2:
                    x, y = vals[-2], vals[-1]
            elif cmd == "H":
                pts += [(v, y) for v in vals]
                x = vals[-1] if vals else x
            elif cmd == "V":
                pts += [(x, v) for v in vals]
                y = vals[-1] if vals else y
            elif cmd == "A":
                for i in range(0, len(vals) - 6, 7):
                    pts.append((vals[i + 5], vals[i + 6]))
            elif cmd and cmd.islower() and cmd != "z":
                raise ValueError("relative path commands are not supported")
            cmd, vals = t, []
        else:
            vals.append(float(t))
    return pts


def attr(tag, name):
    m = re.search(r'\s' + re.escape(name) + r'="([^"]*)"', tag)
    return m.group(1) if m else None


def bbox(tag):
    kind = tag[1:].split()[0].rstrip("/>")
    if kind == "path":
        pts = path_points(attr(tag, "d") or "")
    elif kind == "rect":
        x, y = float(attr(tag, "x") or 0), float(attr(tag, "y") or 0)
        pts = [(x, y), (x + float(attr(tag, "width")), y + float(attr(tag, "height")))]
    elif kind in ("circle", "ellipse"):
        cx, cy = float(attr(tag, "cx")), float(attr(tag, "cy"))
        rx = float(attr(tag, "r") or attr(tag, "rx")); ry = float(attr(tag, "r") or attr(tag, "ry"))
        pts = [(cx - rx, cy - ry), (cx + rx, cy + ry)]
    elif kind == "line":
        pts = [(float(attr(tag, "x1")), float(attr(tag, "y1"))), (float(attr(tag, "x2")), float(attr(tag, "y2")))]
    else:
        return None
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    sw = float(attr(tag, "stroke-width") or 0) / 2 if attr(tag, "stroke") else 0
    return min(xs) - sw, min(ys) - sw, max(xs) + sw, max(ys) + sw


def colors(tag):
    return {(v or "").lower() for v in (attr(tag, "fill"), attr(tag, "stroke"))} - {"", "none"}


def inside(b, box, slack=0.5):
    x, y, w, h = box
    return b[0] >= x - slack and b[1] >= y - slack and b[2] <= x + w + slack and b[3] <= y + h + slack


def crop(svg, x, y, w, h, skip=(), listing=False, slack=0.5, skip_boxes=()):
    defs = "\n".join(re.findall(r"<(?:linearGradient|radialGradient|clipPath|filter)\b.*?</(?:linearGradient|radialGradient|clipPath|filter)>", svg, re.S))
    kept = []
    for m in ELEMENT.finditer(svg):
        tag = m.group(0)
        if m.group(1) in ("g", "/g", "image"):
            continue  # flatten groups; Figma puts the real styling on each shape
        if 'transform="' in tag:
            continue  # rotated text/shapes: not used for art in these exports
        b = bbox(tag)
        if not b or b[0] < x - slack or b[1] < y - slack or b[2] > x + w + slack or b[3] > y + h + slack:
            continue
        if colors(tag) & skip or any(inside(b, sb) for sb in skip_boxes):
            continue
        if listing:
            print(f"{m.group(1):6} {','.join(sorted(colors(tag))):24} x {b[0]:7.1f}-{b[2]:7.1f}  y {b[1]:7.1f}-{b[3]:7.1f}")
        if not tag.endswith("/>"):
            close = svg.find("</" + m.group(1) + ">", m.end())
            tag = svg[m.start():close + len(m.group(1)) + 3]
        kept.append(tag)
    used = set(re.findall(r"url\(#([^)]+)\)", "".join(kept)))
    defs = "\n".join(d for d in re.findall(r"<(?:linearGradient|radialGradient|clipPath|filter)\b.*?</(?:linearGradient|radialGradient|clipPath|filter)>", defs, re.S)
                     if attr(d, "id") in used)
    body = "\n".join(kept)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}" height="{h:g}" viewBox="{x:g} {y:g} {w:g} {h:g}" fill="none">\n'
            f"<defs>\n{defs}\n</defs>\n{body}\n</svg>\n"), len(kept)


def _selfcheck():
    assert path_points("M1 2L3 4H5V6Z") == [(1, 2), (3, 4), (5, 4), (5, 6)]
    svg = '<svg><path d="M10 10H20V20H10Z" fill="#AAA"/><path d="M0 0H90V90Z" fill="#BBB"/><path d="M12 12H14V14Z" fill="#15382A"/></svg>'
    out, n = crop(svg, 5, 5, 20, 20, skip={"#15382a"})
    assert n == 1 and "#AAA" in out and "#BBB" not in out, out


if __name__ == "__main__":
    _selfcheck()
    p = argparse.ArgumentParser()
    p.add_argument("src"); p.add_argument("out")
    p.add_argument("box", nargs=4, type=float)
    p.add_argument("--skip", default="", help="comma separated colors to leave out")
    p.add_argument("--list", action="store_true")
    p.add_argument("--skip-box", action="append", default=[], help="x,y,w,h: leave out shapes inside this box")
    a = p.parse_args()
    text = open(a.src, encoding="utf-8").read()
    result, n = crop(text, *a.box, skip={c.strip().lower() for c in a.skip.split(",") if c.strip()}, listing=a.list,
                     skip_boxes=[tuple(map(float, b.split(","))) for b in a.skip_box])
    if a.out != "-":
        open(a.out, "w", encoding="utf-8").write(result)
    print(f"{n} shapes kept", file=sys.stderr)
