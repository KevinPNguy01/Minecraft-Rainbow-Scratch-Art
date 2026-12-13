"""Fit entity poses to the key art by rendering and comparing pixels.

For each entity, a crop of the picture around it is rendered (small, fast) and compared
with the same crop of the key art (mean absolute RGB difference). Coordinate descent over
its position, size, body rotation, every limb's rotation and held items keeps any change
that lowers the difference. Results go to blender/poses.json, which render.py applies.

Run: blender -b -P blender/fit_poses.py            (all entities in BOXES order)
     FIT=steve,alex blender -b -P blender/fit_poses.py
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402

W, H = 1115, 627
PCT = int(os.environ.get("FIT_PCT", "50"))
# picture boxes (u0, v0, u1, v1) around each entity in the key art
BOXES = {
    "alex": (540, 380, 720, 610), "steve": (420, 350, 610, 610), "sheep": (370, 395, 480, 540),
    "chicken": (600, 505, 720, 610), "creeper": (385, 305, 445, 405), "skeleton": (215, 385, 305, 505),
    "zombie": (800, 370, 910, 505), "pig": (630, 290, 730, 365), "enderman": (760, 245, 835, 430),
    "rabbit": (950, 370, 1040, 445), "bat": (560, 265, 620, 335),
}
OVERLAY = {"hat", "jacket", "sleeve_r", "sleeve_l", "pants_r", "pants_l"}
TMP = HERE.parent / "work" / "_fit.png"


def load_px(path):
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    a = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(h, w, 4)[::-1, :, :3]          # top row first


ART = load_px(HERE.parent / "input" / "minecraft-key-art.jpg")


def art_crop(box, shape):
    u0, v0, u1, v1 = box
    c = ART[v0:v1, u0:u1]
    h, w = shape
    ys = (np.arange(h) + 0.5) * c.shape[0] / h
    xs = (np.arange(w) + 0.5) * c.shape[1] / w
    # area average via block means
    out = np.zeros((h, w, 3), np.float32)
    yi = np.linspace(0, c.shape[0], h + 1).astype(int)
    xi = np.linspace(0, c.shape[1], w + 1).astype(int)
    for y in range(h):
        row = c[yi[y]:max(yi[y + 1], yi[y] + 1)]
        for x in range(w):
            out[y, x] = row[:, xi[x]:max(xi[x + 1], xi[x] + 1)].mean((0, 1))
    return out


def setup(sc):
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.resolution_percentage = PCT
    sc.render.use_border = True
    sc.render.use_crop_to_border = True
    sc.eevee.taa_render_samples = 8
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = str(TMP)


_art_cache = {}


def score(sc, box):
    u0, v0, u1, v1 = box
    sc.render.border_min_x, sc.render.border_max_x = u0 / W, u1 / W
    sc.render.border_min_y, sc.render.border_max_y = 1 - v1 / H, 1 - v0 / H
    bpy.ops.render.render(write_still=True)
    r = load_px(TMP)
    key = (box, r.shape[:2])
    if key not in _art_cache:
        _art_cache[key] = art_crop(box, r.shape[:2])
    return float(np.abs(r - _art_cache[key]).mean()) * 255


def params(ent, st):
    """(path, step) for every adjustable value of the state."""
    Y = ent.root.location.y
    ps = [(("loc", 0), 0.012 * Y), (("loc", 1), 0.012 * Y), (("scale",), 0.06 * st["scale"])]
    ps += [(("root", a), 10.0) for a in range(3)]
    for k, o in ent.parts.items():
        if k in OVERLAY or o.parent != ent.root:
            if k not in ("head",) and o.parent != ent.root:
                # nested non-overlay parts (ears, beak) are left alone
                continue
        ps += [(("parts", k, a), 15.0) for a in range(3)]
    for k in ent.items:
        ps += [(("items", k, 0), 1.5), (("items", k, 1), 1.5), (("items", k, 2), 12.0)]
    return ps


def get(st, path):
    v = st
    for p in path:
        v = v[p]
    return v


def put(st, path, val):
    v = st
    for p in path[:-1]:
        v = v[p]
    v[path[-1]] = val


def fit(sc, name, ent, box, rounds=4, budget_s=900):
    st = render.get_state(ent)
    best = score(sc, box)
    t0 = time.time()
    print(f"[{name}] start {best:.2f}", flush=True)
    steps = dict(params(ent, st))
    for rnd in range(rounds):
        improved_any = True
        while improved_any and time.time() - t0 < budget_s:
            improved_any = False
            for path, step in list(steps.items()):
                for sgn in (1, -1):
                    trial = json.loads(json.dumps(st))
                    put(trial, path, get(st, path) + sgn * step)
                    render.set_state(ent, trial)
                    e = score(sc, box)
                    if e < best - 0.01:
                        best, st = e, trial
                        improved_any = True
                        break
                else:
                    render.set_state(ent, st)
        for k in steps:
            steps[k] *= 0.5
        print(f"[{name}] round {rnd} -> {best:.2f} ({time.time() - t0:.0f}s)", flush=True)
    render.set_state(ent, st)
    return st, best


def main():
    sc, w, ents = render.build_scene()
    setup(sc)
    names = os.environ.get("FIT", ",".join(BOXES)).split(",")
    data = json.loads(render.POSES.read_text(encoding="utf-8")) if render.POSES.exists() else {}
    for name in names:
        if name not in ents:
            continue
        st, e = fit(sc, name, ents[name], BOXES[name],
                    budget_s=float(os.environ.get("FIT_BUDGET", "900")))
        data[name] = st
        render.POSES.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"[{name}] saved {e:.2f}", flush=True)


main()
