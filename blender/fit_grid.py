"""Fit a level camera and a unit block grid to the blocks seen in the key art.

Every block must sit in a whole-number grid cell. Free parameters: focal length F,
vanishing point (VPX, VPY) and the grid's offset from the camera (OX, OY, OZ).
For each setting, every block is snapped to its best cell and the fit scores how
far the snapped front faces land from where they are in the picture (pixels).

Run:  python blender/fit_grid.py   -> blender/grid.json
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from blocks import BLOCKS  # noqa: E402

R = np.array([b[:4] for b in BLOCKS], float)          # u0 v0 u1 v1
N = np.array([b[4] for b in BLOCKS], float)


def snap(F, VPX, VPY, OX, OY, OZ):
    """Best cells for every block; returns (cells i,j,k, predicted rects, per-block error)."""
    w = R[:, 2] - R[:, 0]
    best_err = np.full(len(R), np.inf)
    best = np.zeros((len(R), 3), int)
    best_rect = np.zeros_like(R)
    y_est = F * N / w
    for dj in (-1, 0, 1):
        j = np.round(y_est - OY) + dj
        y = OY + j
        x0 = (R[:, 0] - VPX) * y / F
        ztop = -(R[:, 1] - VPY) * y / F
        i = np.round(x0 - OX)
        k = np.round(ztop - 1 - OZ)
        X0, ZT = OX + i, OZ + k + 1
        rect = np.stack([VPX + F * X0 / y, VPY - F * ZT / y,
                         VPX + F * (X0 + N) / y, VPY - F * (ZT - 1) / y], 1)
        err = np.abs(rect - R).sum(1)
        better = err < best_err
        best_err[better] = err[better]
        best[better] = np.stack([i, j, k], 1)[better]
        best_rect[better] = rect[better]
    return best, best_rect, best_err


def score(p):
    cells, _, err = snap(*p)
    # Two blocks in one cell is not allowed.
    clash = len(cells) - len({tuple(c) for c in cells})
    return err.mean() + 50 * clash


def main():
    best = (np.inf, None)
    offs = np.arange(0, 1, 0.1)
    for F in range(260, 1001, 20):
        for OX, OY, OZ in itertools.product(offs, offs, offs):
            p = (F, 568.0, 451.0, OX, OY, OZ)
            sc = score(p)
            if sc < best[0]:
                best = (sc, p)
    print("coarse", best)
    # Refine everything, including the vanishing point, by random local search.
    rng = np.random.default_rng(0)
    sc, p = best
    p = np.array(p, float)
    steps = np.array([10, 3, 3, 0.05, 0.05, 0.05])
    for it in range(20000):
        q = p + rng.normal(0, 1, 6) * steps * (0.3 if it > 10000 else 1)
        q[3:] %= 1
        s = score(q)
        if s < sc:
            sc, p = s, q
    cells, rect, err = snap(*p)
    print(f"fit: F={p[0]:.1f} VP=({p[1]:.1f},{p[2]:.1f}) offset=({p[3]:.3f},{p[4]:.3f},{p[5]:.3f})"
          f"  mean error {err.mean():.1f}px  worst {err.max():.1f}px")
    for b, c, e in zip(BLOCKS, cells, err):
        print(f"  {b[6]:12s} cell {tuple(int(v) for v in c)}  err {e:.1f}px")
    out = {"F": p[0], "VPX": p[1], "VPY": p[2], "OX": p[3], "OY": p[4], "OZ": p[5],
           "blocks": [{"name": b[6], "cell": [int(v) for v in c], "n": int(b[4]), "d": int(b[5])}
                      for b, c in zip(BLOCKS, cells)]}
    Path(__file__).with_name("grid.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
