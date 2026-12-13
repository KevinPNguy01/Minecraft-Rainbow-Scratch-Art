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


def eye(x0, y0, x1, y1):
    rect(x0, y0, x1, y1, 1)
    mx = (x0 + x1) // 2
    line([(mx, y0), (mx, y1)], 1)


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

HAND_DRAWN_HEROES = False  # the earlier eyeballed Steve/Alex, kept for reference
# ---------------------------------------------------------------- Steve (eyeballed)
if HAND_DRAWN_HEROES:
  # head (slightly tilted)
poly([(509, 383), (564, 389), (563, 437), (508, 432)])
line([(510, 404), (520, 405), (520, 402), (552, 405), (552, 409), (563, 410)])  # hairline
eye(515, 406, 530, 414)
eye(536, 409, 551, 417)
rect(527, 419, 538, 427, 1)                                      # nose
line([(517, 428), (527, 427), (527, 431), (539, 432), (539, 428), (552, 430)], 1)  # beard
# torso
poly([(508, 433), (563, 437), (566, 480), (512, 478)])
line([(527, 434), (536, 446), (545, 436)], 1)                    # collar
# arm raised to the sword
poly([(509, 437), (470, 420), (463, 432), (508, 452)])
# legs
poly([(512, 478), (540, 480), (520, 520), (518, 537), (492, 533), (496, 512)])
line([(493, 520), (519, 524)])                                   # shoe line
poly([(540, 480), (566, 480), (560, 503), (536, 500)])
# sword
poly([(437, 386), (446, 382), (490, 421), (484, 429)])
line([(475, 410), (468, 422)], 3)                                # hilt guard
line([(484, 424), (493, 433)], 3)                                # handle

# ---------------------------------------------------------------- Alex
poly([(577, 397), (627, 397), (627, 448), (578, 448)])           # head
line([(577, 418), (584, 418), (584, 410), (612, 410), (612, 416), (627, 416)])  # hair fringe
eye(588, 421, 599, 428)
eye(606, 421, 617, 428)
rect(597, 434, 609, 439, 1)                                      # mouth
poly([(580, 448), (628, 448), (630, 500), (583, 500)])           # torso
line([(592, 448), (596, 470), (612, 470), (615, 448)], 1)        # shirt collar/patch
poly([(576, 444), (546, 446), (545, 475), (578, 475)])           # arm toward Steve
poly([(628, 444), (668, 447), (668, 478), (630, 478)])           # pickaxe arm
poly([(583, 500), (608, 500), (606, 560), (583, 560)])           # leg
line([(583, 535), (606, 535)])                                   # shoe
poly([(608, 500), (630, 500), (627, 520), (608, 520)])           # back leg
# pickaxe
line([(652, 470), (683, 418)], 4)                                # handle
poly([(645, 404), (660, 398), (690, 418), (697, 470), (688, 474), (681, 428)])  # head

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
