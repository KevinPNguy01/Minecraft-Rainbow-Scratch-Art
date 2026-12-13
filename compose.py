"""Combine the Blender block render with the traced players and mobs.

Run after blender/scene.py:  python compose.py
Writes output/scene_lines.png (print) and output/scene_preview.png (rainbow on black).
"""
import cv2
import numpy as np

from trace_mobs import trace_all

blender = cv2.imread("output/blender_lines.png", cv2.IMREAD_UNCHANGED)
Hs, Ws = blender.shape[:2]
s = Ws // 1115
mask = (blender[:, :, 3] > 100).astype(np.uint8) * 255

for name, d in trace_all().items():
    for pts in d["outline"]:
        a = (np.array(pts, np.float32) * s * 16).astype(np.int32)
        cv2.fillPoly(mask, [a], 0, cv2.LINE_AA, shift=4)          # hide blocks behind
        cv2.polylines(mask, [a], True, 255, 2 * s, cv2.LINE_AA, shift=4)
    for pts in d["inner"]:
        a = (np.array(pts, np.float32) * s * 16).astype(np.int32)
        cv2.polylines(mask, [a], False, 255, s, cv2.LINE_AA, shift=4)

cv2.imwrite("output/scene_lines.png", 255 - mask)
yy, xx = np.mgrid[0:Hs, 0:Ws]
hue = ((xx + yy) / (Ws + Hs) * 179).astype(np.uint8)
rb = cv2.cvtColor(np.dstack([hue, np.full_like(hue, 220), np.full_like(hue, 255)]), cv2.COLOR_HSV2BGR)
cv2.imwrite("output/scene_preview.png", (rb * (mask[..., None] / 255)).astype(np.uint8))
print("wrote output/scene_lines.png and output/scene_preview.png")
