"""Animate a stylus scratching the line art into rainbow scratch paper.

Line art -> skeleton -> continuous strokes (pen down) -> ordered big-first, nearest-next
-> frames where the stylus scratches each stroke and lifts between strokes -> MP4.

Run: python blender/pen_animation.py   (env: SECONDS=60, FPS=30, OUT=output/pen_animation.mp4)
"""
import os
import subprocess

import cv2
import numpy as np

SECONDS = float(os.environ.get("SECONDS_", os.environ.get("DURATION", "60")))
FPS = int(os.environ.get("FPS", "30"))
OUT = os.environ.get("OUT", "output/pen_animation.mp4")
FFMPEG = os.environ.get("FFMPEG", r"C:\Users\kevin\Minecraft\1.18\ffmpeg-5.0.1-essentials_build\bin\ffmpeg.exe")
W, H = 1920, 1080
LEAD, HOLD = 0.5, 1.5            # seconds of blank paper at the start, finished picture at the end
LIFT_SPEED = 5.0                 # pen-up travel is this many times faster than drawing
LIFT_COST = 4.0                  # extra "pixels" of time per lift (pen up / pen down)

# ---- rainbow: the chosen swirl (arms 4, zoom 0.25, rotation 295, centre 0.5/0.62)
ARMS, TWIST, ROT, CX, CY, SAT, YMIN, COAT = 4, 0.25, 295, 0.5, 0.62, 0.92, 175, 14
y, x = np.mgrid[0:H, 0:W].astype(np.float32)
u, v = x / W, y / H
dx, dy = (u - CX) * W / H, v - CY
hue = np.mod((np.arctan2(dy, dx) / (2 * np.pi) - ROT / 360) * ARMS + np.sqrt(dx ** 2 + dy ** 2) * TWIST * ARMS, 1)
hsv = np.dstack([(hue * 179).astype(np.uint8), np.full((H, W), round(SAT * 255), np.uint8), np.full((H, W), 255, np.uint8)])
rb = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR).astype(np.float32)
rng = np.random.default_rng(1)
Y = rb[..., :1] * 0.114 + rb[..., 1:2] * 0.587 + rb[..., 2:] * 0.299
t = np.clip((YMIN - Y) / np.maximum(255 - Y, 1), 0, 1)
rb = np.clip(rb * (1 - t) + 255 * t + rng.normal(0, 6, (H, W, 1)), 0, 255).astype(np.float32)
coat = (COAT + rng.normal(0, 3, (H, W, 1)) + 7 * np.exp(-((x - W * 0.3) ** 2 + (y - H * 0.2) ** 2) / (2 * (W * 0.5) ** 2))[..., None]).astype(np.float32)

# ---- line mask and skeleton
src = cv2.imread("input/gemini-lineart-noshade.jpg", 0)
g = cv2.resize(src, (W, H), interpolation=cv2.INTER_CUBIC)
soft = np.clip(((255 - g).astype(np.float32) / 255 - 0.25) / 0.45, 0, 1)
soft = cv2.GaussianBlur(soft, (3, 3), 0)
binm = (soft > 0.35).astype(np.uint8)
dist = cv2.distanceTransform(binm, cv2.DIST_L2, 3)
def thin(img):
    """Zhang-Suen thinning (numpy) -> 1-pixel-wide centre lines."""
    im = np.pad(img.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            P = [np.roll(np.roll(im, -a, 0), -b, 1) for a, b in
                 ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))]  # P2..P9
            B = sum(P)
            A = sum(((P[i] == 0) & (P[(i + 1) % 8] == 1)).astype(np.uint8) for i in range(8))
            if step == 0:
                c = (P[0] * P[2] * P[4] == 0) & (P[2] * P[4] * P[6] == 0)
            else:
                c = (P[0] * P[2] * P[6] == 0) & (P[0] * P[4] * P[6] == 0)
            rm = (im == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
            if rm.any():
                im[rm] = 0
                changed = True
        if not changed:
            return im[1:-1, 1:-1] > 0


skel = thin(binm)
print("skeleton px", int(skel.sum()))

# ---- trace skeleton into strokes
N8 = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]  # 4-neighbours first
sk = np.pad(skel, 1)
deg = sum(np.roll(np.roll(sk, a, 0), b, 1).astype(np.int8) for a, b in N8) * sk
visited = np.zeros_like(sk)


def nbrs(p):
    r, c = p
    return [(r + a, c + b) for a, b in N8 if sk[r + a, c + b]]


def walk(p, path):
    prev = None
    while True:
        nxt = [q for q in nbrs(p) if not visited[q]]
        if not nxt:
            # close onto an already-drawn junction so branches meet without a gap
            touch = [q for q in nbrs(p) if q != prev and (len(path) < 2 or q != path[-2])]
            if touch and len(path) > 1:
                path.append(touch[0])
            return path
        if prev is not None and len(nxt) > 1:   # keep going straight where possible
            d = (p[0] - prev[0], p[1] - prev[1])
            nxt.sort(key=lambda q: -((q[0] - p[0]) * d[0] + (q[1] - p[1]) * d[1]))
        prev, p = p, nxt[0]
        visited[p] = True
        path.append(p)


strokes = []
ends = list(zip(*np.nonzero(deg == 1)))
rest = list(zip(*np.nonzero(sk)))
for p in ends + rest:
    if visited[p]:
        continue
    visited[p] = True
    path = walk(p, [p])
    if len(path) > 2 and p not in ends:        # started mid-line (loop or junction): extend backwards too
        back = walk(p, [p])
        path = back[::-1] + path[1:]
    if len(path) >= 3:
        strokes.append(np.array(path, np.float32)[:, ::-1] - 1)   # (x, y), unpadded
print("strokes", len(strokes))


# ---- order: big shapes first, then medium, then fine detail; nearest stroke next within each pass
def length(s):
    return float(np.linalg.norm(np.diff(s, axis=0), axis=1).sum())


lens = np.array([length(s) for s in strokes])
# regions in the line art (source pixels, 1308x736), checked against the drawing
SRC_W, SRC_H = 1308, 736
REGIONS = {
    "logo": [(362, 15, 985, 135)],
    "player": [(515, 450, 575, 510), (548, 445, 662, 645), (655, 455, 815, 612), (655, 612, 722, 660)],      # Steve + sword, Alex
    "mob": [(460, 370, 512, 470), (270, 460, 340, 580), (445, 505, 548, 612), (758, 345, 852, 420),
            (625, 318, 712, 372), (580, 392, 720, 455), (902, 308, 948, 420), (962, 445, 1048, 595),
            (1138, 452, 1205, 502), (722, 612, 832, 705), (385, 648, 522, 702)],
}


def inside(pts, boxes):
    sx, sy = pts[:, 0] * SRC_W / W, pts[:, 1] * SRC_H / H
    hit = np.zeros(len(pts), bool)
    for x0, y0, x1, y1 in boxes:
        hit |= (sx >= x0) & (sx <= x1) & (sy >= y0) & (sy <= y1)
    return hit.mean()


def split_straight(st, min_run=28.0):
    """Cut a stroke into pieces: long straight runs (block edges) vs short wiggly bits (plants, grass, texture)."""
    ap = cv2.approxPolyDP(st.reshape(-1, 1, 2), 1.6, False).reshape(-1, 2)
    idx, j = [], 0
    for q in ap:                                  # indices of the simplified vertices along the stroke
        while j < len(st) - 1 and not np.allclose(st[j], q):
            j += 1
        idx.append(j)
    lab = np.zeros(len(st), bool)
    for a, b in zip(idx[:-1], idx[1:]):
        if np.hypot(*(st[b] - st[a])) >= min_run:
            lab[a:b + 1] = True
    out, start = [], 0
    for i in range(1, len(st) + 1):
        if i == len(st) or lab[i] != lab[start]:
            piece = st[max(0, start - 1):i]       # overlap one pixel so pieces join up
            if len(piece) >= 2:
                out.append((piece, "block" if lab[start] else "detail"))
            start = i
    return out


new_strokes, cat = [], []
for st in strokes:
    c = next((k for k in ("logo", "player", "mob") if inside(st, REGIONS[k]) > 0.6), None)
    if c:
        new_strokes.append(st); cat.append(c)
    else:
        for piece, c2 in split_straight(st):
            new_strokes.append(piece); cat.append(c2)
strokes = new_strokes
cat = np.array(cat)
# drawing order: full blocks, then small things (foliage, grass, flowers, block texture), mobs, players, logo
PASS_ORDER = ["block", "detail", "mob", "player", "logo"]
passes = [cat == k for k in PASS_ORDER]
print({k: int((cat == k).sum()) for k in PASS_ORDER})
order, pos = [], np.array([W * 0.5, 0.0], np.float32)
for sel in passes:
    idx = list(np.nonzero(sel)[0])
    if not idx:
        continue
    a = np.array([strokes[i][0] for i in idx])
    b = np.array([strokes[i][-1] for i in idx])
    alive = np.ones(len(idx), bool)
    for _ in range(len(idx)):
        da = np.where(alive, np.hypot(*(a - pos).T), np.inf)
        db = np.where(alive, np.hypot(*(b - pos).T), np.inf)
        j, k = int(np.argmin(da)), int(np.argmin(db))
        if da[j] <= db[k]:
            s = strokes[idx[j]]; alive[j] = False
        else:
            s = strokes[idx[k]][::-1]; alive[k] = False
        order.append(s)
        pos = s[-1]

# ---- timeline: a list of segments (kind, points, cost); cost in "drawing pixels"
segs, pos = [], np.array([W * 0.5, -40.0], np.float32)
for s in order:
    jump = float(np.hypot(*(s[0] - pos)))
    segs.append(("up", np.array([pos, s[0]]), jump / LIFT_SPEED + LIFT_COST))
    segs.append(("down", s, length(s)))
    pos = s[-1]
segs.append(("up", np.array([pos, [W * 0.92, H * 1.1]], np.float32), 60))
total = sum(c for *_, c in segs)
draw_frames = int((SECONDS - LEAD - HOLD) * FPS)
per_frame = total / draw_frames
print("draw px", int(sum(c for k, _, c in segs if k == "down")), "lifts", len(order), "units/frame", round(per_frame, 1))

reveal = np.zeros((H, W), np.float32)


def stamp(pts):
    for px, py in pts:
        ix, iy = int(round(px)), int(round(py))
        if 0 <= ix < W and 0 <= iy < H:
            cv2.circle(reveal, (ix, iy), int(round(dist[iy, ix] + 1.5)), 1.0, -1, cv2.LINE_AA)


def point_at(pts, frac):
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    d = frac * cum[-1]
    i = min(int(np.searchsorted(cum, d, side="right")) - 1, len(pts) - 2)
    f = 0 if seg[i] == 0 else (d - cum[i]) / seg[i]
    return pts[i] * (1 - f) + pts[i + 1] * f, i


def draw_pen(img, p, lifted):
    px, py = float(p[0]), float(p[1])
    lift = 10 if lifted else 0
    tip = (int(px), int(py - lift))
    if lifted:   # soft shadow on the paper below the raised pen
        cv2.ellipse(img, (int(px + 6), int(py + 2)), (7, 4), 0, 0, 360, (6, 6, 6), -1, cv2.LINE_AA)
    end = (int(px + 70), int(py - lift - 120))
    cv2.line(img, tip, end, (40, 40, 48), 15, cv2.LINE_AA)            # body outline
    cv2.line(img, tip, end, (190, 190, 205), 11, cv2.LINE_AA)        # metal body
    cv2.line(img, (tip[0] + 2, tip[1] - 4), (end[0] + 2, end[1] - 4), (245, 245, 255), 3, cv2.LINE_AA)
    cv2.line(img, tip, (int(px + 12), int(py - lift - 20)), (90, 90, 100), 7, cv2.LINE_AA)  # nib
    cv2.circle(img, tip, 3, (235, 235, 245), -1, cv2.LINE_AA)


def compose(pen=None, lifted=False):
    a = (soft * reveal)[..., None]
    img = (coat + (rb - coat) * a).astype(np.uint8)
    if pen is not None:
        draw_pen(img, pen, lifted)
    return img


ff = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                       "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                       "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
blank = compose()
for _ in range(int(LEAD * FPS)):
    ff.stdin.write(blank.tobytes())

si, done_in_seg, budget = 0, 0.0, 0.0     # current segment, cost already spent in it
pen, lifted = np.array([W * 0.5, -40.0]), True
for f in range(draw_frames):
    budget += per_frame
    while si < len(segs) and budget > 0:
        kind, pts, cost = segs[si]
        left = cost - done_in_seg
        take = min(left, budget)
        f0 = done_in_seg / cost if cost else 1.0
        f1 = (done_in_seg + take) / cost if cost else 1.0
        if kind == "down":
            p0, i0 = point_at(pts, f0)
            p1, i1 = point_at(pts, f1)
            stamp(np.vstack([p0[None], pts[i0 + 1:i1 + 1], p1[None]]))
            pen, lifted = p1, False
        else:
            pen, _ = point_at(pts, min(1.0, f1))
            lifted = True
        done_in_seg += take
        budget -= take
        if done_in_seg >= cost - 1e-6:
            si, done_in_seg = si + 1, 0.0
    ff.stdin.write(compose(pen, lifted).tobytes())
    if f % 300 == 0:
        print("frame", f, "/", draw_frames, flush=True)

final = compose()
cv2.imwrite(OUT.replace(".mp4", "_last_frame.png"), final)
for _ in range(int(HOLD * FPS)):
    ff.stdin.write(final.tobytes())
ff.stdin.close()
ff.wait()
print("wrote", OUT)
