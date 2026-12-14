"""Plan the in-game tracing video: every game tick of the player (position, held slot, where they mean to look)
and every video frame (which moment of game time it shows, and the camera's actual yaw/pitch).

Story: stand on the swirl floor holding leftover gradient blocks, place the last few missing blocks, toss the
leftovers, fly straight up looking down at the swirl, then trace the line art with the Scratch Map: map out and
looking at it while flying along each line, map put away (and a look up ahead) when flying to another spot.
The tracing speeds up into a time-lapse (short hops between nearby lines are cut out once it is fast), slows
down for the last letters, then the camera looks straight down at the finished map, and opens the big view.

Reads work/strokes.json (blender/export_strokes.py) and the floor layout; writes work/video/:
  setup.json  floor size, start spot, the holes to fill, the hotbar, tick events (place / drop)
  ticks.bin   int32 count, then per tick (state after that tick): float32 x, y, z (blocks from the floor's corner,
              y above the floor's top), int8 hotbar slot
  frames.bin  int32 count, then per frame: float64 game time in ticks, float32 yaw, float32 pitch, int8 flags (1 = big view)
"""
import json, os, struct
import numpy as np

FPS = 60
REAL = 20 / FPS                 # ticks per frame at real speed
HEIGHT = 150.0                  # tracing altitude above the floor
LONG = 30.0                     # gaps longer than this: put the map away, look up, fly there
JOIN = 1.6                      # gaps up to this are drawn through (as the pen animation does)
SLOW_RUNS = 3                   # the first pen-down runs are traced at real speed
TRACE_SECONDS = 110             # target length of the whole tracing part of the video
EMPTY, MAP = 0, 8               # hotbar slots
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
strokes = [np.asarray(s["pts"], np.float64) * S for s in src["strokes"]]
runs = [strokes[0]]
for st in strokes[1:]:
    if np.hypot(*(st[0] - runs[-1][-1])) <= JOIN:
        runs[-1] = np.vstack([runs[-1], st])
    else:
        runs.append(st)
print("strokes", len(strokes), "pen-down runs", len(runs))


def wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def yaw_of(d):
    return float(np.degrees(np.arctan2(-d[0], d[1])))


# ---- the tick timeline
P, SLOT, YAW, PITCH, KIND = [], [], [], [], []
events = []
pos = None
slot = 0
yaw = pitch = 0.0


def push(kind, n=1):
    for _ in range(n):
        P.append(pos.copy()); SLOT.append(slot); YAW.append(yaw); PITCH.append(pitch); KIND.append(kind)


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


def move(pts, vmax, acc, kind, pitch_fn, y_fn=None):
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
        yaw = float(np.interp(look, cum, head))
        pitch = pitch_fn(s / total)
        push(kind)
        i += 1


# ---- intro: the last few blocks
def pick_start():
    cx, cz = int(FW * 0.50), int(FH * 0.62)            # swirl centre
    best = None
    for r in range(28, 80, 4):
        for a in np.linspace(0, 2 * np.pi, 24, endpoint=False):
            px, pz = int(cx + r * np.cos(a)), int(cz + r * np.sin(a))
            row = [block_at(px + i, pz - 2) for i in range(-3, 4)]
            kinds = {b: row.count(b) for b in row}
            if len(kinds) == 2 and min(kinds.values()) >= 3:
                return px, pz, row
            if best is None and len(kinds) >= 2:
                best = (px, pz, row)
    return best


px, pz, row = pick_start()
holes = [(px + i, pz - 2, b) for i, b in zip(range(-3, 4), row)]
types = list(dict.fromkeys(b for *_, b in holes))
ramp = ["minecraft:" + b for b in ("pink_wool", "magenta_concrete_powder", "blue_ice", "packed_ice", "diamond_block",
                                   "emerald_block", "lime_concrete_powder", "gold_block", "yellow_concrete",
                                   "honeycomb_block", "orange_concrete_powder", "light_blue_concrete_powder")]
hotbar_ids = (types + [b for b in ramp if b not in types])[:8]
hotbar = [[i, b, int(rng.integers(9, 65))] for i, b in enumerate(hotbar_ids)]
print("start", px, pz, "holes", row)

pos = np.array([px + 0.5, 0.0, pz + 0.5])
eye = 1.62
slot = 0
yaw, pitch = 186.0, 38.0
hold(24, "intro")
order = sorted(range(len(holes)), key=lambda i: (types.index(holes[i][2]), holes[i][0]))
for n, i in enumerate(order):
    hx, hz, b = holes[i]
    s = types.index(b)
    if s != slot:
        hold(4, "intro")
        select(s, "intro")
        hold(6, "intro")
    d = np.array([hx + 0.5 - pos[0], hz + 0.5 - pos[2]])
    t_yaw = yaw_of(d)
    t_pitch = float(np.degrees(np.arctan2(eye + 1.0, np.hypot(*d))))
    turn(t_yaw, t_pitch, int(rng.integers(7, 11)), "intro")
    hold(int(rng.integers(2, 5)), "intro")
    events.append({"t": len(P), "type": "place", "i": int(i)})
    hold(int(rng.integers(3, 6)), "intro")
# toss the leftovers
hold(8, "intro")
turn(yaw + 25, 22.0, 12, "intro")
for s in range(len(hotbar)):
    select(s, "intro")
    hold(int(rng.integers(5, 8)), "intro")
    events.append({"t": len(P), "type": "drop"})
    hold(int(rng.integers(4, 7)), "intro")
    yaw += float(rng.normal(0, 2.0))
select(EMPTY, "intro")
hold(14, "intro")
turn(yaw - 15, 70.0, 14, "intro")
hold(6, "intro")

# ---- fly up, looking down at the swirl
RISE = 250
y_start, yaw_start, p_start = pos[1], yaw, pitch
for i in range(1, RISE + 1):
    t = i / RISE
    e = t * t * (3 - 2 * t) if t > 0.5 else 2 * t * t          # quick take-off, easing out at the top
    e = min(1.0, e)
    pos = pos.copy(); pos[1] = y_start + (HEIGHT - y_start) * e
    yaw = yaw_start + 75 * ease(t)
    pitch = p_start + (88 - p_start) * ease(min(1, t * 2.5))
    push("rise")
hold(12, "rise")


# ---- tracing
def pitch_trace(base):
    ph = rng.uniform(0, 6.28)
    return lambda f: base + 3.0 * np.sin(ph + 5.0 * f)


holding = False
trace_start_tick = len(P)
slow_end_tick = None
for r, run in enumerate(runs):
    start = run[0]
    gap = float(np.hypot(start[0] - pos[0], start[1] - pos[2]))
    if gap > LONG or not holding:
        if holding:
            hold(int(rng.integers(3, 6)), "long")
            select(EMPTY, "long")
            holding = False
        cur = np.array([pos[0], pos[2]])
        turn(yaw_of(start - cur), float(rng.uniform(14, 24)), int(rng.integers(10, 15)), "long")
        base_pitch = pitch
        move(np.array([cur, start]), 1.4, 0.05, "long", lambda f, b=base_pitch: b + 4 * np.sin(f * 3.1))
        first = run[min(len(run) - 1, 6)] - run[0]
        turn(yaw_of(first) if np.hypot(*first) > 0.3 else yaw, float(rng.uniform(54, 62)), int(rng.integers(9, 13)), "long")
        select(MAP, "long")
        holding = True
        hold(int(rng.integers(8, 12)), "long")          # the map comes up
    elif gap > JOIN:
        hold(2, "hop")
        select(EMPTY, "hop")
        move(np.array([[pos[0], pos[2]], start]), 0.9, 0.15, "hop", lambda f: 50.0)
        select(MAP, "hop")
        hold(4, "settle")
    else:
        run = np.vstack([[pos[0], pos[2]], run])
    vt = 0.32 if r < SLOW_RUNS else 0.8
    move(run, vt, 0.05, "trace", pitch_trace(float(rng.uniform(55, 61))))
    if r == SLOW_RUNS - 1:
        slow_end_tick = len(P)
trace_end_tick = len(P)

# ---- the end: look straight down at the finished map, then the big view
hold(12, "end")
turn(yaw + 8, 90.0, 34, "end")
hold(50, "end")
big_tick = len(P)
hold(80, "end")
end_tick = len(P)

P = np.array(P); SLOT = np.array(SLOT, np.int8); YAW = np.array(YAW); PITCH = np.array(PITCH)
KIND = np.array(KIND)
N = len(P)
print("ticks", N, {k: int((KIND == k).sum()) for k in np.unique(KIND)})

# ---- frames: which game time each frame shows
# visible game time skips the short hops (and the map settling after them) once the time-lapse is fast
skippable = np.isin(KIND, ["hop", "settle"]) & (np.arange(N) >= slow_end_tick)
vis = ~skippable
vis[0] = True
Vcum = np.concatenate([[0.0], np.cumsum(vis[1:].astype(np.float64))])   # visible time at each tick index
vis_ticks = np.nonzero(vis[1:])[0] + 1                                    # interval (n-1, n] is visible
v_slow = Vcum[slow_end_tick]
v_trace_end = Vcum[trace_end_tick]
v_end = Vcum[-1]


def v_to_t(v):
    """Visible time -> game time (ticks). Visible interval i spans game time (vis_ticks[i] - 1, vis_ticks[i]]."""
    i = min(int(np.floor(v)), len(vis_ticks) - 1)
    return vis_ticks[i] - 1 + (v - i)


def simulate(smax, ramp_up=420, ramp_dn=300, s_last=1.2):
    """Ticks per frame: real speed, ramp up (log), plateau, ramp down for the last letters, real speed at the end."""
    dn = [smax * (s_last / smax) ** ((k + 1) / ramp_dn) for k in range(ramp_dn)]
    dn_ticks = sum(dn)
    vs, ss = [], []
    v, f_up = 0.0, None
    k_dn = None
    while v < v_end:
        if v < v_slow:
            s = REAL
        elif v < v_trace_end:
            if f_up is None:
                f_up = len(vs)
            if k_dn is None and v_trace_end - v <= dn_ticks:
                k_dn = 0
            if k_dn is not None:
                s = dn[min(k_dn, ramp_dn - 1)]; k_dn += 1
            else:
                s = REAL * (smax / REAL) ** min(1.0, (len(vs) - f_up) / ramp_up)
        else:
            s = REAL
        vs.append(v); ss.append(s)
        v += s
    return np.array(vs), np.array(ss), f_up


lo, hi = 2.0, 200.0
for _ in range(40):
    smax = (lo * hi) ** 0.5
    vs, ss, f_up = simulate(smax)
    n_trace = int(((vs >= v_slow) & (vs < v_trace_end)).sum())
    if n_trace > TRACE_SECONDS * FPS:
        lo = smax
    else:
        hi = smax
vs, ss, f_up = simulate(smax)
T = np.array([v_to_t(v) for v in vs])
M = len(T)
print(f"frames {M} ({M / FPS:.1f} s), time-lapse up to {smax / REAL:.0f}x, trace part {n_trace / FPS:.0f} s")


# ---- the camera: follows where the player means to look, like a hand on a mouse (lag, overshoot, tremor)
def at(arr, t):
    i = np.clip(np.floor(t).astype(int), 0, N - 2)
    f = t - i
    return arr[i] * (1 - f) + arr[i + 1] * f


tgt_yaw, tgt_pitch = at(YAW, T), at(PITCH, T)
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
    w = float(np.clip(13.0 / np.sqrt(ss[i] / REAL), 2.2, 13.0))
    ty = cy + wrap(tgt_yaw[i] - cy)
    ay = w * w * (ty - cy) - 2 * zeta * w * vy
    ap = w * w * (tgt_pitch[i] - cp) - 2 * zeta * w * vp
    vy += ay * dt; vp += ap * dt
    cy += vy * dt; cp += vp * dt
    cam[i] = cy, min(89.95, max(-89.9, cp))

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
        fh.write(struct.pack("<dffb", float(T[i]), float(cam[i, 0]), float(cam[i, 1]), int(flags[i])))
json.dump({"floor": [FW, FH], "start": [px + 0.5, pz + 0.5], "height": HEIGHT,
           "holes": [[hx, hz, b] for hx, hz, b in holes], "hotbar": hotbar, "mapSlot": MAP, "events": events,
           "ticks": N, "frames": M, "bigFrame": big_frame},
          open(f"{OUT}/setup.json", "w", encoding="utf-8"), indent=1)
print("wrote", OUT, "big view at frame", big_frame)
