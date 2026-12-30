"""Coordinate-descent sweep of light multipliers against the key art (mean abs error).
python blender/sweep.py -> prints progress, writes work/sweep_best.json"""
import json, os, subprocess, itertools
import cv2, numpy as np
BL = r"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"
ART = cv2.imread('input/minecraft-key-art.jpg').astype(float)

def score(cfg):
    env = dict(os.environ, LIGHTS=json.dumps(cfg["lights"]), AMB=str(cfg["amb"]))
    subprocess.run([BL, "-b", "-P", "blender/render.py"], env=env, capture_output=True)
    r = cv2.resize(cv2.imread('output/render.png'), (1115, 627), interpolation=cv2.INTER_AREA).astype(float)
    return float(np.abs(ART - r).mean())

cfg = {"lights": {"Key": 1.0, "CaveGlow": 1.0, "CaveMouth": 1.0, "PathGlow": 1.0, "FrontRight": 1.0, "HeroFill": 1.0, "MouthFloor": 1.0}, "amb": 1.0}
best = score(cfg)
print("start", best, flush=True)
for rnd in range(2):
    for key in list(cfg["lights"]) + ["amb"]:
        for f in (0.7, 1.4):
            trial = json.loads(json.dumps(cfg))
            if key == "amb":
                trial["amb"] = round(cfg["amb"] * f, 3)
            else:
                trial["lights"][key] = round(cfg["lights"][key] * f, 3)
            e = score(trial)
            print(rnd, key, f, round(e, 3), flush=True)
            if e < best - 0.02:
                best, cfg = e, trial
                break
json.dump({"best": best, "cfg": cfg}, open('work/sweep_best.json', 'w'), indent=1)
print("best", best, cfg, flush=True)
