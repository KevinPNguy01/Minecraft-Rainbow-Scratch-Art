"""The fitted key-art camera (blender/grid.json) and picture <-> grid helpers.

Camera at the origin looking along +Y, level, Z up. A world point (X, Y, Z) lands at
  u = VPX + F*X/Y,  v = VPY - F*Z/Y   (pixels of the 1115x627 picture)
Grid cell (i, j, k) spans X in [OX+i, OX+i+1], Y in [OY+j, ...], Z in [OZ+k, ...].
Pure Python: usable inside and outside Blender.

CLI:  python blender/proj.py top U V K     -> cell whose top face (level K) shows at (U, V)
      python blender/proj.py front U V J   -> cell whose front face (row J) shows at (U, V)
"""
import json
import math
import sys
from pathlib import Path

G = json.loads((Path(__file__).with_name("grid.json")).read_text())
F, VPX, VPY = G["F"], G["VPX"], G["VPY"]
OX, OY, OZ = G["OX"], G["OY"], G["OZ"]
W, H = 1115, 627


def project(X, Y, Z):
    return VPX + F * X / Y, VPY - F * Z / Y


def cell_point(i, j, k, a=0.0, b=0.0, c=0.0):
    """World point at fractional position (a, b, c) inside cell (i, j, k)."""
    return OX + i + a, OY + j + b, OZ + k + c


def top_cell(u, v, k):
    """Cell whose top face (at level k, i.e. Z = OZ+k+1) is seen at pixel (u, v)."""
    Z = OZ + k + 1
    if v == VPY or (Z < 0) != (v > VPY):
        return None
    Y = F * Z / (VPY - v)
    X = (u - VPX) * Y / F
    return math.floor(X - OX), math.floor(Y - OY), k


def front_cell(u, v, j):
    """Cell whose front face (row j, i.e. Y = OY+j) is seen at pixel (u, v)."""
    Y = OY + j
    X = (u - VPX) * Y / F
    Z = (VPY - v) * Y / F
    return math.floor(X - OX), j, math.floor(Z - OZ)


def inside(poly, u, v):
    """Point in polygon (even-odd), poly = [(u, v), ...]."""
    n, c = len(poly), False
    for a in range(n):
        x1, y1 = poly[a]
        x2, y2 = poly[(a + 1) % n]
        if (y1 > v) != (y2 > v) and u < x1 + (v - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


if __name__ == "__main__":
    mode, u, v, n = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4])
    print((top_cell if mode == "top" else front_cell)(u, v, n))
