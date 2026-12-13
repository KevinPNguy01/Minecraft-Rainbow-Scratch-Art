"""python blender/gridzoom.py name x0 y0 x1 y1 [scale] [src] -> work/name.png with a labelled pixel grid."""
import sys, cv2
name, x0, y0, x1, y1 = sys.argv[1], *map(int, sys.argv[2:6])
scale = float(sys.argv[6]) if len(sys.argv) > 6 else 3.0
src = sys.argv[7] if len(sys.argv) > 7 else 'input/minecraft-key-art.jpg'
img = cv2.imread(src)
if img.shape[1] != 1115:
    img = cv2.resize(img, (1115, 627), interpolation=cv2.INTER_AREA)
c = cv2.resize(img[y0:y1, x0:x1], None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
step = 10
for x in range(x0 - x0 % step + step, x1, step):
    X = int((x - x0) * scale)
    cv2.line(c, (X, 0), (X, c.shape[0]), (0, 255, 255) if x % 50 == 0 else (0, 110, 150), 1)
    if x % 50 == 0:
        cv2.putText(c, str(x), (X + 2, 12), 0, 0.4, (255, 255, 255), 1)
for y in range(y0 - y0 % step + step, y1, step):
    Y = int((y - y0) * scale)
    cv2.line(c, (0, Y), (c.shape[1], Y), (0, 255, 255) if y % 50 == 0 else (0, 110, 150), 1)
    if y % 50 == 0:
        cv2.putText(c, str(y), (2, Y - 2), 0, 0.4, (255, 255, 255), 1)
cv2.imwrite(f'work/{name}.png', c)
