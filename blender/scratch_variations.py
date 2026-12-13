"""Simulate the line art on rainbow scratch paper in several colour patterns (bright colours)."""
import glob, os
import cv2, numpy as np

src = cv2.imread('input/gemini-lineart-noshade.jpg', 0)
img = cv2.resize(src, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
H, W = img.shape
m = cv2.GaussianBlur(np.clip(((255 - img).astype(np.float32) / 255 - 0.25) / 0.45, 0, 1), (3, 3), 0)[..., None]
y, x = np.mgrid[0:H, 0:W].astype(np.float32)
u, v = x / W, y / H
rng = np.random.default_rng(1)
grain = rng.normal(0, 6, (H, W, 1)).astype(np.float32)
YMIN = 175  # minimum brightness (luma) of any colour


def brighten(rb):
    rb = np.clip(rb, 0, 255)
    rb = rb * (255 / np.maximum(rb.max(2, keepdims=True), 1))          # full value
    Y = rb[..., :1] * 0.114 + rb[..., 1:2] * 0.587 + rb[..., 2:] * 0.299
    t = np.clip((YMIN - Y) / np.maximum(255 - Y, 1), 0, 1)             # lift dark hues toward white
    return np.clip(rb * (1 - t) + 255 * t + grain, 0, 255)


def hsv(h, s=235):
    h = (np.mod(h, 1.0) * 179).astype(np.uint8)
    s = np.broadcast_to(np.asarray(s, np.float32), (H, W)).astype(np.uint8)
    return cv2.cvtColor(np.dstack([h, s, np.full((H, W), 255, np.uint8)]), cv2.COLOR_HSV2BGR).astype(np.float32)


def noise(scale, seed):
    r = np.random.default_rng(seed).random((int(H / scale) + 2, int(W / scale) + 2)).astype(np.float32)
    return cv2.resize(cv2.GaussianBlur(r, (0, 0), 1.2), (W, H), interpolation=cv2.INTER_CUBIC)


def palette(t, cols):
    cols = np.array(cols, np.float32)[:, ::-1]
    t = np.mod(t, 1.0) * len(cols); i = np.floor(t).astype(int); f = (t - i)[..., None]
    return cols[i % len(cols)] * (1 - f) + cols[(i + 1) % len(cols)] * f


def patchwork():
    r = np.random.default_rng(7).random((9, 16)).astype(np.float32)
    n = cv2.resize(cv2.GaussianBlur(r, (0, 0), 0.8), (W, H), interpolation=cv2.INTER_CUBIC)
    n = (np.argsort(np.argsort(n.ravel())) / n.size).reshape(H, W)
    cols = np.array([(255, 60, 60), (255, 160, 0), (255, 240, 0), (60, 230, 80), (40, 170, 255), (190, 90, 255)],
                    np.float32)[:, ::-1]
    return cv2.GaussianBlur(cols[np.minimum((n * 6).astype(int), 5)], (0, 0), 6)


n1, n2 = noise(180, 2), noise(60, 3)
V = {
    "01_diagonal_rainbow": hsv((u * 0.8 + v * 1.2) / 2 * 1.6),
    "02_horizontal_bands": hsv(v),
    "03_vertical_bands": hsv(u * 1.5),
    "04_radial_burst": hsv(np.sqrt((u - 0.5) ** 2 + ((v - 0.62) * 0.56) ** 2) * 2.2),
    "05_angular_swirl": hsv(np.arctan2(v - 0.62, (u - 0.5) * 1.78) / (2 * np.pi) + np.sqrt((u - 0.5) ** 2 + (v - 0.62) ** 2) * 0.8),
    "06_marbled_blobs": hsv(n1 * 2.5),
    "07_wavy_stripes": hsv(v * 1.4 + 0.06 * np.sin(u * 18) + n2 * 0.15),
    "08_pastel": hsv((u + v) * 0.8, s=120),
    "09_neon": palette((u * 0.7 + v) * 1.2, [(255, 0, 200), (0, 240, 255), (120, 255, 0), (255, 230, 0), (255, 60, 0)]),
    "10_sunset": palette(v + n1 * 0.3, [(255, 214, 0), (255, 120, 0), (255, 40, 90), (220, 60, 220), (140, 100, 255)]),
    "11_ocean": palette(u * 0.6 + v * 0.6 + n1 * 0.4, [(0, 255, 200), (0, 200, 255), (60, 140, 255), (150, 110, 255), (0, 240, 150)]),
    "12_forest_minecraft": palette(v * 0.9 + n1 * 0.5, [(130, 240, 50), (70, 210, 70), (220, 160, 90), (120, 210, 255), (250, 240, 100)]),
    "13_holographic": hsv(u * 0.5 + v * 0.3 + n2 * 0.6, s=150),
    "14_classic_patchwork": patchwork(),
}
coat = (np.full((H, W, 1), 14, np.float32) + rng.normal(0, 3, (H, W, 1)).astype(np.float32)
        + 7 * np.exp(-((x - W * 0.3) ** 2 + (y - H * 0.2) ** 2) / (2 * (W * 0.5) ** 2))[..., None])
os.makedirs('output/variations', exist_ok=True)
th = []
for k, rb in V.items():
    out = np.clip(coat * (1 - m) + brighten(rb) * m, 0, 255).astype(np.uint8)
    cv2.imwrite(f'output/variations/{k}.png', out)
    t = cv2.resize(out, (654, 368), interpolation=cv2.INTER_AREA)
    cv2.putText(t, k.replace('_', ' '), (12, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    th.append(t)
rows = [np.hstack(th[i:i + 2]) for i in range(0, len(th), 2)]
cv2.imwrite('output/variations/_overview_a.png', np.vstack(rows[:4]))
cv2.imwrite('output/variations/_overview_b.png', np.vstack(rows[4:]))
