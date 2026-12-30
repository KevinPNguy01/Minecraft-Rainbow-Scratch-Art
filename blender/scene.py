"""Build the key-art scene in Blender on a unit block grid and render it.

Run (from the project folder), after python blender/fit_grid.py:
  "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -P blender/scene.py
    -> output/blender_lines.png  (black Freestyle lines, transparent background)
  set SCENE_MODE=shaded first for a coloured look instead:
    -> output/blender_shaded.png (matched camera), output/blender_shaded_side.png
Both also save blender/scene.blend to open and look around in.

The camera and grid come from blender/grid.json: a level camera with lens shift,
and every block in a whole-number cell. Blocks seen in the picture are extended
back into the hill so it is solid and the cave becomes a tunnel; a back wall
closes the tunnel and a ground layer runs under everything. Only faces touching
air are built, each as its own quad so Freestyle outlines every block face.
"""
import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path.cwd() / "blender"
sys.path.insert(0, str(HERE))
from blocks import BLOCKS  # noqa: E402

W, H = 1115, 627
RES_SCALE = 2
G = json.loads((HERE / "grid.json").read_text())
F, VPX, VPY, OX, OY, OZ = (G[k] for k in ("F", "VPX", "VPY", "OX", "OY", "OZ"))

BACK = 27          # tunnel back wall row (grid y)
GROUND_K = -3      # ground layer (its top is where the heroes stand)
TUNNEL = range(-2, 2)   # grid columns of the cave opening; columns outside are solid to the ground
GRASS = {"arch_top_l", "arch_top_c1", "arch_top_c2", "arch_top_r", "arch_r2_a",
         "arch_r2_d", "arch_r2_e", "arch_r_3", "pillar_1", "pillar_2"}
KIND = {b["name"]: b["kind"] for b in G["blocks"]}


# --------------------------------------------------------------------- voxels
def build_cells():
    """cell (i, j, k) -> source block name (for colour)."""
    cells = {}
    arch = [b for b in G["blocks"] if b["kind"] == "arch"]
    # Cave hill: every arch block continues back into the hill.
    lowest = {}   # grid column -> lowest arch block seen in it
    for b in arch:
        i, j, k = b["cell"]
        if i not in lowest or k < lowest[i]["cell"][2]:
            lowest[i] = b
        for jj in range(j, BACK):
            cells.setdefault((i, jj, k), b["name"])
    # Walls beside the cave reach the ground, under the lowest block seen there.
    for i, b in lowest.items():
        if i in TUNNEL:
            continue
        _, j, k = b["cell"]
        for jj in range(j, BACK):
            for kk in range(GROUND_K + 1, k):
                cells.setdefault((i, jj, kk), b["name"])
    for i in range(min(lowest), max(lowest) + 1):
        for k in range(GROUND_K + 1, max(b["cell"][2] for b in arch) + 1):
            cells.setdefault((i, BACK, k), "back_wall")
    # Everything else, as boxes on the grid.
    for b in G["blocks"]:
        if b["kind"] in ("arch", "water"):     # water is traced in 2D (trace_extras.py)
            continue
        i, j, k = b["cell"]
        n, h, d = b["wide"], b["tall"], b["deep"]
        if b["kind"] in ("terrain", "log"):
            k_lo = GROUND_K + 1              # columns stand on the ground
        else:
            k_lo = k
        for a in range(n):
            for c in range(d):
                for kk in range(k_lo, k + h):
                    cells.setdefault((i + a, j + c, kk), b["name"])
    for i in range(-30, 31):
        for j in range(3, BACK + 6):
            cells.setdefault((i, j, GROUND_K), "ground")
    return cells


DIRS = {  # neighbour offset -> quad corners in unit-cube coords (outward winding)
    (0, -1, 0): [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)],   # front (towards camera)
    (0, 1, 0): [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)],
    (-1, 0, 0): [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)],
    (1, 0, 0): [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)],
    (0, 0, 1): [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],    # top
    (0, 0, -1): [(0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)],
}


def build_mesh(cells, material_for, select=lambda name: True, obj_name="Terrain", collection=None):
    """Exposed faces of the selected cells (all cells still hide each other's faces)."""
    verts, faces, keys = [], [], []
    for (i, j, k), name in cells.items():
        if not select(name):
            continue
        for d, quad in DIRS.items():
            if (i + d[0], j + d[1], k + d[2]) in cells:
                continue
            base = len(verts)
            verts += [(OX + i + a, OY + j + b, OZ + k + c) for a, b, c in quad]
            faces.append(tuple(range(base, base + 4)))
            is_grass_top = d == (0, 0, 1) and (
                name in GRASS or name == "ground" or KIND.get(name) == "terrain")
            keys.append("grass_top" if is_grass_top else name)
    mesh = bpy.data.meshes.new(obj_name)
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(obj_name, mesh)
    (collection or bpy.context.scene.collection).objects.link(obj)
    order = sorted(set(keys))
    for key in order:
        mesh.materials.append(material_for(key))
    for poly, key in zip(mesh.polygons, keys):
        poly.material_index = order.index(key)
    return obj


# --------------------------------------------------------------------- camera
def setup_camera(scene):
    cam_data = bpy.data.cameras.new("KeyArtCam")
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = 36.0
    cam_data.lens = 36.0 * F / W
    cam_data.shift_x = -(VPX - W / 2) / W
    cam_data.shift_y = (VPY - H / 2) / W
    cam_data.clip_start = 0.05
    cam_data.clip_end = 500
    cam = bpy.data.objects.new("KeyArtCam", cam_data)
    cam.rotation_euler = (math.radians(90), 0, 0)   # look along +Y, Z up
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = W * RES_SCALE, H * RES_SCALE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"


def add_side_camera(scene):
    cam = bpy.data.objects.new("SideCam", bpy.data.cameras.new("SideCam"))
    cam.data.lens = 28
    cam.location = (-16.0, 4.0, 12.0)
    target = np.array([0.0, 21.0, 1.5])
    d = target - np.array(cam.location)
    cam.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0,
                          math.atan2(d[1], d[0]) - math.pi / 2)
    scene.collection.objects.link(cam)
    return cam


# --------------------------------------------------------------------- looks
def sample_colours():
    """Mean colour of each block's front face (below any grass strip) in the picture."""
    img = bpy.data.images.load(str(HERE.parent / "input" / "minecraft-key-art.jpg"))
    px = np.array(img.pixels[:], np.float32).reshape(H, W, 4)[::-1]
    cols = {}
    for u0, v0, u1, v1, _n, _d, name, _kind in BLOCKS:
        y0 = int(v0 + (v1 - v0) / 3)
        cols[name] = tuple(px[y0:int(v1) - 2, int(u0) + 2:int(u1) - 2, :3].reshape(-1, 3).mean(0))
    cols["back_wall"] = (0.03, 0.02, 0.05)
    cols["ground"] = (0.25, 0.13, 0.06)
    cols["grass_top"] = (0.10, 0.35, 0.04)
    return cols


def principled(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = 0.9
    return mat


def holdout(name="Holdout"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(nt.nodes.new("ShaderNodeHoldout").outputs[0], out.inputs["Surface"])
    return mat


def setup_lines(scene, ground):
    r = scene.render
    r.film_transparent = True
    r.use_freestyle = True
    r.line_thickness_mode = "ABSOLUTE"
    r.image_settings.color_mode = "RGBA"
    vl = scene.view_layers[0]
    vl.use_freestyle = True
    fs = vl.freestyle_settings
    ls = fs.linesets[0] if fs.linesets else fs.linesets.new("Lines")
    ls.select_by_visibility = True
    ls.visibility = "VISIBLE"
    for attr in ("select_silhouette", "select_border", "select_crease",
                 "select_contour", "select_external_contour"):
        setattr(ls, attr, True)
    # The ground still hides lines, but its own edges (the horizon) are not drawn.
    ls.select_by_collection = True
    ls.collection = ground
    ls.collection_negation = "EXCLUSIVE"
    style = ls.linestyle or bpy.data.linestyles.new("Ink")
    ls.linestyle = style
    style.color = (0, 0, 0)
    style.thickness = 1.0 * RES_SCALE
    style.caps = "ROUND"
    world = bpy.data.worlds.new("White")
    world.color = (1, 1, 1)
    scene.world = world


def setup_lighting(scene):
    world = bpy.data.worlds.new("Dusk")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.12, 0.09, 0.35, 1)
    bg.inputs["Strength"].default_value = 1.0
    scene.world = world
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(55), math.radians(-20), math.radians(-35))
    scene.collection.objects.link(sun)
    glow = bpy.data.objects.new("CaveGlow", bpy.data.lights.new("CaveGlow", "POINT"))
    glow.data.energy = 4000
    glow.data.color = (1.0, 0.55, 0.15)
    glow.location = (OX - 0.5, OY + BACK - 3, OZ + 0.5)
    scene.collection.objects.link(glow)


# --------------------------------------------------------------------- main
def main():
    shaded = os.environ.get("SCENE_MODE") == "shaded"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    setup_camera(scene)
    cells = build_cells()
    out = HERE.parent / "output"
    out.mkdir(exist_ok=True)
    if shaded:
        setup_lighting(scene)
        cols = sample_colours()
        mats = {}
        build_mesh(cells, lambda key: mats.setdefault(key, principled(key, cols[key])))
        scene.render.filepath = str(out / "blender_shaded.png")
        bpy.ops.render.render(write_still=True)
        main_cam = scene.camera
        scene.camera = add_side_camera(scene)
        scene.render.filepath = str(out / "blender_shaded_side.png")
        bpy.ops.render.render(write_still=True)
        scene.camera = main_cam
    else:
        ground = bpy.data.collections.new("Ground")
        scene.collection.children.link(ground)
        setup_lines(scene, ground)
        hold = holdout()
        build_mesh(cells, lambda key: hold, lambda n: n != "ground")
        build_mesh(cells, lambda key: hold, lambda n: n == "ground", "Ground", ground)
        scene.render.filepath = str(out / "blender_lines.png")
        bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "scene.blend"))
    print("RENDERED", "shaded" if shaded else "lines", len(cells), "cells")


main()
