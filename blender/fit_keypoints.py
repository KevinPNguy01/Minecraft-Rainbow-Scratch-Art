"""Fit Steve's and Alex's poses to keypoints measured in the key art (no rendering).

Each keypoint is a point on the model (part-local, model pixels) with its target picture
position. Coordinate descent over position, scale, body rotation, limb rotations and the
held item minimises the squared picture distance. Saves into blender/poses.json.

Run: blender -b -P blender/fit_keypoints.py
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import proj  # noqa: E402
import render  # noqa: E402

# (part, local point in model pixels, target picture (u, v), weight); part "item:<tex>"
# with point "grip" / "tip" uses the held item's origin / far corner.
KEYS = {
    "steve": [
        ("head", (-4, -4, 8), (510, 382), 1.0), ("head", (4, -4, 8), (563, 392), 1.0),
        ("head", (-4, -4, 0), (512, 432), 1.0), ("head", (4, -4, 0), (562, 440), 1.0),
        ("body", (-4, -2, 12), (505, 440), 1.0), ("body", (4, -2, 12), (555, 436), 1.0),
        ("body", (-4, -2, 0), (510, 485), 1.0), ("body", (4, -2, 0), (548, 483), 1.0),
        ("arm_r", (-1, 0, -10), (467, 435), 1.0),
        ("leg_r", (0, 0, -12), (505, 540), 1.0),
        ("leg_l", (0, 0, -12), (553, 515), 0.7),
        ("item:iron_sword", "grip", (470, 433), 1.0),
        ("item:iron_sword", "tip", (443, 388), 1.0),
    ],
    "alex": [
        ("head", (-4, -4, 8), (577, 395), 1.0), ("head", (4, -4, 8), (628, 397), 1.0),
        ("head", (-4, -4, 0), (580, 447), 1.0), ("head", (4, -4, 0), (628, 450), 1.0),
        ("body", (-4, -2, 12), (580, 447), 1.0), ("body", (4, -2, 12), (627, 447), 1.0),
        ("body", (-4, -2, 0), (583, 500), 1.0), ("body", (4, -2, 0), (625, 500), 1.0),
        ("arm_r", (-0.5, 0, -10), (552, 478), 1.0),
        ("arm_l", (0.5, 0, -10), (655, 445), 1.0),
        ("leg_r", (0, 0, -12), (595, 556), 1.0),
        ("leg_l", (0, 0, -12), (626, 512), 0.7),
        ("item:diamond_pickaxe", "grip", (657, 447), 1.0),
        ("item:diamond_pickaxe", "tip", (668, 412), 1.0),
    ],
    "creeper": [
        ("head", (-4, -4, 8), (400, 320), 1.0), ("head", (4, -4, 8), (435, 320), 1.0),
        ("head", (-4, -4, 0), (400, 350), 1.0), ("head", (4, -4, 0), (435, 350), 1.0),
        ("leg_fr", (0, 0, -6), (406, 400), 1.0), ("leg_fl", (0, 0, -6), (428, 400), 1.0),
    ],
    "skeleton": [
        ("head", (-4, -4, 8), (242, 395), 1.0), ("head", (4, -4, 8), (268, 395), 1.0),
        ("head", (-4, -4, 0), (242, 418), 1.0), ("head", (4, -4, 0), (268, 418), 1.0),
        ("leg_r", (0, 0, -12), (254, 484), 1.0), ("leg_l", (0, 0, -12), (266, 492), 1.0),
    ],
    "sheep": [
        ("head", (-3, -6, 4), (433, 445), 1.0), ("head", (3, -6, 4), (458, 452), 1.0),
        ("head", (-3, -6, -2), (433, 480), 1.0), ("head", (3, -6, -2), (458, 478), 1.0),
        ("leg_fr", (0, 0, -12), (440, 526), 0.7), ("leg_br", (0, 0, -12), (416, 520), 0.7),
        ("body", (0, -8, 0), (395, 468), 0.5),
    ],
    "pig": [
        ("head", (-4, -8, 4), (650, 302), 1.0), ("head", (4, -8, 4), (676, 300), 1.0),
        ("head", (-4, -8, -4), (652, 328), 1.0), ("head", (4, -8, -4), (677, 330), 1.0),
        ("leg_fr", (0, 0, -6), (676, 352), 0.7), ("leg_br", (0, 0, -6), (712, 357), 0.7),
    ],
    "zombie": [
        ("head", (-4, -4, 8), (832, 383), 1.0), ("head", (4, -4, 8), (856, 383), 1.0),
        ("head", (-4, -4, 0), (833, 410), 1.0), ("head", (4, -4, 0), (856, 412), 1.0),
        ("arm_r", (-1, 0, -10), (812, 428), 0.7), ("arm_l", (1, 0, -10), (880, 415), 0.7),
        ("leg_r", (0, 0, -12), (830, 480), 1.0), ("leg_l", (0, 0, -12), (857, 500), 1.0),
    ],
    "chicken": [
        ("head", (-2, -2, 6), (655, 527), 1.0), ("head", (2, -2, 6), (684, 527), 1.0),
        ("head", (-2, -2, 0), (655, 565), 1.0), ("head", (2, -2, 0), (684, 565), 1.0),
        ("leg_r", (0.5, -1.5, -5), (655, 600), 1.0), ("leg_l", (0.5, -1.5, -5), (688, 600), 1.0),
    ],
    "enderman": [
        ("head", (-4, -4, 8), (779, 263), 1.0), ("head", (4, -4, 8), (801, 263), 1.0),
        ("head", (-4, -4, 0), (779, 287), 1.0), ("head", (4, -4, 0), (801, 287), 1.0),
        ("body", (0, 0, 6), (790, 320), 0.5),
    ],
    "rabbit": [
        ("head", (0, -1.5, 2.5), (990, 405), 1.0), ("ear_l", (0, 0.5, 5), (1008, 380), 1.0),
        ("body", (0, -5, 3), (1010, 420), 1.0), ("foot_r", (0, -3, 0), (1015, 433), 1.0),
    ],
    "bat": [
        ("head", (0, 0, 1.5), (592, 305), 1.0),
        ("wing_r", (-8, 0, -2.5), (563, 312), 1.0), ("wing_l", (8, 0, -2.5), (611, 273), 1.0),
    ],
}
OVERLAY = {"hat", "jacket", "sleeve_r", "sleeve_l", "pants_r", "pants_l"}


def point(ent, part, p):
    if part.startswith("item:"):
        o = ent.items[part[5:]]
        if p == "grip":
            return o.matrix_world.translation
        return o.matrix_world @ o.data.vertices[2].co
    return ent.parts[part].matrix_world @ Vector(p)


def cost(ent, keys):
    bpy.context.view_layer.update()
    c = 0.0
    for part, p, (tu, tv), wgt in keys:
        u, v = proj.project(*point(ent, part, p))
        c += wgt * ((u - tu) ** 2 + (v - tv) ** 2)
    return c


def get(st, path):
    for p in path:
        st = st[p]
    return st


def put(st, path, val):
    for p in path[:-1]:
        st = st[p]
    st[path[-1]] = val


def fit(ent, keys):
    st = render.get_state(ent)
    Y = ent.root.location.y
    steps = {("loc", 0): 0.02 * Y, ("loc", 1): 0.02 * Y, ("scale",): 0.05 * st["scale"]}
    for a in range(3):
        steps[("root", a)] = 8.0
    for k, o in ent.parts.items():
        if k in OVERLAY or o.parent != ent.root:
            continue
        for a in range(3):
            steps[("parts", k, a)] = 12.0
    for k in ent.items:
        steps[("items", k, 0)] = 1.5
        steps[("items", k, 1)] = 1.5
        steps[("items", k, 2)] = 12.0
    render.set_state(ent, st)
    best = cost(ent, keys)
    print(ent.name, "start", round(best, 1), flush=True)
    for _ in range(12):
        improved = True
        while improved:
            improved = False
            for path, step in steps.items():
                for sgn in (1, -1):
                    trial = json.loads(json.dumps(st))
                    put(trial, path, get(st, path) + sgn * step)
                    render.set_state(ent, trial)
                    c = cost(ent, keys)
                    if c < best - 1e-3:
                        best, st, improved = c, trial, True
                        break
                else:
                    render.set_state(ent, st)
        for k in steps:
            steps[k] *= 0.6
    render.set_state(ent, st)
    n = sum(w for *_, w in keys)
    print(ent.name, "rms px", round(math.sqrt(best / n), 2), flush=True)
    return st


def main():
    sc, w, ents = render.build_scene()
    data = json.loads(render.POSES.read_text(encoding="utf-8")) if render.POSES.exists() else {}
    import os
    only = os.environ.get("FIT")
    for name, keys in KEYS.items():
        if only and name not in only.split(","):
            continue
        data[name] = fit(ents[name], keys)
    render.POSES.write_text(json.dumps(data, indent=1), encoding="utf-8")


main()
