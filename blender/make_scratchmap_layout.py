"""Build the ground layout for the Scratch Map mod: the chosen rainbow swirl, dithered onto real blocks.

Writes into mod/src/main/resources/data/scratchmap/layout/:
  palette.json  block ids, one per palette index
  layout.bin    width, height (uint16 LE) then one palette index (uint8) per pixel, row by row
  guide.png     the line art as an alpha mask at the same size (used by /scratchmap trace)
and work/scratchmap_layout_preview.png for checking.
"""
import io, json, os, struct, zipfile
import cv2
import numpy as np

W, H = int(os.environ.get("SM_W", 1024)), int(os.environ.get("SM_H", 576))
JAR = os.path.expandvars(r"%APPDATA%\.minecraft\versions\26.4\26.4.jar")
OUT = "mod/src/main/resources/data/scratchmap/layout"
COLORS = ["white", "light_gray", "gray", "black", "brown", "red", "orange", "yellow", "lime", "green", "cyan",
          "light_blue", "blue", "purple", "magenta", "pink"]
# block id -> texture used for its top face
BLOCKS = {}
for c in COLORS:
    BLOCKS[f"{c}_concrete"] = f"{c}_concrete"
    BLOCKS[f"{c}_wool"] = f"{c}_wool"
    BLOCKS[f"{c}_terracotta"] = f"{c}_terracotta"
    BLOCKS[f"{c}_concrete_powder"] = f"{c}_concrete_powder"
BLOCKS.update({
    "snow_block": "snow", "quartz_block": "quartz_block_top", "calcite": "calcite", "end_stone": "end_stone",
    "smooth_sandstone": "sandstone_top", "birch_planks": "birch_planks", "cherry_planks": "cherry_planks",
    "bamboo_planks": "bamboo_planks", "pale_oak_planks": "pale_oak_planks", "purpur_block": "purpur_block",
    "amethyst_block": "amethyst_block", "diamond_block": "diamond_block", "emerald_block": "emerald_block",
    "gold_block": "gold_block", "iron_block": "iron_block", "lapis_block": "lapis_block",
    "redstone_block": "redstone_block", "packed_ice": "packed_ice", "blue_ice": "blue_ice",
    "honeycomb_block": "honeycomb_block", "pearlescent_froglight": "pearlescent_froglight_top",
    "verdant_froglight": "verdant_froglight_top", "ochre_froglight": "ochre_froglight_top",
    "moss_block": "moss_block", "glowstone": "glowstone", "raw_gold_block": "raw_gold_block",
    "melon": "melon_top", "pumpkin": "pumpkin_top", "hay_block": "hay_block_top",
    "warped_wart_block": "warped_wart_block", "nether_wart_block": "nether_wart_block",
})

z = zipfile.ZipFile(JAR)
names = set(z.namelist())
pal_ids, pal_rgb = [], []
for bid, tex in BLOCKS.items():
    p = f"assets/minecraft/textures/block/{tex}.png"
    if p not in names:
        print("missing texture", tex); continue
    im = cv2.imdecode(np.frombuffer(z.read(p), np.uint8), cv2.IMREAD_UNCHANGED)
    im = im[:im.shape[1]]                       # first animation frame
    if im.shape[2] == 4:
        a = im[..., 3:4].astype(np.float64) / 255
        if a.mean() < 0.95:
            print("skip translucent", tex); continue
        rgb = (im[..., :3] * a).sum((0, 1)) / a.sum()
    else:
        rgb = im[..., :3].reshape(-1, 3).mean(0)
    pal_ids.append("minecraft:" + bid); pal_rgb.append(rgb[::-1])      # BGR -> RGB
pal = np.array(pal_rgb, np.float64)
print("palette", len(pal_ids))

# the chosen swirl: arms 4, zoom 0.25, rotation 295, centre 0.50/0.62, sat 92%, brightness lift 175
y, x = np.mgrid[0:H, 0:W].astype(np.float64)
A = W / H
dx, dy = (x / W - 0.50) * A, y / H - 0.62
rad = np.hypot(dx, dy)
h = (np.arctan2(dy, dx) / (2 * np.pi) - 295 / 360) * 4 + rad * 0.25 * 4
h -= np.floor(h)
sat = 0.92
k6 = h * 6; f = k6 - np.floor(k6); q = 1 - sat * f; t = 1 - sat * (1 - f); p = 1 - sat
sec = np.floor(k6).astype(int) % 6
r = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4], [1, q, p, p, t], 1)
g = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4], [t, 1, 1, q, p], p)
b = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4], [p, p, t, 1, 1], q)
img = np.stack([r, g, b], -1) * 255
Y = img @ [0.299, 0.587, 0.114]
lt = np.where(Y < 175, (175 - Y) / (255 - Y), 0)[..., None]
img = img + (255 - img) * lt

# match in Lab (perceived colour). Default: smooth gradient ramp (below). SM_DITHER=diffusion: the old
# light error diffusion, capped so out-of-gamut pastels don't smear (gives flat bands with hard edges).
def lab(rgb):
    u8 = np.clip(rgb, 0, 255).astype(np.uint8).reshape(-1, 1, 3)
    return cv2.cvtColor(u8, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float64)


pal_lab = lab(pal)
work = lab(img.reshape(-1, 3)).reshape(H, W, 3)
def swirl_rgb(hh):
    """The swirl's colour for a hue position hh in [0, 1), same formula as above."""
    k6 = hh * 6; f = k6 - np.floor(k6); q = 1 - sat * f; t = 1 - sat * (1 - f); p = 1 - sat
    sec = np.floor(k6).astype(int) % 6
    r = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4], [1, q, p, p, t], 1)
    g = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4], [t, 1, 1, q, p], p)
    b = np.select([sec == 0, sec == 1, sec == 2, sec == 3, sec == 4], [p, p, t, 1, 1], q)
    im = np.stack([r, g, b], -1) * 255
    Yh = im @ [0.299, 0.587, 0.114]
    return im + (255 - im) * np.where(Yh < 175, (175 - Yh) / (255 - Yh), 0)[..., None]


def blue_noise(n=64, sigma=1.5, seed=1):
    """Void-and-cluster blue noise thresholds in (0, 1): even, patternless mixing of two blocks."""
    rng = np.random.default_rng(seed)
    d = np.arange(n) - n // 2
    G = np.fft.fft2(np.fft.ifftshift(np.exp(-(d[:, None] ** 2 + d[None, :] ** 2) / (2 * sigma ** 2))))
    conv = lambda m: np.real(np.fft.ifft2(np.fft.fft2(m) * G))
    m = (rng.random((n, n)) < 0.1).astype(float)
    while True:
        e = conv(m); a = np.argmax(np.where(m > 0, e, -1e9)); m.flat[a] = 0
        e = conv(m); b = np.argmin(np.where(m == 0, e, 1e9)); m.flat[b] = 1
        if a == b: break
    rank = np.zeros(n * n); ones = int(m.sum()); mm = m.copy()
    for r in range(ones - 1, -1, -1):
        e = conv(mm); a = np.argmax(np.where(mm > 0, e, -1e9)); mm.flat[a] = 0; rank[a] = r
    mm = m.copy()
    for r in range(ones, n * n):
        e = conv(mm); b = np.argmin(np.where(mm == 0, e, 1e9)); mm.flat[b] = 1; rank[b] = r
    return ((rank + 0.5) / (n * n)).reshape(n, n)


if os.environ.get("SM_DITHER", "gradient") == "gradient":
    # A rainbow ramp of blocks: sample the swirl's colours at RAMP evenly spaced hues, take the nearest block for
    # each (Lab), merge repeats into one stop at the middle of its run. Each pixel then fades between the two
    # stops around its hue with blue-noise dithering, so every band blends into the next (no flat areas).
    RAMP = 48
    hs = (np.arange(RAMP) + 0.5) / RAMP
    near = np.argmin(((lab(swirl_rgb(hs))[:, None] - pal_lab[None]) ** 2).sum(2), 1)
    runs = []
    for k in range(RAMP):
        if runs and runs[-1][0] == near[k]: runs[-1][2] = k
        else: runs.append([near[k], k, k])
    if len(runs) > 1 and runs[0][0] == runs[-1][0]:
        last = runs.pop(); runs[0][1] = last[1] - RAMP
    pos = np.array([((a + b) / 2 + 0.5) / RAMP for _, a, b in runs]) % 1
    blk = np.array([r[0] for r in runs])
    order = np.argsort(pos); pos, blk = pos[order], blk[order]
    print("ramp:", [pal_ids[k].split(":")[1] for k in blk])
    j = np.searchsorted(pos, h) % len(pos); i = (j - 1) % len(pos)
    span = (pos[j] - pos[i]) % 1
    t = ((h - pos[i]) % 1) / np.where(span == 0, 1, span)
    yy, xx = np.mgrid[0:H, 0:W]
    idx = np.where(t > blue_noise()[yy % 64, xx % 64], blk[j], blk[i]).astype(np.uint8)
else:
    DAMP, CAP = 0.45, 12.0
    idx = np.zeros((H, W), np.uint8)
    for yy in range(H):
        row = work[yy]
        for xx in range(W):
            c = row[xx]
            k = int(np.argmin(((pal_lab - c) ** 2).sum(1)))
            idx[yy, xx] = k
            err = np.clip((c - pal_lab[k]) * DAMP, -CAP, CAP)
            if xx + 1 < W: row[xx + 1] += err * 7 / 16
            if yy + 1 < H:
                if xx > 0: work[yy + 1, xx - 1] += err * 3 / 16
                work[yy + 1, xx] += err * 5 / 16
                if xx + 1 < W: work[yy + 1, xx + 1] += err * 1 / 16
used = np.bincount(idx.ravel(), minlength=len(pal_ids))
print("blocks used:", {pal_ids[i].split(':')[1]: int(n) for i, n in enumerate(used) if n > 0})

os.makedirs(OUT, exist_ok=True)
json.dump(pal_ids, open(f"{OUT}/palette.json", "w", encoding="utf-8"), indent=1)
with open(f"{OUT}/layout.bin", "wb") as fh:
    fh.write(struct.pack("<HH", W, H)); fh.write(idx.tobytes())
line = cv2.imread("input/gemini-lineart-noshade.jpg", cv2.IMREAD_GRAYSCALE)
m = np.clip(((255 - line.astype(np.float32)) / 255 - 0.25) / 0.45, 0, 1)
m = cv2.resize(m, (W, H), interpolation=cv2.INTER_AREA)
guide = np.zeros((H, W, 4), np.uint8); guide[..., :3] = 255; guide[..., 3] = (m * 255).astype(np.uint8)
cv2.imwrite(f"{OUT}/guide.png", guide)
prev = pal[idx][..., ::-1].astype(np.uint8)
cv2.imwrite("work/scratchmap_layout_preview.png", np.vstack([img[..., ::-1].astype(np.uint8), prev]))
print("wrote", OUT)
