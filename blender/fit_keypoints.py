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
        ("head", (0, 0, 4), (537, 410), 2.0),
        ("body", (0, 0, 6), (522, 468), 1.0),
        ("arm_r", (-1, 0, -10), (467, 435), 1.0),
        ("leg_r", (0, 0, -12), (505, 540), 1.0),
        ("leg_l", (0, 0, -12), (553, 515), 0.7),
        ("item:iron_sword", "grip", (470, 433), 1.0),
        ("item:iron_sword", "tip", (443, 388), 1.0),
    ],
    "alex": [
        ("head", (0, 0, 4), (603, 422), 2.0),
        ("body", (0, 0, 6), (603, 474), 1.0),
        ("arm_r", (-0.5, 0, -10), (552, 478), 1.0),
        ("arm_l", (0.5, 0, -10), (655, 445), 1.0),
        ("leg_r", (0, 0, -12), (595, 556), 1.0),
        ("leg_l", (0, 0, -12), (626, 512), 0.7),
        ("item:diamond_pickaxe", "grip", (657, 447), 1.0),
        ("item:diamond_pickaxe", "tip", (668, 412), 1.0),
    ],
}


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
    for k in ("head", "arm_r", "arm_l", "leg_r", "leg_l"):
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
    for name, keys in KEYS.items():
        data[name] = fit(ents[name], keys)
    render.POSES.write_text(json.dumps(data, indent=1), encoding="utf-8")


main()
