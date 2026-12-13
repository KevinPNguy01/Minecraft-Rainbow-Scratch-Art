"""Fit a level camera and a unit block grid to the blocks seen in the key art.

The camera is fitted on the cave-arch blocks only (the clearest, unit-sized
blocks). Free parameters: focal length F, vanishing point (VPX, VPY) and the
grid's offset from the camera (OX, OY, OZ). For each setting every arch block is
snapped to its best whole-number cell, and the fit scores how far the snapped
front faces land from where they are in the picture (pixels).
Then every block in blocks.py (any size or kind) is snapped onto that grid.

Run:  python blender/fit_grid.py   -> blender/grid.json
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from blocks import BLOCKS  # noqa: E402

W, H = 1115, 627


def snap_block(b, F, VPX, VPY, OX, OY, OZ):
    """Best cell for one block -> (i, j, k, wide, tall, error_px, predicted rect).

    (i, j, k) is the lower-left-front cell of the block's front face."""
    u0, v0, u1, v1, n = b[:5]
    # Edges on the picture's border are where the frame cuts the block, not its edge.
    known = np.array([u0 > 2, v0 > 12, u1 < W - 2, v1 < H - 2], float)
    cut_bottom = not known[3]
    h = 1 if cut_bottom else max(1, round((v1 - v0) * n / (u1 - u0)))
    best = None
    y_est = F * n / (u1 - u0)
    for j in np.round(y_est - OY) + np.array([-1, 0, 1]):
        y = OY + j
        if y <= 0.5:
            continue
        i = round((u0 - VPX) * y / F - OX)
        if not known[0]:                       # left edge cut: place from the right edge
            i = round((u1 - VPX) * y / F - OX - n)
        zb = (-(v0 - VPY) * y / F - h) if cut_bottom else -(v1 - VPY) * y / F
        for k in (np.floor(zb - OZ), np.ceil(zb - OZ)):
            X0, Z0 = OX + i, OZ + k
            rect = np.array([VPX + F * X0 / y, VPY - F * (Z0 + h) / y,
                             VPX + F * (X0 + n) / y, VPY - F * Z0 / y])
            err = (np.abs(rect - np.array([u0, v0, u1, v1])) * known).sum()
            if best is None or err < best[5]:
                best = (int(i), int(j), int(k), int(n), int(h), float(err), rect)
    return best


ARCH = [b for b in BLOCKS if b[7] == "arch"]


def score(p):
    snaps = [snap_block(b, *p) for b in ARCH]
    cells = [s[:3] for s in snaps]
    clash = len(cells) - len(set(cells))           # two blocks in one cell
    return np.mean([s[5] for s in snaps]) + 50 * clash


def main():
    best = (np.inf, None)
    offs = np.arange(0, 1, 0.1)
    for F in range(300, 1001, 25):
        for OX, OY, OZ in itertools.product(offs, offs, offs):
            p = (F, 568.0, 451.0, OX, OY, OZ)
            sc = score(p)
            if sc < best[0]:
                best = (sc, p)
    rng = np.random.default_rng(0)
    sc, p = best
    p = np.array(p, float)
    steps = np.array([10, 3, 3, 0.05, 0.05, 0.05])
    for it in range(6000):
        q = p + rng.normal(0, 1, 6) * steps * (0.3 if it > 3000 else 1)
        q[3:] %= 1
        s = score(q)
        if s < sc:
            sc, p = s, q
    print(f"camera: F={p[0]:.1f} VP=({p[1]:.1f},{p[2]:.1f}) grid offset=({p[3]:.3f},{p[4]:.3f},{p[5]:.3f})")
    out = {"F": p[0], "VPX": p[1], "VPY": p[2], "OX": p[3], "OY": p[4], "OZ": p[5], "blocks": []}
    for b in BLOCKS:
        i, j, k, n, h, err, _ = snap_block(b, *p)
        print(f"  {b[6]:22s} {b[7]:8s} cell ({i},{j},{k}) {n}x{h}x{b[5]}  err {err:.1f}px")
        out["blocks"].append({"name": b[6], "kind": b[7], "cell": [i, j, k],
                              "wide": n, "tall": h, "deep": int(b[5])})
    Path(__file__).with_name("grid.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
