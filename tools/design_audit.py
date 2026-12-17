"""List the design values found in the Figma SVG exports.

Usage:  python tools/design_audit.py <folder or .svg file> [...]  > design_audit.md

Figma outlined the text, so fonts, sizes and weights are not in the SVGs; this script
reports that instead of guessing. Colors, gradients and opacities are exact.
"""
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HEX = re.compile(r'(fill|stroke|stop-color|flood-color)\s*[=:]\s*"?(#[0-9A-Fa-f]{3,8})\b')
OPACITY = re.compile(r'\b(?:fill-|stroke-|stop-)?opacity="([0-9.]+)"')
CHECKS = {
    "text elements": re.compile(r"<text\b"),
    "font attributes": re.compile(r"font-(family|size|weight)"),
    "rx/ry corner radii": re.compile(r'\br[xy]="'),
    "filters (shadows/blur)": re.compile(r"<filter\b"),
    "embedded raster images": re.compile(r"<image\b"),
}
NEAR = 3  # colors within 3 per RGB channel count as the same color


def norm(c):
    c = c.upper()
    if len(c) == 4:
        c = "#" + "".join(ch * 2 for ch in c[1:])
    return c[:7]  # alpha goes to the opacity list


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def merge(counts):
    """Group near-duplicate colors under the most used one. Returns {kept: [merged...]}."""
    groups = {}
    for color, _ in counts.most_common():
        for kept in groups:
            if max(abs(a - b) for a, b in zip(rgb(color), rgb(kept))) <= NEAR:
                groups[kept].append(color)
                break
        else:
            groups[color] = []
    return groups


def main(paths):
    files = sorted(f for p in map(Path, paths) for f in ([p] if p.is_file() else p.rglob("*.svg")))
    assert files, f"no .svg files in {paths}"
    total = Counter()
    used_in = defaultdict(set)
    opacities = Counter()
    checks = Counter()
    for f in files:
        s = f.read_text(encoding="utf-8", errors="replace")
        for _, c in HEX.findall(s):
            c = norm(c)
            total[c] += 1
            used_in[c].add(f.stem)
        opacities.update(OPACITY.findall(s))
        for name, rx in CHECKS.items():
            if rx.search(s):
                checks[name] += 1

    print(f"# Design audit\n\n{len(files)} SVG files, {len(total)} unique colors.\n")
    print("## What the SVGs contain\n")
    for name in CHECKS:
        print(f"- {name}: in {checks[name]} of {len(files)} files")
    print("\n## Colors (near-duplicates merged)\n")
    print("| Color | Uses | Screens | Merged in |\n|---|---|---|---|")
    for kept, merged in sorted(merge(total).items(), key=lambda kv: -sum(total[c] for c in [kv[0], *kv[1]])):
        uses = sum(total[c] for c in [kept, *merged])
        screens = set().union(*(used_in[c] for c in [kept, *merged]))
        print(f"| `{kept}` | {uses} | {len(screens)} | {', '.join(merged) or '-'} |")
    print("\n## Opacity values\n")
    print(", ".join(f"{v} ({n})" for v, n in sorted(opacities.items(), key=lambda kv: float(kv[0]))))


def _selfcheck():
    assert norm("#abc") == "#AABBCC" and norm("#11223344") == "#112233"
    from collections import Counter as C
    g = merge(C({"#F4F5F7": 5, "#F4F5F8": 1, "#000000": 2}))
    assert g == {"#F4F5F7": ["#F4F5F8"], "#000000": []}, g


if __name__ == "__main__":
    _selfcheck()
    main(sys.argv[1:] or ["."])
