"""Trace exact outlines of the players and mobs in the key art.

For each character: GrabCut separates it from the background inside a box,
the silhouette becomes a straight-edged polygon, and real edges inside the
silhouette (faces, limbs, body parts) are kept from Canny.

Run:  python trace_mobs.py            -> work/mobs/<name>.png check images
      (imported by handdrawn.py for the final drawing)
"""
from pathlib import Path

import cv2
import numpy as np

SRC = "input/minecraft-key-art.jpg"
UP = 3  # work at 3x so outlines are smooth when printed

# name: rough hand-placed outline in source pixels (within a few px of the real
# edge). GrabCut only decides the narrow band around it. Listed back to front.
MOBS = {
    "pig": [(649, 303), (683, 300), (696, 307), (718, 320), (721, 330), (719, 357),
            (706, 358), (703, 345), (698, 358), (684, 358), (678, 345), (672, 358),
            (660, 358), (655, 345), (651, 335)],
    "creeper": [(401, 321), (434, 321), (435, 345), (431, 350), (433, 385), (437, 388),
                (437, 398), (401, 398), (400, 390), (404, 385), (404, 350), (402, 345)],
    "skeleton": [(239, 396), (265, 396), (266, 408), (270, 402), (275, 400), (282, 430),
                 (278, 455), (270, 462), (270, 495), (262, 497), (260, 460), (252, 460),
                 (252, 497), (245, 497), (245, 460), (241, 458), (241, 450), (246, 448),
                 (246, 425), (239, 420)],
    "zombie": [(838, 388), (869, 388), (870, 420), (887, 420), (890, 430), (885, 465),
               (870, 466), (871, 503), (858, 503), (858, 480), (845, 485), (820, 490),
               (816, 480), (838, 465), (840, 430), (825, 432), (815, 426), (822, 418),
               (838, 420)],
    "rabbit": [(991, 380), (996, 378), (1002, 386), (1006, 378), (1011, 380), (1007, 400),
               (1015, 407), (1028, 415), (1030, 430), (1000, 432), (985, 425), (980, 412),
               (977, 400), (989, 392)],
    "sheep": [(385, 438), (430, 437), (444, 441), (456, 443), (458, 478), (450, 480),
              (440, 498), (440, 523), (420, 524), (418, 505), (410, 507), (403, 500),
              (390, 490), (383, 470)],
    # Steve + Alex overlap, so they are one cut-out; the edge between them comes
    # from the inner edges.
    "heroes": [(441, 392), (447, 387), (480, 416), (488, 417), (510, 416), (511, 384),
               (513, 382), (559, 390), (563, 393), (563, 422), (574, 426), (577, 420),
               (577, 396), (583, 391), (625, 391), (628, 396), (628, 440), (652, 441),
               (657, 428), (651, 420), (644, 411), (645, 404), (650, 401), (672, 416),
               (684, 427), (687, 445), (690, 462), (690, 488), (682, 489), (678, 470),
               (676, 465), (668, 479), (630, 479), (630, 505), (625, 520), (610, 522),
               (610, 560), (583, 562), (583, 503), (581, 480), (548, 479), (546, 518),
               (534, 518), (531, 497), (509, 539), (487, 531), (490, 521), (512, 479),
               (510, 440), (490, 432), (470, 434), (457, 432), (458, 424), (441, 396)],
    "chicken": [(650, 528), (680, 528), (680, 540), (693, 532), (708, 538), (705, 551),
                (682, 558), (682, 590), (675, 600), (668, 605), (660, 602), (657, 610),
                (643, 610), (645, 598), (640, 590), (640, 560), (630, 555), (617, 552),
                (618, 540), (640, 548), (650, 548)],
}


def _box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


# Hand-placed inner lines for mobs whose insides are too dark or blurry to trace;
# these replace the traced inner edges.
MANUAL_INNER = {
    "skeleton": [
        _box(247.5, 408.5, 252.5, 411.5), _box(259.5, 408.5, 264.5, 411.5),  # eyes
        _box(253.5, 411.5, 259.5, 414.5),                                     # nose
        _box(248, 415, 265, 417.5),                                           # mouth
        [(240.5, 421), (266, 421)],                                           # jaw line
        _box(250, 424, 262, 434),                                             # ribcage
        [(250, 427.5), (262, 427.5)], [(250, 431), (262, 431)],               # ribs
        [(256, 434), (256, 451)],                                             # spine
        [(262, 426), (277, 427)], [(262, 430), (277, 431)],                   # bow arm
        [(264, 433), (268, 446)], [(267, 432), (271, 445)],                   # other arm
        [(268, 401), (274, 405), (279, 414), (281, 423), (280, 437), (277, 447),
         (272, 453)],                                                         # bow back
        [(268, 404), (272, 407), (276, 415), (277, 423), (276, 436), (273, 446),
         (270, 451)],                                                         # bow belly
        [(268, 403), (270, 452)],                                             # bowstring
        _box(244.5, 451, 267.5, 458),                                         # pelvis
    ],
    "zombie": [
        _box(838, 405, 844, 409.5), _box(850, 405, 856, 409),                 # eyes
        [(837, 418), (870, 418)],                                             # chin
        [(840, 420), (840, 432)],                                             # near arm / shirt
        [(861, 419), (861, 457)],                                             # far arm / shirt
        [(862, 423), (887, 423)],                                             # sleeve
        [(838, 457), (866, 457)],                                             # belt line
        [(850, 460), (852, 484)],                                             # between legs
    ],
}


def bbox(poly, pad=10):
    a = np.array(poly)
    return (*(a.min(0) - pad), *(a.max(0) + pad))


def segment(img, poly, iters=6, inner=5, outer=6, grow=2):
    """GrabCut restricted to a band around the rough polygon (sizes in source px)."""
    rough = np.zeros(img.shape[:2], np.uint8)
    cv2.fillPoly(rough, [(np.array(poly) * UP).astype(np.int32)], 255)
    k = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r * UP + 1,) * 2)
    sure_fg = cv2.erode(rough, k(inner))
    maybe = cv2.dilate(rough, k(outer))
    mask = np.full(img.shape[:2], cv2.GC_BGD, np.uint8)
    mask[maybe > 0] = cv2.GC_PR_BGD
    mask[rough > 0] = cv2.GC_PR_FGD
    mask[sure_fg > 0] = cv2.GC_FGD
    bg, fg = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(img, mask, None, bg, fg, iters, cv2.GC_INIT_WITH_MASK)
    sil = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8) * 255
    # May shrink to the real edge, but never grow more than `grow` px past the guide.
    sil &= cv2.dilate(rough, k(grow)) if grow else rough
    # Keep the largest blob plus any big pieces (a held sword), smooth jaggies.
    sil = cv2.morphologyEx(sil, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    sil = cv2.morphologyEx(sil, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, cc, stats, _ = cv2.connectedComponentsWithStats(sil)
    if n > 1:
        big = stats[1:, cv2.CC_STAT_AREA].max()
        keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] > big * 0.08]
        sil = np.isin(cc, keep).astype(np.uint8) * 255
    return sil


def outline(sil, eps=1.2):
    """Silhouette -> list of straight-edged polygons (source-pixel coords)."""
    cs, _ = cv2.findContours(sil, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    polys = []
    for c in cs:
        if cv2.contourArea(c) < 60 * UP * UP:
            continue
        a = cv2.approxPolyDP(c, eps * UP, True).reshape(-1, 2) / UP
        polys.append([(round(x, 1), round(y, 1)) for x, y in a])
    return polys


def inner_edges(img, sil, detail=0.5):
    """Real edges inside the silhouette, as polylines (source-pixel coords)."""
    sm = img
    for _ in range(3):
        sm = cv2.bilateralFilter(sm, 9, 40, 7)
    lab = cv2.cvtColor(sm, cv2.COLOR_BGR2LAB)
    high = 200 - detail * 140
    e = np.zeros(sil.shape, np.uint8)
    for c in range(3):
        ch = lab[:, :, c] if c == 0 else cv2.normalize(lab[:, :, c], None, 0, 255, cv2.NORM_MINMAX)
        e |= cv2.Canny(ch, high * 0.4, high, L2gradient=True)
    inside = cv2.erode(sil, np.ones((3 * UP, 3 * UP), np.uint8))
    e &= inside
    e = cv2.morphologyEx(e, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    cs, _ = cv2.findContours(e, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    lines = []
    for c in cs:
        if cv2.arcLength(c, False) < 12 * UP:
            continue
        a = cv2.approxPolyDP(c, 1.0 * UP, False).reshape(-1, 2) / UP
        lines.append([(round(x, 1), round(y, 1)) for x, y in a])
    return lines


def trace_all(detail=0.5):
    img = cv2.imread(SRC)
    img = cv2.resize(img, None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC)
    out = {}
    for name, poly in MOBS.items():
        sil = segment(img, poly)
        inner = MANUAL_INNER.get(name) or inner_edges(img, sil, detail)
        out[name] = {"box": bbox(poly), "rough": poly, "sil": sil,
                     "outline": outline(sil), "inner": inner}
    return out


def main():
    Path("work/mobs").mkdir(parents=True, exist_ok=True)
    src = cv2.imread(SRC)
    s = 4
    for name, d in trace_all().items():
        x0, y0, x1, y1 = d["box"]
        crop = cv2.resize(src[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        crop = (crop * 0.5 + 120).astype(np.uint8)
        a = ((np.array(d["rough"]) - (x0, y0)) * s).astype(np.int32)
        cv2.polylines(crop, [a], True, (0, 200, 0), 1, cv2.LINE_AA)
        for pts in d["outline"]:
            a = ((np.array(pts) - (x0, y0)) * s).astype(np.int32)
            cv2.polylines(crop, [a], True, (0, 0, 255), 3, cv2.LINE_AA)
        for pts in d["inner"]:
            a = ((np.array(pts) - (x0, y0)) * s).astype(np.int32)
            cv2.polylines(crop, [a], False, (255, 0, 0), 2, cv2.LINE_AA)
        cv2.imwrite(f"work/mobs/{name}.png", crop)
        print(name, len(d["outline"]), "outline(s),", len(d["inner"]), "inner lines")


if __name__ == "__main__":
    main()
