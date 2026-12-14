"""Export the pen animation's ordered strokes (same skeleton + ordering) for the Minecraft tracing video.

Writes work/strokes.json: {"w": 1920, "h": 1080, "strokes": [{"kind": k, "pts": [[x, y], ...]}, ...]} in line-art pixels.
"""
import json
src = open("blender/pen_animation.py", encoding="utf-8").read()
exec(src[:src.index("# ---- timeline")])
out = {"w": W, "h": H, "strokes": [{"kind": k, "pts": [[round(float(x), 2), round(float(y), 2)] for x, y in st]} for st, k in order]}
json.dump(out, open("work/strokes.json", "w", encoding="utf-8"))
import numpy as np
L = sum(float(np.linalg.norm(np.diff(np.asarray(s["pts"]), axis=0), axis=1).sum()) for s in out["strokes"])
print("strokes", len(out["strokes"]), "length px", round(L), "kinds", {k: sum(1 for s in out["strokes"] if s["kind"] == k) for k in set(s["kind"] for s in out["strokes"])})
