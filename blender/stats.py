"""Mean colour per grid cell: art vs render (RGB), to steer lighting."""
import cv2, numpy as np
a = cv2.imread('input/minecraft-key-art.jpg').astype(float)
r = cv2.resize(cv2.imread('output/render.png'), (1115, 627), interpolation=cv2.INTER_AREA).astype(float)
ny, nx = 4, 6
print("cell        art(RGB)        render(RGB)    diff")
for y in range(ny):
    for x in range(nx):
        y0, y1 = y * 627 // ny, (y + 1) * 627 // ny
        x0, x1 = x * 1115 // nx, (x + 1) * 1115 // nx
        ma = a[y0:y1, x0:x1].reshape(-1, 3).mean(0)[::-1]
        mr = r[y0:y1, x0:x1].reshape(-1, 3).mean(0)[::-1]
        print(f"r{y}c{x}  {ma.astype(int)}  {mr.astype(int)}  {(mr-ma).astype(int)}")
print("overall", a.reshape(-1,3).mean(0)[::-1].astype(int), r.reshape(-1,3).mean(0)[::-1].astype(int))
print("abs err", np.abs(a-r).mean())
