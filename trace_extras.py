"""2D tracing of the things the block model doesn't cover: logo, water, flowers.

trace_extras() -> {name: {"fill": [polys], "lines": [polys]}} in picture pixels
(1115x627). "fill" outlines are closed and hide lines behind them.
Run directly to write work/extras_check.png.
"""
import cv2
import numpy as np

from trace_mobs import trace_all

IMG = "input/minecraft-key-art.jpg"


def _contours(mask, min_area, eps, mode=cv2.RETR_EXTERNAL):
    cs, _ = cv2.findContours(mask.astype(np.uint8), mode, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        if cv2.contourArea(c) < min_area:
            continue
        out.append(cv2.approxPolyDP(c, eps, True).reshape(-1, 2).astype(np.float32))
    return out


def trace_logo(img):
    x0, y0, x1, y1 = 305, 10, 840, 115
    crop = img[y0:y1, x0:x1]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    sat, val = hsv[..., 1].astype(int), hsv[..., 2].astype(int)
    logo = ((sat < 70) | (val < 70)).astype(np.uint8)          # sky is saturated blue
    logo = cv2.morphologyEx(logo, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.medianBlur(gray, 3)                             # drop the stone speckle
    face = ((gray > 150) & (logo > 0)).astype(np.uint8)        # light letter faces
    face = cv2.morphologyEx(face, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    face = cv2.morphologyEx(face, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    body = ((gray > 75) & (logo > 0)).astype(np.uint8)         # letters incl. their sides
    body = cv2.morphologyEx(body, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    off = np.array([x0, y0], np.float32)
    fill = [c + off for c in _contours(logo, 400, 1.0)]
    lines = [c + off for c in _contours(body, 30, 1.0, cv2.RETR_LIST)]
    lines += [c + off for c in _contours(face, 20, 1.0, cv2.RETR_LIST)]
    return {"fill": fill, "lines": lines}


def trace_water(img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    water = ((h >= 98) & (h <= 118) & (s > 150) & (v > 140)).astype(np.uint8)
    keep = np.zeros_like(water)
    keep[380:, :720] = 1                                        # waterfall + pond only
    water &= keep
    water = cv2.morphologyEx(water, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    water = cv2.morphologyEx(water, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    return {"fill": _contours(water, 600, 3.5), "lines": []}


def trace_flowers(img, avoid):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    white = (s < 45) & (v > 205)
    lilac = (h >= 120) & (h <= 160) & (s > 50) & (v > 170)
    fill = []
    for m in (white, lilac):
        m = (m & (avoid == 0)).astype(np.uint8)
        m[:120] = 0                                             # logo area
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        for c in _contours(m, 45, 1.0):
            x, y, w, hh = cv2.boundingRect(c.astype(np.int32))
            ci = c.astype(np.int32)
            solid = cv2.contourArea(ci) / max(cv2.contourArea(cv2.convexHull(ci)), 1)
            if max(w, hh) <= 40 and min(w, hh) >= 8 and max(w, hh) < 1.7 * min(w, hh) \
                    and solid > 0.7:                          # round, flower-sized blobs
                fill.append(c)
    return {"fill": fill, "lines": []}


def trace_extras():
    img = cv2.imread(IMG)
    avoid = np.zeros(img.shape[:2], np.uint8)
    for d in trace_all().values():
        for pts in d["outline"]:
            cv2.fillPoly(avoid, [np.array(pts, np.int32)], 1)
    avoid = cv2.dilate(avoid, np.ones((9, 9), np.uint8))
    return {"logo": trace_logo(img), "water": trace_water(img),
            "flowers": trace_flowers(img, avoid)}


if __name__ == "__main__":
    img = cv2.imread(IMG)
    S = 2
    out = cv2.resize((img * 0.45 + 140).astype(np.uint8), None, fx=S, fy=S)
    colours = {"logo": (0, 0, 255), "water": (255, 0, 0), "flowers": (0, 140, 0)}
    for name, d in trace_extras().items():
        for c in d["fill"]:
            cv2.polylines(out, [(c * S).astype(np.int32)], True, colours[name], 2)
        for c in d["lines"]:
            cv2.polylines(out, [(c * S).astype(np.int32)], True, colours[name], 1)
        print(name, len(d["fill"]), "outlines", len(d["lines"]), "lines")
    cv2.imwrite("work/extras_check.png", out)
