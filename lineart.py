"""Turn an image into line art for rainbow scratch paper.

Outputs (in --out, default ./output):
  <name>_lines.png    black lines on white, to print and trace
  <name>_preview.png  rainbow lines on black, roughly what the scratched sheet looks like

Line sources (--mode):
  edges    Canny on brightness + colour, after heavy smoothing (default; straight,
           continuous outlines, best for rendered Minecraft art)
  regions  outlines between quantised colour areas (wobbly on gradients; try
           for flat cartoon art)
  xdog     ink-style dark lines only (sparse, very clean)

Example:
  python lineart.py input/minecraft-key-art.jpg --detail 0.6
"""
import argparse
from pathlib import Path

import cv2
import numpy as np


def simplify(img, passes):
    """Edge-preserving smoothing: flattens textures but keeps block edges."""
    out = img
    for _ in range(passes):
        out = cv2.bilateralFilter(out, 9, 40, 7)
    return out


def region_lines(img, colors, min_region):
    """Quantise colours, majority-filter specks away, draw lines where regions meet."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    data = lab.reshape(-1, 3).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    cv2.setRNGSeed(1)
    _, labels, _ = cv2.kmeans(data, colors, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    labels = labels.reshape(img.shape[:2])

    # Majority filter: each pixel takes the most common label around it.
    k = max(3, int(round(np.sqrt(min_region))) | 1)
    votes = np.stack([cv2.boxFilter((labels == i).astype(np.float32), -1, (k, k))
                      for i in range(colors)])
    labels = votes.argmax(0)

    edge = np.zeros(labels.shape, bool)
    edge[:, 1:] |= labels[:, 1:] != labels[:, :-1]
    edge[1:, :] |= labels[1:, :] != labels[:-1, :]
    return edge


def edge_lines(img, detail):
    """Canny on brightness and on both colour channels; detail 0..1 (higher = more lines).

    Hysteresis keeps edges continuous, and checking colour catches outlines
    between equally bright blocks (green leaves against grey stone)."""
    high = 200 - detail * 140
    low = high * 0.4
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    mask = np.zeros(img.shape[:2], bool)
    for c in range(3):
        ch = lab[:, :, c]
        if c:
            ch = cv2.normalize(ch, None, 0, 255, cv2.NORM_MINMAX)
        mask |= cv2.Canny(ch, low, high, L2gradient=True) > 0
    return mask


def xdog_lines(img, detail):
    """Extended difference of Gaussians; detail 0..1 (higher = more lines)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    sigma = 1.2
    g1 = cv2.GaussianBlur(gray, (0, 0), sigma)
    g2 = cv2.GaussianBlur(gray, (0, 0), sigma * 1.6)
    dog = g1 - 0.99 * g2
    # Lower threshold = fewer, stronger lines.
    eps = -0.004 - (1 - detail) * 0.03
    return dog < eps


def thin(mask):
    """Zhang-Suen thinning down to 1-px centre lines (mask: uint8 0/255)."""
    img = (mask > 0).astype(np.uint8)
    while True:
        changed = False
        for step in (0, 1):
            p = np.pad(img, 1)
            n = [p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:], p[2:, 2:],    # P2..P5
                 p[2:, 1:-1], p[2:, :-2], p[1:-1, :-2], p[:-2, :-2]]  # P6..P9
            b = sum(n)
            a = sum(((n[i] == 0) & (n[(i + 1) % 8] == 1)) for i in range(8))
            if step == 0:
                c = (n[0] * n[2] * n[4] == 0) & (n[2] * n[4] * n[6] == 0)
            else:
                c = (n[0] * n[2] * n[6] == 0) & (n[0] * n[4] * n[6] == 0)
            remove = (img == 1) & (b >= 2) & (b <= 6) & (a == 1) & c
            if remove.any():
                img[remove] = 0
                changed = True
        if not changed:
            return img * 255


def clean(mask, min_len, width):
    mask = mask.astype(np.uint8) * 255
    # Close small gaps so lines are continuous.
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    # Even single-pixel centre lines, then re-thicken to a uniform width.
    mask = thin(mask)
    n, cc, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_len
    mask = np.where(keep[cc], 255, 0).astype(np.uint8)
    if width > 1:
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (width, width)))
    return mask > 0


def rainbow(h, w):
    """Diagonal rainbow like typical scratch paper."""
    yy, xx = np.mgrid[0:h, 0:w]
    hue = ((xx + yy) / (w + h) * 179).astype(np.uint8)
    hsv = np.dstack([hue, np.full_like(hue, 220), np.full_like(hue, 255)])
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("image")
    p.add_argument("--out", default="output")
    p.add_argument("--mode", choices=["edges", "regions", "xdog"], default="edges")
    p.add_argument("--width", type=int, default=1600, help="working/output width in px")
    p.add_argument("--colors", type=int, default=12, help="colour regions (more = more outlines)")
    p.add_argument("--detail", type=float, default=0.5, help="edges/xdog detail 0..1 (more = more lines)")
    p.add_argument("--smooth", type=int, default=6, help="smoothing passes (more = fewer texture lines)")
    p.add_argument("--min-region", type=int, default=150, help="regions mode: px; smaller colour specks are merged")
    p.add_argument("--min-len", type=int, default=40, help="px; shorter line fragments are dropped")
    p.add_argument("--line", type=int, default=3, help="line thickness in px")
    a = p.parse_args()

    img = cv2.imread(a.image)
    if img is None:
        raise SystemExit(f"Can't read {a.image}")
    scale = a.width / img.shape[1]
    img = cv2.resize(img, None, fx=scale, fy=scale,
                     interpolation=cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA)
    smooth = simplify(img, a.smooth)

    if a.mode == "edges":
        mask = edge_lines(smooth, a.detail)
    elif a.mode == "regions":
        mask = region_lines(smooth, a.colors, a.min_region)
    else:
        mask = xdog_lines(smooth, a.detail)
    mask = clean(mask, a.min_len, a.line)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(a.image).stem
    cv2.imwrite(str(out / f"{stem}_lines.png"), np.where(mask, 0, 255).astype(np.uint8))
    preview = np.zeros_like(img)
    preview[mask] = rainbow(*mask.shape)[mask]
    cv2.imwrite(str(out / f"{stem}_preview.png"), preview)
    print(f"Wrote {out / (stem + '_lines.png')} and {out / (stem + '_preview.png')}"
          f"  ({mask.mean() * 100:.1f}% of the sheet scratched)")


if __name__ == "__main__":
    main()
