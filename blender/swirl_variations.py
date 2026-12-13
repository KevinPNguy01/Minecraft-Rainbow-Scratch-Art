"""Angular-swirl variations: number of arms, how tightly it winds (zoom), rotation, direction.
Writes the bare rainbow (bg_*.png) and the scratch-paper version (scratch_*.png) of each."""
import os
import cv2, numpy as np

OUT = 'output/swirls'
os.makedirs(OUT, exist_ok=True)
src = cv2.imread('input/gemini-lineart-noshade.jpg', 0)
img = cv2.resize(src, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
H, W = img.shape
m = cv2.GaussianBlur(np.clip(((255 - img).astype(np.float32) / 255 - 0.25) / 0.45, 0, 1), (3, 3), 0)[..., None]
y, x = np.mgrid[0:H, 0:W].astype(np.float32)
u, v = x / W, y / H
rng = np.random.default_rng(1)
grain = rng.normal(0, 6, (H, W, 1)).astype(np.float32)
coat = (np.full((H, W, 1), 14, np.float32) + rng.normal(0, 3, (H, W, 1)).astype(np.float32)
        + 7 * np.exp(-((x - W * 0.3) ** 2 + (y - H * 0.2) ** 2) / (2 * (W * 0.5) ** 2))[..., None])
CX, CY = 0.5, 0.62                          # swirl centre: the cave mouth
ang = np.arctan2(v - CY, (u - CX) * W / H) / (2 * np.pi)
rad = np.sqrt(((u - CX) * W / H) ** 2 + (v - CY) ** 2)


def brighten(rb, ymin=175):
    rb = rb * (255 / np.maximum(rb.max(2, keepdims=True), 1))
    Y = rb[..., :1] * 0.114 + rb[..., 1:2] * 0.587 + rb[..., 2:] * 0.299
    t = np.clip((ymin - Y) / np.maximum(255 - Y, 1), 0, 1)
    return np.clip(rb * (1 - t) + 255 * t + grain, 0, 255)


def swirl(arms, twist, rot=0.0, direction=1):
    """arms: rainbow repeats around the centre; twist: spiral turns per picture height (zoom);
    rot: rotation in degrees; direction: 1 or -1 (which way the arms curl)."""
    h = np.mod((ang - rot / 360.0) * arms + direction * rad * twist * arms, 1.0)
    hsv = np.dstack([(h * 179).astype(np.uint8), np.full((H, W), 235, np.uint8), np.full((H, W), 255, np.uint8)])
    return brighten(cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR).astype(np.float32))


SETS = {}
for arms in (5, 6, 7):
    for zname, tw in (("loose", 0.2), ("medium", 0.45), ("tight", 1.0), ("very_tight", 2.0)):
        SETS[f"arms{arms}_{zname}"] = (arms, tw, 0, 1)
for arms in (5, 7):
    for rot in (0, 18, 36, 54):
        SETS[f"arms{arms}_medium_rot{rot}"] = (arms, 0.45, rot, 1)
    SETS[f"arms{arms}_medium_reversed"] = (arms, 0.45, 0, -1)

thumbs = {}
for name, (arms, tw, rot, d) in SETS.items():
    rb = swirl(arms, tw, rot, d)
    cv2.imwrite(f'{OUT}/bg_{name}.png', rb.astype(np.uint8))
    sc = np.clip(coat * (1 - m) + rb * m, 0, 255).astype(np.uint8)
    cv2.imwrite(f'{OUT}/scratch_{name}.png', sc)
    t = cv2.resize(rb.astype(np.uint8), (436, 245), interpolation=cv2.INTER_AREA)
    lab = name.replace('_', ' ')
    cv2.putText(t, lab, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(t, lab, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    thumbs[name] = t


def sheet(names, cols, path):
    ts = [thumbs[n] for n in names]
    ts += [np.zeros_like(ts[0])] * (-len(ts) % cols)
    rows = [np.hstack(ts[i:i + cols]) for i in range(0, len(ts), cols)]
    cv2.imwrite(path, np.vstack(rows))


sheet([f"arms{a}_{z}" for a in (5, 6, 7) for z in ("loose", "medium", "tight", "very_tight")], 4,
      f'{OUT}/_sheet_arms_and_zoom.png')
sheet([f"arms{a}_medium_{r}" for a in (5, 7) for r in ("rot0", "rot18", "rot36", "rot54", "reversed")], 5,
      f'{OUT}/_sheet_rotation.png')
