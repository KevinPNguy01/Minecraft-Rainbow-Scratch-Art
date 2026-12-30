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

# ---- solid black face features (creeper face, skeleton eyes and mouth, zombie eyes): thinning turns a filled
# square into a stick figure, so they leave the line mask (FACE_REMOVE, source pixels 1308x736) and are drawn
# instead as pixel art on the floor's own grid (FACE_ART, in floor blocks), filled row by row
R = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
FACE_REMOVE = [
    [(483.5, 381), (505.5, 378), (508, 402.5), (486, 406.5)],                   # creeper: inside the face outline
    R(289, 478.5, 299, 485), R(303, 478.5, 312, 485), R(289, 486.5, 313, 491.5),  # skeleton eyes, mouth
    R(984, 468, 995, 475), R(1002, 465, 1013, 472.5),                            # zombie eyes
]
FLOOR_W = 1024                          # the floor (and so the map) is 1024 blocks wide
CREEPER = ["........",
           "........",
           ".XX..XX.",
           ".XX..XX.",
           "...XX...",
           "..XXXX..",
           "..XXXX..",
           "..X..X.."]
# (centre in floor blocks, pattern, blocks per pattern pixel, tilt as blocks of drop per block across,
#  tilt in whole pattern pixels (keeps corner-to-corner contacts) or per block)
FACE_ART = [
    ((387.9, 305.6), CREEPER, 3, 0.0, True),                     # creeper: square, so the corners touch exactly
    ((230.0, 377.0), ["XXXXXX"] * 3, 1, 0.0, False),                             # skeleton eyes, 3 blocks tall
    ((241.0, 377.0), ["XXXXXX"] * 3, 1, 0.0, False),
    ((235.5, 382.5), ["X" * 17] * 2, 1, 0.0, False),                             # skeleton mouth, 2 blocks tall
    ((774.7, 369.5), ["XXXXXXX"] * 4, 1, -0.14, False),                          # zombie eyes: same size, tilted
    ((788.8, 367.5), ["XXXXXXX"] * 4, 1, -0.14, False),                          # with the head
]


def art_cells(centre, pat, k, slope, per_pixel):
    m = np.zeros((round(H * FLOOR_W / W), FLOOR_W), np.uint8)
    w, h = len(pat[0]) * k, len(pat) * k
    ox, oy = int(round(centre[0] - w / 2)), int(round(centre[1] - h / 2))
    for j, row in enumerate(pat):
        for i, ch in enumerate(row):
            if ch != "X":
                continue
            for a in range(k):
                for b in range(k):
                    x = i * k + a
                    xc = (i + 0.5) * k if per_pixel else x + 0.5
                    m[oy + j * k + b + int(np.floor(slope * xc + 0.5)), ox + x] = 1
    return m


def face_features(binm):
    sx, sy = W / 1308, H / 736
    poly = np.zeros_like(binm)
    for q in FACE_REMOVE:
        cv2.fillPoly(poly, [np.round(np.array(q) * (sx, sy) * 16).astype(np.int32)], 1, shift=4)
    gone = cv2.dilate(poly, np.ones((5, 5), np.uint8)) & binm           # the drawn blob, soft edge included
    S = FLOOR_W / W
    fills = []
    cells = [art_cells(*a) for a in FACE_ART]
    P = lambda c, r: ((c + 0.5) / S, (r + 0.5) / S)
    for cell in cells:
        # row by row along each run of cells; step straight down to the next row when that stays on the shape,
        # otherwise lift the pen (a new stroke), so nothing outside the shape is scratched
        cur, end = [], None
        for r in np.unique(np.nonzero(cell)[0]):
            cs = np.nonzero(cell[r])[0]
            runs = np.split(cs, np.nonzero(np.diff(cs) > 1)[0] + 1)
            for run in runs:
                a_, b_ = int(run[0]), int(run[-1])
                if end is not None and end[1] == r - 1 and a_ <= end[0] <= b_ and len(runs) == 1:
                    near, far = (a_, b_) if end[0] - a_ <= b_ - end[0] else (b_, a_)
                    cur += [P(end[0], r), P(near, r), P(far, r)]
                    end = (far, r)
                else:
                    if cur:
                        fills.append(np.array(cur, np.float32))
                    cur, end = [P(a_, r), P(b_, r)], (b_, r)
            if len(runs) > 1:
                end = None
        if cur:
            fills.append(np.array(cur, np.float32))
    return gone, fills


face_gone, FACE_FILLS = face_features(binm)
binm = binm & ~face_gone
print("face features", len(FACE_FILLS))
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


def drop_staircase(sk):
    """Remove pixels whose neighbours stay connected without them (staircase corners), so diagonal
    lines become clean 1-pixel chains and only real corners/junctions have 3+ neighbours."""
    sk = np.pad(sk, 1).copy()
    ring = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
    changed = True
    while changed:
        changed = False
        for r, c in zip(*np.nonzero(sk)):
            nb = [(r + a, c + b) for a, b in ring if sk[r + a, c + b]]
            if len(nb) < 2 or len(nb) > 3:
                continue
            # are the neighbours one 8-connected group on their own?
            seen, stack = {nb[0]}, [nb[0]]
            while stack:
                y0, x0 = stack.pop()
                for q in nb:
                    if q not in seen and abs(q[0] - y0) <= 1 and abs(q[1] - x0) <= 1:
                        seen.add(q); stack.append(q)
            if len(seen) == len(nb):
                sk[r, c] = False
                changed = True
    return sk[1:-1, 1:-1]


skel = drop_staircase(skel)
print("skeleton px", int(skel.sum()))

# ---- cut the skeleton into edges: pieces of line between corners/junctions/ends
N8 = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
sk = np.pad(skel, 1)
deg = sum(np.roll(np.roll(sk, a, 0), b, 1).astype(np.int8) for a, b in N8) * sk
node = sk & (deg != 2)
used = np.zeros_like(sk)


def nbrs(p):
    r, c = p
    return [(r + a, c + b) for a, b in N8 if sk[r + a, c + b]]


raw, links = [], set()
for p in zip(*np.nonzero(node)):
    for q in nbrs(p):
        if node[q]:                                  # two corner/junction pixels side by side: a tiny link
            key = (min(p, q), max(p, q))
            if key not in links:
                links.add(key)
                raw.append([p, q])
            continue
        if used[q]:
            continue
        path, prev, cur = [p, q], p, q
        used[q] = True
        while True:
            nx = [r for r in nbrs(cur) if r != prev and r != p or (r == p and len(path) > 3)]
            nx = [r for r in nx if node[r] or not used[r]]
            if not nx:
                break
            ends_ = [r for r in nx if node[r]]
            r = ends_[0] if ends_ else nx[0]
            path.append(r)
            if node[r]:
                break
            used[r] = True
            prev, cur = cur, r
        raw.append(path)
for p in zip(*np.nonzero(sk & ~node)):          # closed loops with no junction
    if used[p]:
        continue
    used[p] = True
    path, cur = [p], p
    while True:
        nx = [r for r in nbrs(cur) if not used[r] and not node[r]]
        if not nx:
            break
        used[nx[0]] = True
        path.append(nx[0])
        cur = nx[0]
    path.append(p)
    raw.append(path)
edges = [np.array(e, np.float32)[:, ::-1] - 1 for e in raw if len(e) >= 2]
print("edges", len(edges))


def length(s):
    return float(np.linalg.norm(np.diff(s, axis=0), axis=1).sum())


# ---- faces: every enclosed white area of the drawing (block faces, leaves, letters, heads...)
nface, flab = cv2.connectedComponents((binm == 0).astype(np.uint8), connectivity=4)


def faces_of(e):
    """Faces on either side of an edge (sampled just outside the line's thickness)."""
    cnt, n = {}, 0
    for i in range(0, len(e), 2):
        a, b = e[max(0, i - 2)], e[min(len(e) - 1, i + 2)]
        d = b - a
        L = float(np.hypot(*d))
        if L == 0:
            continue
        nrm = np.array([-d[1], d[0]]) / L
        r = dist[int(e[i][1]), int(e[i][0])] + 2.5
        n += 1
        for sgn in (1, -1):
            qx, qy = (e[i] + sgn * nrm * r).round().astype(int)
            if 0 <= qx < W and 0 <= qy < H and flab[qy, qx] > 0:
                cnt[flab[qy, qx]] = cnt.get(flab[qy, qx], 0) + 1
    return [f for f, c in cnt.items() if c >= max(1, 0.3 * n)]


# regions in the line art (source pixels, 1308x736), checked against the drawing
SRC_W, SRC_H = 1308, 736
REGIONS = {
    "logo": [(362, 15, 985, 135)],
    "player": [  # Steve: sword, sword arm, head, body, other arm, legs; Alex: head, body, legs, arm + pickaxe
        [(506, 458), (521, 444), (597, 490), (590, 511), (565, 512), (508, 477)],
        [(545, 505), (595, 495), (603, 512), (603, 532), (560, 537), (545, 520)],
        [(597, 447), (665, 457), (655, 520), (596, 512)],
        [(595, 510), (655, 515), (655, 570), (597, 568)],
        [(635, 520), (680, 522), (680, 565), (637, 562)],
        [(600, 560), (623, 570), (602, 643), (572, 623)],
        [(623, 565), (655, 565), (655, 610), (625, 610)],
        [(673, 460), (740, 462), (740, 528), (675, 528)],
        [(678, 525), (742, 525), (742, 598), (682, 598)],
        [(683, 593), (715, 593), (715, 671), (683, 671)],
        [(740, 505), (757, 470), (790, 470), (805, 500), (805, 570), (770, 570), (742, 560)]],
    "chars": [  # the two players behind Steve and Alex: heads, arms, the raised item between them
        [(586, 420), (613, 420), (613, 450), (586, 450)], [(612, 409), (625, 409), (626, 451), (600, 453), (600, 438), (612, 436)],
        [(577, 447), (613, 447), (611, 466), (590, 476), (575, 473)],
        [(626, 397), (661, 397), (664, 418), (652, 421), (646, 441), (629, 441), (623, 425)],
        [(672, 417), (705, 417), (705, 453), (672, 453)], [(647, 430), (660, 423), (679, 446), (668, 459)],
        [(701, 436), (712, 432), (731, 460), (721, 469), (701, 453)]],
    "mob": [(460, 370, 512, 470), (270, 460, 340, 580), (445, 505, 548, 612), (764, 345, 852, 417),
            [(630, 377), (645, 368), (680, 360), (682, 350), (700, 343), (712, 322), (723, 316), (723, 340),
             (713, 352), (713, 386), (690, 391), (683, 379), (660, 375), (635, 383)],                  # bat
            (902, 308, 948, 420),                                                                     # enderman
            [(978, 449), (1024, 449), (1024, 493), (985, 493)], [(988, 488), (1012, 488), (1012, 501), (988, 501)],
            [(1008, 493), (1037, 485), (1045, 517), (1022, 527), (1011, 520)],
            [(980, 488), (1013, 488), (1013, 549), (982, 549)], [(941, 491), (986, 491), (986, 513), (941, 513)],  # zombie torso, arm
            [(955, 555), (1000, 535), (1003, 565), (975, 578), (958, 573)], [(1002, 543), (1023, 545), (1025, 592), (1008, 592)],
            [(1150, 462), (1160, 447), (1176, 443), (1191, 450), (1189, 468), (1211, 489), (1213, 506),
             (1160, 511), (1150, 496)],                                                              # rabbit
            (722, 612, 832, 705), (384, 651, 433, 689), (459, 649, 521, 693)],                        # chicken, fish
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



# a face is a "block face" when it is fairly big and boxy (high solidity); small or ragged faces are
# foliage, grass, flowers, dirt texture
_, _, fstats, _ = cv2.connectedComponentsWithStats((binm == 0).astype(np.uint8), connectivity=4)
blockface = np.zeros(nface, bool)
for f in range(1, nface):
    x0, y0, w0, h0, area = fstats[f]
    if area < 500 or area > W * H * 0.25:
        continue
    crop = (flab[y0:y0 + h0, x0:x0 + w0] == f).astype(np.uint8)
    cs, _ = cv2.findContours(crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = cv2.contourArea(cv2.convexHull(np.vstack(cs)))
    blockface[f] = hull > 0 and area / hull >= 0.82
print("block faces", int(blockface.sum()), "of", nface - 1)

from collections import Counter
efaces = [faces_of(e) for e in edges]
fcount = Counter(f for fs in efaces for f in fs)
openface = np.zeros(nface, bool)
for f, n in fcount.items():
    openface[f] = n > 60 or fstats[f][4] > W * H * 0.25      # sky / open ground, not an object


def face_kind(f):
    """front (axis-aligned box face), horiz (top/bottom, slanted + horizontal edges) or vert (side face)."""
    x0, y0, w0, h0, _ = fstats[f]
    crop = (flab[y0:y0 + h0, x0:x0 + w0] == f).astype(np.uint8)
    cs, _ = cv2.findContours(crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    ap = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True).reshape(-1, 2)
    L = {"h": 0.0, "v": 0.0, "s": 0.0}
    for a, b in zip(ap, np.roll(ap, -1, 0)):
        d = b - a
        ln = float(np.hypot(*d))
        ang = abs(np.degrees(np.arctan2(d[1], d[0]))) % 180
        L["h" if min(ang, 180 - ang) < 12 else "v" if abs(ang - 90) < 12 else "s"] += ln
    if L["s"] < 0.15 * sum(L.values()):
        return "front"
    return "horiz" if L["h"] >= L["v"] else "vert"


# group the faces of one block: neighbouring block faces of different kinds (front + top + side)
kind = {f: face_kind(f) for f in range(1, nface) if blockface[f]}
parent = {f: f for f in kind}
gkinds = {f: {kind[f]} for f in kind}


def root(f):
    while parent[f] != f:
        parent[f] = parent[parent[f]]
        f = parent[f]
    return f


shared = Counter()
for e, fs in zip(edges, efaces):
    bf = sorted(f for f in fs if blockface[f])
    for i in range(len(bf)):
        for j in range(i + 1, len(bf)):
            shared[(bf[i], bf[j])] += length(e)
for (fa, fb), ln in shared.most_common():
    ga, gb = root(fa), root(fb)
    if ga != gb and not (gkinds[ga] & gkinds[gb]) and ln > 20:
        parent[gb] = ga
        gkinds[ga] |= gkinds[gb]
print("blocks (face groups)", len({root(f) for f in kind}))

BIG_FACE = 1500     # output px: smaller enclosed shapes are leaves, petals, grass blades, texture marks
THICK = 8.0         # output px: thinner shapes (grass blades, stems, bark slits) are plant/texture detail
MIN_RUN = 20.0      # output px: shorter straight runs are texture or plant detail
# ---- figure masks: polygons (source px) or boxes around each figure; a face belongs to a figure when
# nearly all of it lies inside the figure's mask, and an edge belongs to a figure only when it lies inside
# the mask and borders one of the figure's own faces (so background lines behind the figure are left out)
FIGS = {k: [] for k in ("logo", "player", "chars", "mob")}
for k in FIGS:
    for r in REGIONS[k]:
        FIGS[k].append(np.array([(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]) if len(r) == 4
                       and np.isscalar(r[0]) else np.array(r))
fmask, figface = {}, {}
face_area = np.bincount(flab.ravel(), minlength=nface).astype(np.float64)
_wd = cv2.distanceTransform((binm == 0).astype(np.uint8), cv2.DIST_L2, 3)
face_thick = np.zeros(nface, np.float32)
np.maximum.at(face_thick, flab.ravel(), _wd.ravel())     # half-width of the widest spot of each shape
# small visible piece of a block: a solid shape with a few straight sides (not a round petal or ragged leaf)
polyface = np.zeros(nface, bool)
for f in range(1, nface):
    x0, y0, w0, h0, area = fstats[f]
    if area < 250 or area >= BIG_FACE or face_thick[f] < 4:
        continue
    crop = (flab[y0:y0 + h0, x0:x0 + w0] == f).astype(np.uint8)
    cs, _ = cv2.findContours(crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    hull = cv2.contourArea(cv2.convexHull(c))
    ap = cv2.approxPolyDP(c, 2.5, True)
    polyface[f] = hull > 0 and area / hull >= 0.85 and len(ap) <= 6
for k, polys in FIGS.items():
    m = np.zeros((H, W), np.uint8)
    for poly in polys:
        pts = (poly * [W / SRC_W, H / SRC_H]).round().astype(np.int32)
        cv2.fillPoly(m, [pts], 1)
    fmask[k] = cv2.dilate(m, np.ones((7, 7), np.uint8))
    ins = np.bincount(flab.ravel(), weights=m.ravel().astype(np.float64), minlength=nface)
    figface[k] = (ins / np.maximum(face_area, 1) >= 0.85) & ~openface
    figface[k][0] = False


def figure_of(e, fs):
    ex, ey = e[:, 0].astype(int).clip(0, W - 1), e[:, 1].astype(int).clip(0, H - 1)
    if fmask["logo"][ey, ex].mean() >= 0.6:       # nothing but the logo up there
        return "logo"
    for k in ("player", "chars", "mob"):
        if fmask[k][ey, ex].mean() >= 0.8 and any(figface[k][f] for f in fs):
            return k
    return None


items, cat, ifaces, why = [], [], [], []
for e, fs in zip(edges, efaces):
    c = figure_of(e, fs)
    if c is not None:
        items.append(e); cat.append(c); ifaces.append([f for f in fs if figface[c][f] or c == "logo" and not openface[f]])
        continue
    # a block outline borders a block face and nothing smaller (texture squares, grass, leaves),
    # and is made of long straight runs; anything short or ragged waits for the detail pass
    big = [f for f in fs if openface[f] or face_area[f] >= BIG_FACE or polyface[f]]
    thick = [f for f in fs if openface[f] or face_thick[f] >= THICK or polyface[f]]
    # a box edge separates two different large shapes, at least one of them a wide face
    # (the other may be the narrow grass strip along the top of a grass block)
    is_block = len(fs) >= 2 and len(big) == len(fs) and len(thick) >= 1
    e0, e1 = e[0].round().astype(int) + 1, e[-1].round().astype(int) + 1
    if len(fs) == 1 and len(big) == 1 and deg[e0[1], e0[0]] >= 3 and deg[e1[1], e1[0]] >= 3 \
            and len(cv2.approxPolyDP(e.reshape(-1, 1, 2), 1.6, False)) == 2:
        is_block = True          # a straight edge between two corners whose far side was hidden by a nearby line
    # a line with a loose end on both sides is a mark (bark dash, grass blade, stem), not a block edge
    e0, e1 = e[0].round().astype(int) + 1, e[-1].round().astype(int) + 1
    if deg[e0[1], e0[0]] == 1 and deg[e1[1], e1[0]] == 1:
        is_block = False
    if os.environ.get("DEBUG") and length(e) >= MIN_RUN and not is_block:
        why.append((e, (0, 0, 255) if len(fs) < 2 else (0, 140, 255) if len(big) < len(fs)
                     else (200, 0, 200) if not thick else (200, 200, 0)))
    grp_b = [("blk", root(f)) if f in parent else ("f", f) for f in fs if not openface[f]]
    grp_d = [f for f in fs if not openface[f]]
    if not is_block:
        items.append(e); cat.append("detail"); ifaces.append(grp_d)
        continue
    for piece, c2 in split_straight(e, MIN_RUN):
        items.append(piece); cat.append(c2); ifaces.append(grp_b if c2 == "block" else grp_d)
cat = np.array(cat)

# ---- join straight pieces that continue each other through junctions (a block edge cut up by the grass
# fringe or texture lines touching it), and draw the whole run with the blocks when it is long and ends
# at corners on both sides (grass blades and stems end loose)
def segments(it):
    """Cut a line at its corners into straight segments (sharing their corner points)."""
    ap = cv2.approxPolyDP(it.reshape(-1, 1, 2), 1.4, False).reshape(-1, 2)
    idx, j = [0], 0
    for q in ap[1:]:
        while j < len(it) - 1 and not np.allclose(it[j], q):
            j += 1
        idx.append(j)
    return [it[a:b + 1] for a, b in zip(idx[:-1], idx[1:]) if b > a]


_items, _cat, _if = [], [], []
for it, c, fs_ in zip(items, cat, ifaces):
    if c in ("block", "detail") and len(it) >= 3:
        for sg in segments(it):
            _items.append(sg); _cat.append(c); _if.append(fs_)
    else:
        _items.append(it); _cat.append(c); _if.append(fs_)
items, cat, ifaces = _items, np.array(_cat), _if
cand = [i for i in range(len(items)) if cat[i] in ("block", "detail") and length(items[i]) >= 2]
ends = {}
for i in cand:
    it = items[i]
    for side, p0, p1 in ((0, it[0], it[min(6, len(it) - 1)]), (1, it[-1], it[max(-7, -len(it))])):
        d = (p1 - p0) / max(1e-6, float(np.hypot(*(p1 - p0))))
        ends[(i, side)] = (p0, d)
grid = {}
for key, (p0, d) in ends.items():
    grid.setdefault((int(p0[0] // 6), int(p0[1] // 6)), []).append(key)
link = {}
for key, (p0, d) in ends.items():
    best, bd = None, -0.985
    gx, gy = int(p0[0] // 6), int(p0[1] // 6)
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            for k2 in grid.get((gx + ox, gy + oy), []):
                if k2[0] == key[0]:
                    continue
                q0, q = ends[k2]
                if np.hypot(*(q0 - p0)) > 6:
                    continue
                dot = float(d @ q)
                if dot < bd:
                    best, bd = k2, dot
    if best is not None:
        link[key] = best
link = {a: b for a, b in link.items() if link.get(b) == a}        # mutual best matches only
# grow block edges along their straight continuations: a piece joins when it lies on the same line as a
# block edge and separates two different shapes, one of them a large one (a lone stem or blade does not)
def local_ok(i):
    fs_ = faces_of(items[i])
    good = [f for f in fs_ if openface[f] or face_area[f] >= BIG_FACE or polyface[f]]
    return len(fs_) >= 2 and len(good) >= 1


ok_cache, n_join = {}, 0
frontier = [i for i in cand if cat[i] == "block"]
while frontier:
    nxt_front = []
    for i in frontier:
        for side in (0, 1):
            nb = link.get((i, side))
            if nb is None or cat[nb[0]] == "block":
                continue
            j = nb[0]
            if j not in ok_cache:
                ok_cache[j] = local_ok(j)
            if ok_cache[j]:
                cat[j] = "block"
                n_join += 1
                nxt_front.append(j)
    frontier = nxt_front
print("joined pieces moved to blocks", n_join)
cat = np.array(cat)
if os.environ.get("DEBUG"):
    base = cv2.cvtColor(cv2.resize(g, (W, H)), cv2.COLOR_GRAY2BGR) // 3 + 170
    col = {"player": (0, 0, 255), "chars": (255, 0, 255), "mob": (0, 140, 255), "block": (255, 0, 0),
           "detail": (0, 160, 0), "logo": (0, 200, 200)}
    for k in col:
        im = base.copy()
        for it, c in zip(items, cat):
            if c == k:
                cv2.polylines(im, [it.round().astype(np.int32)], False, col[k], 2)
        cv2.imwrite(f"work/dbg_{k}.png", im)
    im = base.copy()
    for it, c in zip(items, cat):
        if c in ("block", "detail"):
            cv2.polylines(im, [it.round().astype(np.int32)], False, col[c], 2)
    cv2.imwrite("work/dbg_bd_both.png", im)
    im = base.copy()
    for e, cc in why:
        cv2.polylines(im, [e.round().astype(np.int32)], False, cc, 2)
    cv2.imwrite("work/dbg_why.png", im)
    raise SystemExit("debug images written")
PASS_ORDER = ["player", "chars", "mob", "block", "detail", "logo"]
print({k: int((cat == k).sum()) for k in PASS_ORDER})

# ---- order: within each pass, go to the nearest unfinished shape and finish it before moving on
order, pos = [], np.array([W * 0.5, 0.0], np.float32)
A = np.array([it[0] for it in items]); B = np.array([it[-1] for it in items])
for k in PASS_ORDER:
    alive = cat == k
    face_items = {}
    for i in np.nonzero(alive)[0]:
        for f in ifaces[i]:
            face_items.setdefault(f, set()).add(i)

    def take(i):
        global pos
        da, db = np.hypot(*(A[i] - pos)), np.hypot(*(B[i] - pos))
        st = items[i] if da <= db else items[i][::-1]
        order.append((st, k))
        pos = st[-1]
        alive[i] = False
        for f in ifaces[i]:
            face_items.get(f, set()).discard(i)

    def nearest(cands):
        cands = np.asarray(list(cands))
        d = np.minimum(np.hypot(*(A[cands] - pos).T), np.hypot(*(B[cands] - pos).T))
        return int(cands[int(np.argmin(d))])

    while alive.any():
        if k == "logo":      # letters left to right: start from the leftmost unfinished piece
            cand = np.nonzero(alive)[0]
            j = int(cand[np.argmin(np.minimum(A[cand, 0], B[cand, 0]))])
        else:
            j = nearest(np.nonzero(alive)[0])
        fs = [f for f in ifaces[j] if face_items.get(f)]
        if not fs:
            take(j)
            continue
        f = min(fs, key=lambda f: len(face_items[f]))      # the smaller / more finished shape first
        while face_items.get(f):
            take(nearest(face_items[f]))

# ---- timeline: a list of segments (kind, points, cost); cost in "drawing pixels"
# seconds of drawing given to each pass (sums to SECONDS - LEAD - HOLD)
BUDGET = {"player": 8, "chars": 4, "mob": 9, "block": 16, "detail": 14, "logo": 7}
segs, pos = [], np.array([W * 0.5, -40.0], np.float32)
lifts = 0
for st, k in order:
    jump = float(np.hypot(*(st[0] - pos)))
    if jump > 3:                                    # pen up and over; tiny hops are drawn through
        segs.append(["up", np.array([pos, st[0]]), jump / LIFT_SPEED + LIFT_COST, k])
        lifts += 1
        segs.append(["down", st, length(st), k])
    else:
        joined = np.vstack([pos[None], st]) if jump > 0 else st
        segs.append(["down", joined, length(joined), k])
    pos = st[-1]
segs.append(["up", np.array([pos, [W * 0.92, H * 1.1]], np.float32), 60, "logo"])
draw_frames = int((SECONDS - LEAD - HOLD) * FPS)
scale = sum(BUDGET.values())
for k in BUDGET:                                     # convert costs to frames, pass by pass
    tot = sum(sg[2] for sg in segs if sg[3] == k)
    for sg in segs:
        if sg[3] == k:
            sg[2] = sg[2] / tot * BUDGET[k] / scale * draw_frames
segs = [tuple(sg[:3]) for sg in segs]
per_frame = 1.0
print("lifts", lifts, {k: f"{v}s" for k, v in BUDGET.items()})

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
print("frame shape", blank.shape, blank.dtype, "W,H", W, H, flush=True)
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
