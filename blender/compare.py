"""python blender/compare.py [x0 y0 x1 y1] -> work/render_compare.png
Original | render, and below a 50/50 blend; optional crop (picture pixels)."""
import sys

import cv2
import numpy as np

src = cv2.imread("input/minecraft-key-art.jpg")
ren = cv2.resize(cv2.imread("output/render.png"), (src.shape[1], src.shape[0]), interpolation=cv2.INTER_AREA)
x0, y0, x1, y1 = map(int, sys.argv[1:5]) if len(sys.argv) >= 5 else (0, 0, 1115, 627)
a, b = src[y0:y1, x0:x1], ren[y0:y1, x0:x1]
blend = cv2.addWeighted(a, 0.5, b, 0.5, 0)
top = np.hstack([a, b])
bottom = np.hstack([blend, np.full_like(blend, 255)])
out = np.vstack([top, bottom])
s = min(1.0, 2230 / out.shape[1])
s = max(s, 1.0) if out.shape[1] < 1200 else s
cv2.imwrite("work/render_compare.png", cv2.resize(out, None, fx=s, fy=s, interpolation=cv2.INTER_AREA))
