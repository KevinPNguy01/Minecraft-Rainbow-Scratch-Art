"""Combine the Blender block render with the traced players and mobs.

Run after blender/scene.py:  python compose.py
Writes output/scene_lines.png (print) and output/scene_preview.png (rainbow on black).
"""
import cv2
import numpy as np

from trace_extras import trace_extras
from trace_mobs import trace_all

blender = cv2.imread("output/blender_lines.png", cv2.IMREAD_UNCHANGED)
Hs, Ws = blender.shape[:2]
s = Ws // 1115
mask = (blender[:, :, 3] > 100).astype(np.uint8) * 255


def fix(pts):
    return (np.array(pts, np.float32) * s * 16).astype(np.int32)


def layer(fills, inner, closed_inner=False, weight=2):
    for pts in fills:
        cv2.fillPoly(mask, [fix(pts)], 0, cv2.LINE_AA, shift=4)   # hide what's behind
        cv2.polylines(mask, [fix(pts)], True, 255, weight * s, cv2.LINE_AA, shift=4)
    for pts in inner:
        cv2.polylines(mask, [fix(pts)], closed_inner, 255, s, cv2.LINE_AA, shift=4)


extras = trace_extras()
# back to front: water and flowers, then players and mobs, then the logo
layer(extras["water"]["fill"], [])
layer(extras["flowers"]["fill"], [], weight=1)
for name, d in trace_all().items():
    layer(d["outline"], d["inner"])
layer(extras["logo"]["fill"], extras["logo"]["lines"], closed_inner=True)

cv2.imwrite("output/scene_lines.png", 255 - mask)
yy, xx = np.mgrid[0:Hs, 0:Ws]
hue = ((xx + yy) / (Ws + Hs) * 179).astype(np.uint8)
rb = cv2.cvtColor(np.dstack([hue, np.full_like(hue, 220), np.full_like(hue, 255)]), cv2.COLOR_HSV2BGR)
cv2.imwrite("output/scene_preview.png", (rb * (mask[..., None] / 255)).astype(np.uint8))
print("wrote output/scene_lines.png and output/scene_preview.png")
