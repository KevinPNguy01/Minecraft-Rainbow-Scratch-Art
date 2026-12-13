"""Overlay the Blender line render on the faded key art: work/blender_check.png
Optional crop: python blender/overlay.py x0 y0 x1 y1   (source-pixel box)
"""
import sys

import cv2
import numpy as np

src = cv2.imread("input/minecraft-key-art.jpg")
lines = cv2.imread("output/blender_lines.png", cv2.IMREAD_UNCHANGED)
s = lines.shape[1] // src.shape[1]
big = cv2.resize(src, (lines.shape[1], lines.shape[0]), interpolation=cv2.INTER_CUBIC)
out = (big * 0.55 + 110).astype(np.uint8)
alpha = lines[:, :, 3] > 100
out[alpha] = (0, 0, 255)
if len(sys.argv) == 5:
    x0, y0, x1, y1 = (int(v) * s for v in sys.argv[1:])
    out = out[y0:y1, x0:x1]
cv2.imwrite("work/blender_check.png", out)
