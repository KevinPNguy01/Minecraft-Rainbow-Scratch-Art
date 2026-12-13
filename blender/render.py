"""Render the key-art scene from the fitted camera.

blender -b -P blender/render.py               -> output/render.png + work/render_compare.png
env RES=2 for a 2x render, VIEW=side for an overview camera.
"""
import importlib
import math
import os
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mc  # noqa: E402
import proj  # noqa: E402
import world  # noqa: E402

importlib.reload(world)
RES = float(os.environ.get("RES", "1"))
E = mc.ENTITY
SKY = [  # window y (1 = top of picture) -> sRGB, sampled from the key art
    (1.00, (0.155, 0.163, 0.555)),
    (0.79, (0.33, 0.28, 0.66)),
    (0.60, (0.62, 0.40, 0.64)),
    (0.50, (0.94, 0.50, 0.50)),
    (0.00, (0.94, 0.55, 0.50)),
]


def lin(c):
    return tuple(x ** 2.2 for x in c)


def setup_camera(sc):
    cd = bpy.data.cameras.new("KeyArt")
    cd.sensor_fit = "HORIZONTAL"
    cd.sensor_width = 36.0
    cd.lens = 36.0 * proj.F / proj.W
    cd.shift_x = -(proj.VPX - proj.W / 2) / proj.W
    cd.shift_y = (proj.VPY - proj.H / 2) / proj.W
    cd.clip_start, cd.clip_end = 0.05, 400
    cam = bpy.data.objects.new("KeyArt", cd)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.resolution_x = int(proj.W * RES)
    sc.render.resolution_y = int(proj.H * RES)
    if os.environ.get("VIEW") == "side":
        cam.location = (-22, -4, 16)
        cd.shift_x = cd.shift_y = 0
        cd.lens = 24
        cam.rotation_euler = (math.radians(62), 0, math.radians(-38))


def setup_world(sc):
    wd = bpy.data.worlds.new("Dusk")
    wd.use_nodes = True
    nt = wd.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(coord.outputs["Window"], sep.inputs[0])
    nt.links.new(sep.outputs["Y"], ramp.inputs[0])
    els = ramp.color_ramp.elements
    for n, (pos, col) in enumerate(sorted(SKY)):
        el = els[n] if n < len(els) else els.new(pos)
        el.position = pos
        el.color = (*lin(col), 1)
    sky = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(ramp.outputs["Color"], sky.inputs["Color"])
    amb = nt.nodes.new("ShaderNodeBackground")
    amb.inputs["Color"].default_value = (*lin((0.45, 0.42, 0.65)), 1)
    amb.inputs["Strength"].default_value = 0.9
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(amb.outputs[0], mix.inputs[1])
    nt.links.new(sky.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    sc.world = wd


def setup_lights(sc):
    def light(name, kind, energy, color, loc=None, rot=None, size=None):
        ob = bpy.data.objects.new(name, bpy.data.lights.new(name, kind))
        ob.data.energy = energy
        ob.data.color = color
        if loc:
            ob.location = loc
        if rot:
            ob.rotation_euler = tuple(math.radians(a) for a in rot)
        if size:
            ob.data.shadow_soft_size = size
        sc.collection.objects.link(ob)
        return ob
    light("Key", "SUN", 2.2, (1.0, 0.9, 0.85), rot=(60, 0, 25))
    X, Y, Z = proj.cell_point(-1, 27, -2, 0.5, 0.5, 0.5)
    light("CaveGlow", "POINT", 6000, (1.0, 0.5, 0.12), loc=(X, Y, Z), size=2)
    X, Y, Z = proj.cell_point(-1, 14, -2, 0.5, 0.5, 0.5)
    light("CaveMouth", "POINT", 1500, (1.0, 0.6, 0.2), loc=(X, Y, Z), size=1.5)


def build_entities(w):
    makers = {
        "steve": lambda n, p, y: mc.humanoid(n, E / "player/wide/steve.png", p, y),
        "alex": lambda n, p, y: mc.humanoid(n, E / "player/slim/alex.png", p, y, slim=True),
        "zombie": lambda n, p, y: mc.humanoid(n, E / "zombie/zombie.png", p, y, legacy=True),
        "skeleton": mc.skeleton, "creeper": mc.creeper, "pig": mc.pig,
        "sheep": mc.sheep, "chicken": mc.chicken, "enderman": mc.enderman,
    }
    for e in w.entities:
        ent = makers[e["kind"]](e["name"], e["pos"], e["yaw"])
        ent.pose(**e["pose"])
        if e.get("root_rot"):
            rx, ry, rz = e["root_rot"]
            ent.root.rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz + e["yaw"]))


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.view_settings.view_transform = "Standard"
    sc.eevee.use_shadows = True
    setup_camera(sc)
    setup_world(sc)
    setup_lights(sc)
    w = world.build()
    origin = (proj.OX, proj.OY, proj.OZ)
    mc.voxel_mesh("Terrain", w.cells, origin)
    if w.water:
        mc.voxel_mesh("Water", {c: "water" for c in w.water}, origin, occluders=w.cells,
                      material_kw=dict(emission=0.6, alpha=0.9), top_drop=2 / 16)
    for n, p in enumerate(w.plants):
        X, Y, Z = proj.cell_point(*p["cell"], 0.5, 0.5, 0.0)
        if p["tall"]:
            mc.plant(f"plant{n}b", p["tex"] + "_bottom", (X, Y, Z), 1.0, p["size"])
            mc.plant(f"plant{n}t", p["tex"] + "_top", (X, Y, Z + 1), 1.0, p["size"])
        else:
            mc.plant(f"plant{n}", p["tex"], (X, Y, Z), p["height"], p["size"],
                     emission=4.0 if p["tex"] == "torch" else 0.0)
    build_entities(w)
    out = mc.ROOT / "output" / ("render_side.png" if os.environ.get("VIEW") == "side" else "render.png")
    sc.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "keyart.blend"))
    print("RENDERED", len(w.cells), "cells", len(w.plants), "plants", len(w.entities), "entities")


main()
