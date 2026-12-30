"""Hand-placed vector line art of the Minecraft key art (coordinates = source pixels, 1115x627).

Run:  python handdrawn.py
Writes output/handdrawn.svg (print this), output/handdrawn_lines.png,
output/handdrawn_preview.png (rainbow on black) and work/handdrawn_check.png
(lines over the faded original, for alignment).
"""
from pathlib import Path

import cv2
import numpy as np

W, H = 1115, 627
# (kind, points, weight)  kind: "poly" (closed, filled white so it hides what is
# behind it) or "line" (open). Shapes are drawn in order: background first.
SHAPES = []


def rect(x0, y0, x1, y1, w=2):
    SHAPES.append(("poly", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], w))


def poly(pts, w=2):
    SHAPES.append(("poly", pts, w))


def line(pts, w=2):
    SHAPES.append(("line", pts, w))


def grass_block(x0, y0, x1, y1, w=2):
    """Block outline plus the jagged grass edge a few px below the top."""
    rect(x0, y0, x1, y1, w)
    g = y0 + max(4, (y1 - y0) // 7)
    step = max(4, (x1 - x0) // 8)
    pts, x, down = [(x0, g)], x0, True
    while x + step < x1:
        x += step
        pts += [(x, g if down else g + 3), (x, g + 3 if down else g)]
        down = not down
    pts.append((x1, pts[-1][1]))
    line(pts, 1)



# ---------------------------------------------------------------- cave arch
grass_block(442, 186, 484, 226)
grass_block(528, 171, 574, 215)
grass_block(574, 171, 620, 215)
grass_block(620, 184, 665, 217)
grass_block(482, 215, 528, 259)
rect(528, 215, 574, 259)
rect(574, 225, 620, 259)
grass_block(620, 215, 665, 259)
grass_block(665, 228, 703, 269)
rect(442, 226, 482, 277)
rect(442, 277, 486, 319)
rect(486, 277, 530, 319)
rect(447, 319, 488, 361)
rect(607, 294, 647, 327)
rect(653, 280, 697, 298)
# dark cave mouth behind the heroes
line([(488, 361), (488, 330), (530, 319), (530, 300), (560, 285), (600, 285),
      (607, 294), (607, 327), (647, 327), (650, 360), (663, 357)], 3)
# right-hand pillar under the pig
grass_block(663, 357, 707, 400)
grass_block(707, 357, 751, 400)
rect(663, 400, 707, 440)

# ---------------------------------------------------------------- players + mobs
# Traced from the picture (trace_mobs.py), drawn back to front over the scenery.
from trace_mobs import trace_all  # noqa: E402

for _name, _d in trace_all().items():
    for _pts in _d["outline"]:
        poly(_pts, 2)
    for _pts in _d["inner"]:
        line(_pts, 1)


# ---------------------------------------------------------------- render
def main():
    out, work = Path("output"), Path("work")
    out.mkdir(exist_ok=True)
    work.mkdir(exist_ok=True)

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
           f'width="{W * 2}" height="{H * 2}"><rect width="100%" height="100%" fill="white"/>'
           '<g fill="none" stroke="black" stroke-linejoin="round" stroke-linecap="round">']
    for kind, pts, w in SHAPES:
        p = " ".join(f"{x},{y}" for x, y in pts)
        if kind == "poly":
            svg.append(f'<polygon points="{p}" fill="white" stroke-width="{w}"/>')
        else:
            svg.append(f'<polyline points="{p}" stroke-width="{w}"/>')
    svg.append("</g></svg>")
    (out / "handdrawn.svg").write_text("\n".join(svg), encoding="utf-8")

    s = 2  # raster scale
    mask = np.zeros((H * s, W * s), np.uint8)
    for kind, pts, w in SHAPES:
        a = (np.array(pts, np.float32) * s * 16).astype(np.int32)
        if kind == "poly":
            cv2.fillPoly(mask, [a], 0, cv2.LINE_AA, shift=4)  # hide what's behind
        cv2.polylines(mask, [a], kind == "poly", 255, w * s, cv2.LINE_AA, shift=4)
    cv2.imwrite(str(out / "handdrawn_lines.png"), 255 - mask)

    yy, xx = np.mgrid[0:H * s, 0:W * s]
    hue = ((xx + yy) / ((W + H) * s) * 179).astype(np.uint8)
    rb = cv2.cvtColor(np.dstack([hue, np.full_like(hue, 220), np.full_like(hue, 255)]), cv2.COLOR_HSV2BGR)
    cv2.imwrite(str(out / "handdrawn_preview.png"), (rb * (mask[..., None] / 255)).astype(np.uint8))

    src = cv2.resize(cv2.imread("input/minecraft-key-art.jpg"), (W * s, H * s))
    check = (src * 0.45 + 140).astype(np.uint8)
    check[mask > 128] = (0, 0, 255)
    cv2.imwrite(str(work / "handdrawn_check.png"), check)
    print(f"{len(SHAPES)} shapes -> output/handdrawn.svg")


if __name__ == "__main__":
    main()
