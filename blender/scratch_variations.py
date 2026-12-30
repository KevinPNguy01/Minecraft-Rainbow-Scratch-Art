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
    r = np.random.default_rng(7).random((int(9 * R ** 0.5), int(16 * R ** 0.5))).astype(np.float32)
    n = cv2.resize(cv2.GaussianBlur(r, (0, 0), 0.8), (W, H), interpolation=cv2.INTER_CUBIC)
    n = (np.argsort(np.argsort(n.ravel())) / n.size).reshape(H, W)
    cols = np.array([(255, 60, 60), (255, 160, 0), (255, 240, 0), (60, 230, 80), (40, 170, 255), (190, 90, 255)],
                    np.float32)[:, ::-1]
    return cv2.GaussianBlur(cols[np.minimum((n * 6).astype(int), 5)], (0, 0), 4)


R = float(os.environ.get("REPEAT", "3"))  # how many times each pattern repeats (thinner bands)
OUT = os.environ.get("OUTDIR", "output/variations")
n1, n2 = noise(180 / R ** 0.5, 2), noise(60, 3)
ang = np.arctan2(v - 0.62, (u - 0.5) * 1.78) / (2 * np.pi)
rad = np.sqrt(((u - 0.5) * 1.78) ** 2 + (v - 0.62) ** 2)
V = {
    "01_diagonal_rainbow": hsv((u * 0.8 + v * 1.2) / 2 * 1.6 * R),
    "02_horizontal_bands": hsv(v * R),
    "03_vertical_bands": hsv(u * 1.5 * R),
    "04_radial_burst": hsv(rad / 1.78 * 2.2 * R),
    "05_angular_swirl": hsv((ang + rad * 0.45) * R),
    "06_marbled_blobs": hsv(n1 * 2.5 * R),
    "07_wavy_stripes": hsv((v * 1.4 + 0.06 * np.sin(u * 18 * R ** 0.5) + n2 * 0.15) * R),
    "08_pastel": hsv((u + v) * 0.8 * R, s=120),
    "09_neon": palette((u * 0.7 + v) * 1.2 * R, [(255, 0, 200), (0, 240, 255), (120, 255, 0), (255, 230, 0), (255, 60, 0)]),
    "10_sunset": palette((v + n1 * 0.3) * R, [(255, 214, 0), (255, 120, 0), (255, 40, 90), (220, 60, 220), (140, 100, 255)]),
    "11_ocean": palette((u * 0.6 + v * 0.6 + n1 * 0.4) * R, [(0, 255, 200), (0, 200, 255), (60, 140, 255), (150, 110, 255), (0, 240, 150)]),
    "12_forest_minecraft": palette((v * 0.9 + n1 * 0.5) * R, [(130, 240, 50), (70, 210, 70), (220, 160, 90), (120, 210, 255), (250, 240, 100)]),
    "13_holographic": hsv((u * 0.5 + v * 0.3 + n2 * 0.6) * R, s=150),
    "14_classic_patchwork": patchwork(),
    # colour wheels: hue = angle around a centre point; R = number of times the wheel repeats
    "15_color_wheel_cave": hsv(ang * R),
    "16_color_wheel_centre": hsv((np.arctan2(v - 0.5, (u - 0.5) * 1.78) / (2 * np.pi) + 0.25) * R),
    "17_color_wheel_white_centre": hsv(ang * R, s=np.clip(rad / 0.6, 0, 1) * 235),
    "18_color_wheel_twin": hsv(2 * ang * R),
    # vertical bands with red/orange/yellow down the middle of the picture
    "19_vertical_bands_warm_centre": hsv((u - 0.5) * 1.5 * R + 0.08),
}
ONLY = os.environ.get("ONLY")
if ONLY:
    V = {k: val for k, val in V.items() if k.startswith(tuple(ONLY.split(",")))}
coat = (np.full((H, W, 1), 14, np.float32) + rng.normal(0, 3, (H, W, 1)).astype(np.float32)
        + 7 * np.exp(-((x - W * 0.3) ** 2 + (y - H * 0.2) ** 2) / (2 * (W * 0.5) ** 2))[..., None])
os.makedirs(OUT, exist_ok=True)
th = []
for k, rb in V.items():
    if os.environ.get("BG") == "1":   # just the rainbow layer, no coating or lines
        out = brighten(rb).astype(np.uint8)
    else:
        out = np.clip(coat * (1 - m) + brighten(rb) * m, 0, 255).astype(np.uint8)
    cv2.imwrite(f'{OUT}/{k}.png', out)
    t = cv2.resize(out, (654, 368), interpolation=cv2.INTER_AREA)
    cv2.putText(t, k.replace('_', ' '), (12, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    th.append(t)
th += [np.zeros_like(th[0])] * (len(th) % 2)
rows = [np.hstack(th[i:i + 2]) for i in range(0, len(th), 2)]
if ONLY:
    cv2.imwrite(OUT + '/_overview_selected.png', np.vstack(rows))
else:
    cv2.imwrite(OUT + '/_overview_a.png', np.vstack(rows[:4]))
    cv2.imwrite(OUT + '/_overview_b.png', np.vstack(rows[4:7]))
    cv2.imwrite(OUT + '/_overview_c.png', np.vstack(rows[7:]))
