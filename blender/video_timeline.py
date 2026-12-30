"""Plan the in-game tracing video: every game tick of the player (position, held slot, where they mean to look)
and every video frame (which moment of game time it shows, and the camera's actual yaw/pitch).

Story: high in the sky looking down at the swirl floor, empty-handed; the Scratch Map (hotbar slot 1) comes up and
the first line is a long one down Steve's side, at real speed, so it's plain what is happening. Then the rest of
the line art, the map staying in hand: between lines the pen is lifted (/scratchmap pen up) instead of the map
being put away, and for far spots the player looks up a little while flying there.
The tracing speeds up into a time-lapse (short hops between nearby lines are cut out once it is fast), slows
down for the last letters, then the camera looks straight down at the finished map, and opens the big view.

Reads work/strokes.json (blender/export_strokes.py) and the floor layout; writes work/video/:
  setup.json  floor size, start spot and height, the hotbar, tick events (pen up / down)
  ticks.bin   int32 count, then per tick (state after that tick): float32 x, y, z (blocks from the floor's corner,
              y above the floor's top), int8 hotbar slot
  frames.bin  int32 count, then per frame: float64 game time in ticks, float32 camera yaw, float32 pitch,
              float32 facing (the way the player is going: the map marker), int8 flags (1 = big view)
"""
import json, os, struct
import numpy as np

FPS = 60
REAL = 20 / FPS                 # ticks per frame at real speed
HEIGHT = 40.0                   # tracing altitude above the floor
LONG = 30.0                     # gaps longer than this: look up a little and fly there (pen up)
JOIN = 1.6                      # gaps up to this are drawn through (as the pen animation does)
FIRST_SPEED = 0.5               # blocks per tick on the first line (creative flying pace), shown at real speed
TIMELAPSE_SECONDS = 54          # target length of the sped-up part of the video (the real-speed bits excluded)
MAP, EMPTY = 0, 1               # hotbar slots: the map in the first one
FINAL_YAW = -90.0               # facing +x (left to right along the logo) for the real-speed finish
OUT = "work/video"
rng = np.random.default_rng(20261213)

# ---- floor layout (scale 1: one block per layout pixel)
LAY = "mod/src/main/resources/data/scratchmap/layout"
raw = open(f"{LAY}/layout.bin", "rb").read()
FW, FH = struct.unpack("<HH", raw[:4])
lay = np.frombuffer(raw[4:], np.uint8).reshape(FH, FW)
palette = json.load(open(f"{LAY}/palette.json", encoding="utf-8"))
block_at = lambda x, z: palette[int(lay[z, x])]

# ---- strokes in floor blocks, joined into pen-down runs
src = json.load(open("work/strokes.json", encoding="utf-8"))
S = FW / src["w"]
ALL = [np.asarray(s["pts"], np.float64) for s in src["strokes"]]


FIRST_AT = ((874.0, 763.0), (875.0, 771.0))   # the opening line's first stroke (line-art px): from, towards


def first_line():
    """The opening line: from Steve's armpit down his side and leg to his foot (strokes chained end to end while
    they keep going roughly the same way), long and plain enough to watch being drawn. Its first stroke is found
    by place, not by index, so re-exporting the strokes can't move it."""
    def unit(v):
        n = np.linalg.norm(v)
        return v / n if n > 1e-9 else v
    ok = [i for i, st in enumerate(src["strokes"]) if st["kind"] == "player" and len(ALL[i]) > 1]
    seed = min(ok, key=lambda i: np.linalg.norm(ALL[i][-1] - FIRST_AT[0]) + np.linalg.norm(ALL[i][0] - FIRST_AT[1]))
    path, used = [ALL[seed][::-1]], {seed}
    while True:
        end = path[-1][-1]
        d = unit(path[-1][-1] - path[-1][max(0, len(path[-1]) - 6)])
        best = None
        for i in ok:
            if i in used:
                continue
            for q in (ALL[i], ALL[i][::-1]):
                if np.linalg.norm(q[0] - end) <= 2.5:
                    c = float(d @ unit(q[min(len(q) - 1, 5)] - q[0]))
                    if c > 0.6 and (best is None or c > best[0]):
                        best = (c, i, q)
        length = sum(float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum()) for q in path)
        if best is None or length > 175:                # about 95 blocks: shoulder to foot
            return np.vstack(path), used
        used.add(best[1]); path.append(best[2])


first, first_ids = first_line()
keep = [i for i, st in enumerate(src["strokes"]) if st["kind"] != "logo" and i not in first_ids]
# the rest of the players pass carries on from where the first line ends (nearest line next) instead of jumping
# back to where the original order started
pk = [i for i in keep if src["strokes"][i]["kind"] == "player"]
rest = [i for i in keep if src["strokes"][i]["kind"] != "player"]
chain, at, left = [], first[-1], set(pk)
while left:
    i = min(left, key=lambda j: min(np.linalg.norm(ALL[j][0] - at), np.linalg.norm(ALL[j][-1] - at)))
    st = ALL[i] if np.linalg.norm(ALL[i][0] - at) <= np.linalg.norm(ALL[i][-1] - at) else ALL[i][::-1]
    chain.append(st); at = st[-1]; left.discard(i)
strokes = [first * S] + [st * S for st in chain] + [ALL[i] * S for i in rest]
skinds = ["player"] * (1 + len(chain)) + [src["strokes"][i]["kind"] for i in rest]
print("first line", len(first_ids), "strokes,", round(float(np.linalg.norm(np.diff(first * S, axis=0), axis=1).sum()), 1), "blocks")
logo_pts = np.vstack([np.asarray(s["pts"], np.float64) * S for s in src["strokes"] if s["kind"] == "logo"])
runs, run_kind = [strokes[0]], [skinds[0]]
for st, kd in zip(strokes[1:], skinds[1:]):
    if np.hypot(*(st[0] - runs[-1][-1])) <= JOIN:
        runs[-1] = np.vstack([runs[-1], st])
    else:
        runs.append(st); run_kind.append(kd)


def logo_fill():
    """The logo's letters are solid shapes, not lines: scribble them in, back and forth in rows one pen width apart.

    Works on the map's pixels (2 per block) with the same line-art mask /scratchmap trace uses; a row's pen (a disc
    3 pixels wide) covers the row and one pixel either side, so rows 3 pixels apart fill the shape. A row joins the
    one before it (pen staying down) only where the step between them is inside the letter."""
    import cv2
    g = cv2.imread(f"{LAY}/guide.png", cv2.IMREAD_UNCHANGED)[..., 3]
    m = cv2.resize(g, (FW * 2, FH * 2), interpolation=cv2.INTER_LINEAR) >= 90
    x0, z0 = np.floor(logo_pts.min(0) * 2).astype(int) - 6
    x1, z1 = np.ceil(logo_pts.max(0) * 2).astype(int) + 6
    box = m[z0:z1, x0:x1]
    out = []
    flip = False
    prev = None                                   # (row, a, b, path) of the open run
    for y in range(1, box.shape[0] - 1, 3):
        row = box[y]
        segs, a = [], None
        for x in range(box.shape[1] + 1):
            on = x < box.shape[1] and row[x]
            if on and a is None:
                a = x
            elif not on and a is not None:
                segs.append((a, x - 1)); a = None
        if flip:
            segs = [(b, a) for a, b in segs[::-1]]
        flip = not flip
        new_prev = None
        for a, b in segs:
            pts = [[x0 + a + 0.5, z0 + y + 0.5], [x0 + b + 0.5, z0 + y + 0.5]]
            if prev is not None and new_prev is None:
                py_, pb = prev[0], prev[2]
                lo_, hi_ = min(a, b), max(a, b)
                if lo_ <= pb <= hi_ and box[py_:y + 1, pb].all():
                    prev[3].append([x0 + pb + 0.5, z0 + y + 0.5])
                    prev[3].extend(pts if pts[0][0] == x0 + pb + 0.5 else [[x0 + a + 0.5, z0 + y + 0.5], pts[1]])
                    new_prev = (y, a, b, prev[3])
                    continue
            path = list(pts)
            out.append(path)
            if new_prev is None:
                new_prev = (y, a, b, path)
        prev = new_prev
    # left to right, letter by letter
    return [np.asarray(p) / 2 for p in sorted(out, key=lambda p: (min(q[0] for q in p) // 24, p[0][1]))]


logo_runs = logo_fill()
runs += logo_runs
run_kind += ["logo"] * len(logo_runs)
print("strokes", len(strokes), "pen-down runs", len(runs), "of which logo fill", len(logo_runs))
FINAL_LEN = 10.0                # the last ~10 blocks of line are traced slowly, at real speed
final_from = len(runs) - 1
acc_len = 0.0
while final_from > 0:
    acc_len += float(np.linalg.norm(np.diff(runs[final_from], axis=0), axis=1).sum())
    if acc_len >= FINAL_LEN:
        break
    final_from -= 1
STEADY_LEN = 450.0              # the last ~450 blocks of path (where the time-lapse slows back down) keep one heading
steady_from = len(runs) - 1
acc_len = 0.0
while steady_from > 0:
    acc_len += float(np.linalg.norm(np.diff(runs[steady_from], axis=0), axis=1).sum()) + 1.5   # + the hop before it
    if acc_len >= STEADY_LEN:
        break
    steady_from -= 1


def wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def yaw_of(d):
    return float(np.degrees(np.arctan2(-d[0], d[1])))


# ---- the tick timeline
P, SLOT, YAW, PITCH, KIND, PASS = [], [], [], [], [], []
cur_pass = "open"
events = []
pos = None
slot = 0
yaw = pitch = 0.0


def push(kind, n=1):
    for _ in range(n):
        P.append(pos.copy()); SLOT.append(slot); YAW.append(yaw); PITCH.append(pitch); KIND.append(kind)
        PASS.append(cur_pass)


def ease(t):
    return t * t * (3 - 2 * t)


def turn(yaw_t, pitch_t, n, kind):
    """Stand still while turning the head to (yaw_t, pitch_t) over n ticks."""
    global yaw, pitch
    y0, p0 = yaw, pitch
    y1 = y0 + wrap(yaw_t - y0)
    for i in range(1, n + 1):
        e = ease(i / n)
        yaw, pitch = y0 + (y1 - y0) * e, p0 + (pitch_t - p0) * e
        push(kind)


def hold(n, kind):
    push(kind, n)


def select(s, kind):
    global slot
    slot = s
    push(kind)


def resample(pts, step=0.25):
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    if cum[-1] < 1e-6:
        return pts[:1], cum[:1]
    s = np.arange(0, cum[-1] + step, step)
    s[-1] = min(s[-1], cum[-1])
    return np.stack([np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])], 1), s


def move(pts, vmax, acc, kind, pitch_fn, y_fn=None, fixed_yaw=None):
    """Fly along a polyline (x, z) with a trapezoid speed profile, facing where you're going."""
    global pos, yaw, pitch
    dense, cum = resample(pts)
    total = cum[-1]
    if total < 1e-6:
        return
    # heading from a smoothed copy of the path (pixel staircases shouldn't twitch the view)
    k = 12
    pad = np.vstack([np.repeat(dense[:1], k, 0), dense, np.repeat(dense[-1:], k, 0)])
    sm = np.stack([np.convolve(pad[:, i], np.ones(2 * k + 1) / (2 * k + 1), "valid") for i in (0, 1)], 1)
    d = np.gradient(sm, axis=0)
    head = np.degrees(np.unwrap(np.arctan2(-d[:, 0], d[:, 1])))
    if total < 1.0:
        head[:] = yaw_of(pts[-1] - pts[0])
    head = yaw + wrap(head[0] - yaw) + (head - head[0])
    v, s, i = 0.0, 0.0, 0
    while s < total - 1e-9:
        rem = total - s
        v = min(vmax, v + acc, max(acc, np.sqrt(2 * acc * rem)))
        s = min(total, s + v)
        x = np.interp(s, cum, dense[:, 0]); z = np.interp(s, cum, dense[:, 1])
        y = pos[1] if y_fn is None else y_fn(s / total)
        pos = np.array([x, y, z])
        look = min(total, s + 1.5)                      # look a little ahead
        yaw = float(np.interp(look, cum, head)) if fixed_yaw is None else fixed_yaw
        pitch = pitch_fn(s / total)
        push(kind)
        i += 1


# ---- opening: in the sky above the first line, looking down at the swirl, then the map comes up
hotbar = []
start_xz = runs[0][0]
pos = np.array([start_xz[0], HEIGHT, start_xz[1]])
slot = EMPTY
d0 = runs[0][min(len(runs[0]) - 1, 12)] - runs[0][0]
# looking out across the floor (not down at it), panning past the swirl's centre, so it reads as huge
centre = np.array([FW * 0.50, FH * 0.62])
to_c = yaw_of(centre - start_xz) if np.hypot(*(centre - start_xz)) > 20 else yaw_of(d0)
yaw, pitch = to_c, 30.0
for i in range(28):                                 # look left...
    yaw = to_c - 40.0 * ease((i + 1) / 28)
    push("open")
for i in range(44):                                 # ...then sweep right across the swirl
    e = ease((i + 1) / 44)
    yaw = to_c - 40.0 + 80.0 * e; pitch = 30.0 + 4.0 * e
    push("open")
turn(yaw_of(d0), 57.0, 22, "open")
select(MAP, "open")
hold(14, "open")                                    # the map comes up


# ---- tracing
def pitch_trace(base):
    ph = rng.uniform(0, 6.28)
    return lambda f: base + 3.0 * np.sin(ph + 5.0 * f)


trace_start_tick = len(P)
slow_end_tick = None
final_tick = None
FIRST_REAL = 90                 # ticks of the first line shown at real speed before the time-lapse takes over
for r, run in enumerate(runs):
    cur_pass = run_kind[r]
    if r == final_from:
        final_tick = len(P)
    if r == steady_from:
        # the end (filling the logo's rows, back and forth, as the time-lapse slows to real speed): face one way,
        # along the logo, and slide back and forth like scribbling, instead of spinning round at every row and hop
        turn(FINAL_YAW, pitch, 30, "trace")
        steady_yaw = yaw                                # the same angle, unwound to where the view already is
    fy = steady_yaw if r >= steady_from else None
    start = run[0]
    gap = float(np.hypot(start[0] - pos[0], start[1] - pos[2]))
    if r > 0 and gap > JOIN:
        hold(2, "hop")
        events.append({"t": len(P), "type": "pen", "down": False})
        if gap > LONG:
            cur = np.array([pos[0], pos[2]])
            turn(yaw_of(start - cur), float(rng.uniform(38, 44)), int(rng.integers(8, 12)), "long")
            base_pitch = pitch
            move(np.array([cur, start]), 1.4, 0.05, "long", lambda f, b=base_pitch: b + 3 * np.sin(f * 3.1))
            first_d = run[min(len(run) - 1, 6)] - run[0]
            turn(yaw_of(first_d) if np.hypot(*first_d) > 0.3 else yaw, float(rng.uniform(54, 62)), int(rng.integers(8, 12)), "long")
        else:
            move(np.array([[pos[0], pos[2]], start]), 0.3 if r >= final_from else 0.9, 0.05 if r >= final_from else 0.15, "hop",
                 lambda f: pitch, fixed_yaw=fy)
        events.append({"t": len(P), "type": "pen", "down": True})
        hold(3, "settle")
    elif r > 0:
        run = np.vstack([[pos[0], pos[2]], run])
    vt = FIRST_SPEED if r == 0 else 0.32 if r >= final_from else 0.8
    t_run = len(P)
    move(run, vt, 0.05 if r else 0.03, "trace", pitch_trace(float(rng.uniform(55, 61))), fixed_yaw=fy)
    if r == 0:
        slow_end_tick = min(len(P), t_run + FIRST_REAL)
trace_end_tick = len(P)

# ---- the end: look straight down at the finished map, then the big view
hold(12, "end")
turn(yaw + 8, 90.0, 34, "end")
hold(50, "end")
big_tick = len(P)
hold(131, "end")                                    # the big view, held
end_tick = len(P)

PASS = np.array(PASS); P = np.array(P); SLOT = np.array(SLOT, np.int8); YAW = np.array(YAW); PITCH = np.array(PITCH)
KIND = np.array(KIND)
N = len(P)
print("ticks", N, {k: int((KIND == k).sum()) for k in np.unique(KIND)})

# ---- frames: which game time each frame shows
# visible game time skips the short hops (and the map settling after them) once the time-lapse is fast
skippable = np.isin(KIND, ["hop", "settle"]) & (np.arange(N) >= slow_end_tick) & (np.arange(N) < final_tick)
vis = ~skippable
vis[0] = True
Vcum = np.concatenate([[0.0], np.cumsum(vis[1:].astype(np.float64))])   # visible time at each tick index
vis_ticks = np.nonzero(vis[1:])[0] + 1                                    # interval (n-1, n] is visible
v_slow = Vcum[slow_end_tick]
v_trace_end = Vcum[trace_end_tick]
v_final = Vcum[final_tick]
v_end = Vcum[-1]


def v_to_t(v):
    """Visible time -> game time (ticks). Visible interval i spans game time (vis_ticks[i] - 1, vis_ticks[i]]."""
    i = min(int(np.floor(v)), len(vis_ticks) - 1)
    return vis_ticks[i] - 1 + (v - i)


DETAIL_BOOST = 4.0              # the detail/foliage pass and the logo run this much faster than the rest
boost_v = np.where(np.isin(PASS[vis_ticks], ["detail", "logo"]), DETAIL_BOOST, 1.0)       # per visible tick


def simulate(smax, ramp_up=240, ramp_dn=200, s_last=REAL):
    """Ticks per frame: real speed, ramp up (log), plateau, ramp down for the last letters, real speed at the end."""
    top = smax * boost_v[min(int(v_final), len(boost_v) - 1)]          # the speed the slow-down starts from
    dn = [top * (s_last / top) ** ((k + 1) / ramp_dn) for k in range(ramp_dn)]
    dn_ticks = sum(dn)
    vs, ss = [], []
    v, f_up = 0.0, None
    k_dn = None
    m = 1.0                                         # speed multiplier, easing between passes
    while v < v_end:
        if v < v_slow:
            s = REAL
        elif v < v_trace_end:
            if f_up is None:
                f_up = len(vs)
            if k_dn is None and v_final - v <= dn_ticks:
                k_dn = 0
            if v >= v_final:
                s = REAL
            elif k_dn is not None:
                s = dn[min(k_dn, ramp_dn - 1)]; k_dn += 1
            else:
                m += (boost_v[min(int(v), len(boost_v) - 1)] - m) * 0.03
                s = REAL * (smax / REAL) ** min(1.0, (len(vs) - f_up) / ramp_up) * m
        else:
            s = REAL
        vs.append(v); ss.append(s)
        v += s
    return np.array(vs), np.array(ss), f_up


lo, hi = 2.0, 200.0
for _ in range(40):
    smax = (lo * hi) ** 0.5
    vs, ss, f_up = simulate(smax)
    n_trace = int((ss > REAL * 1.02).sum())
    if n_trace > TIMELAPSE_SECONDS * FPS:
        lo = smax
    else:
        hi = smax
vs, ss, f_up = simulate(smax)
T = np.array([v_to_t(v) for v in vs])
M = len(T)
print(f"frames {M} ({M / FPS:.1f} s), time-lapse up to {smax / REAL:.0f}x, time-lapse part {n_trace / FPS:.1f} s")


# ---- the camera: follows where the player means to look, like a hand on a mouse (lag, overshoot, tremor)
def at(arr, t):
    i = np.clip(np.floor(t).astype(int), 0, N - 2)
    f = t - i
    return arr[i] * (1 - f) + arr[i + 1] * f


# where the player is heading, averaged over the stretch of game time around each frame (~0.5 s of video: a few
# ticks at real speed, hundreds in the fast time-lapse), so the view points along the way the lines are being
# drawn instead of whipping through every turn the time-lapse squeezes into one frame
VIEW_AVG = 0.5
# heading = the net direction the pen moved while drawing (plus a little of the intended heading, which also
# covers turning on the spot and the flights between lines)
uy = np.radians(YAW)
step = np.vstack([[0, 0], np.diff(P[:, [0, 2]], axis=0)]) * (KIND == "trace")[:, None]
hx = -step[:, 0] + 0.05 * -np.sin(uy); hz = step[:, 1] + 0.05 * np.cos(uy)   # yaw_of: atan2(-dx, dz)
cs_s = np.concatenate([[0], np.cumsum(hx)]); cs_c = np.concatenate([[0], np.cumsum(hz)])
cs_p = np.concatenate([[0], np.cumsum(PITCH)])
half = np.maximum(2.0, ss * FPS * VIEW_AVG / 2)
lo_i = np.clip(np.round(T - half).astype(int), 0, N - 1); hi_i = np.clip(np.round(T + half).astype(int) + 1, 1, N)
hi_i = np.maximum(hi_i, lo_i + 1)
n_win = hi_i - lo_i
avg_yaw = np.degrees(np.arctan2((cs_s[hi_i] - cs_s[lo_i]) / n_win, (cs_c[hi_i] - cs_c[lo_i]) / n_win))
avg_pitch = (cs_p[hi_i] - cs_p[lo_i]) / n_win
# continuous yaw (no ±180 jumps) near the exact heading at real speed
tgt_yaw = np.degrees(np.unwrap(np.radians(avg_yaw)))
tgt_pitch = avg_pitch
tt = np.arange(M) / FPS


def wobble(amp, freqs):
    out = np.zeros(M)
    for fq in freqs:
        out += np.sin(2 * np.pi * fq * tt + rng.uniform(0, 6.28)) / len(freqs) ** 0.5
    return amp * out


# small corrections a player makes now and then
corr_y, corr_p = np.zeros(M), np.zeros(M)
f = 0
while f < M:
    f += int(rng.integers(40, 130))
    if f < M:
        corr_y[f:] += rng.normal(0, 0.9); corr_p[f:] += rng.normal(0, 0.5)
tgt_yaw = tgt_yaw + wobble(0.55, [0.23, 0.61, 1.37]) + wobble(0.08, [4.1, 6.7]) + corr_y * 0.6
tgt_pitch = tgt_pitch + wobble(0.4, [0.19, 0.53, 1.21]) + wobble(0.06, [3.7, 7.3]) + corr_p * 0.6

cam = np.zeros((M, 2))
cy, cp, vy, vp = tgt_yaw[0], tgt_pitch[0], 0.0, 0.0
dt, zeta = 1 / FPS, 0.78
for i in range(M):
    w = float(np.clip(13.0 / np.sqrt(ss[i] / REAL), 6.0, 13.0))   # the target is already smoothed
    ty = cy + wrap(tgt_yaw[i] - cy)
    ay = w * w * (ty - cy) - 2 * zeta * w * vy
    ap = w * w * (tgt_pitch[i] - cp) - 2 * zeta * w * vp
    vy += ay * dt; vp += ap * dt
    cy += vy * dt; cp += vp * dt
    cam[i] = cy, min(89.95, max(-89.9, cp))

# the marker on the map shows the way the player faces at that moment of game time (the camera above is smoothed
# for watching, which in the time-lapse lags far behind the many quick turns)
head = at(YAW, T)
# the view faces exactly the way the player is going (the same heading the map marker shows), in the time-lapse too:
# the held map stays put in the frame while the world swings around it. A little hand tremor only at real speed.
CAMERA_EXACT = True
if CAMERA_EXACT:
    real = np.clip((2.0 * REAL - ss) / REAL, 0.0, 1.0)
    cam[:, 0] = head + real * (wobble(0.5, [0.23, 0.61, 1.37]) + wobble(0.08, [4.1, 6.7]))
    # in the time-lapse: a little drift and frame-to-frame jitter in the view's pitch, which moves the held map a
    # touch (the hands' own sway is added in Video.beforeRender), so it reads as a person, sped up
    tl = 1.0 - real
    step_j = np.repeat(rng.normal(0, 0.14, M // 8 + 2), 8)[:M]             # a nudge every 8 frames, eased
    step_j = np.convolve(step_j, np.ones(8) / 8, "same")
    cam[:, 1] = np.minimum(89.95, cam[:, 1] + tl * (wobble(0.45, [0.22, 0.5]) + step_j))
# once the tracing is done: no tremor or wobble, just the turn to look straight down (eased in over half a second)
calm = np.clip((T - trace_end_tick) / (0.5 * FPS * REAL), 0.0, 1.0)
cam[:, 0] = cam[:, 0] * (1 - calm) + head * calm
cam[:, 1] = np.minimum(89.95, cam[:, 1] * (1 - calm) + at(PITCH, T) * calm)
big_frame = int(np.searchsorted(T, big_tick))
flags = np.zeros(M, np.int8)
flags[big_frame:] = 1
# hold the camera really still at the very end, straight down
end_frames = T >= big_tick - 50
cam[end_frames, 1] = np.minimum(cam[end_frames, 1], 89.95)

os.makedirs(OUT, exist_ok=True)
with open(f"{OUT}/ticks.bin", "wb") as fh:
    fh.write(struct.pack("<i", N))
    for i in range(N):
        fh.write(struct.pack("<fffb", *P[i], int(SLOT[i])))
with open(f"{OUT}/frames.bin", "wb") as fh:
    fh.write(struct.pack("<i", M))
    for i in range(M):
        fh.write(struct.pack("<dfffb", float(T[i]), float(cam[i, 0]), float(cam[i, 1]), float(head[i]), int(flags[i])))
json.dump({"floor": [FW, FH], "start": [float(P[0, 0]), float(P[0, 2])], "startY": float(P[0, 1]), "height": HEIGHT,
           "holes": [], "hotbar": hotbar, "mapSlot": MAP, "events": events,
           "ticks": N, "frames": M, "bigFrame": big_frame},
          open(f"{OUT}/setup.json", "w", encoding="utf-8"), indent=1)
print("wrote", OUT, "big view at frame", big_frame)
