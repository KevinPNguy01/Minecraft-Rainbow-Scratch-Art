"""Render the key-art scene from the fitted camera.

blender -b -P blender/render.py               -> output/render.png + work/render_compare.png
env RES=2 for a 2x render, VIEW=side for an overview camera.
"""
import importlib
import math
import json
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
ITEMS = mc.ROOT / "assets/mc/assets/minecraft/textures/item"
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
    amb.inputs["Color"].default_value = (*lin((0.55, 0.42, 0.75)), 1)
    amb.inputs["Strength"].default_value = float(os.environ.get("AMB", "0.7"))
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
        ob.data.energy = energy * json.loads(os.environ.get("LIGHTS", "{}")).get(name, 1.0)
        ob.data.color = color
        if loc:
            ob.location = loc
        if rot:
            ob.rotation_euler = tuple(math.radians(a) for a in rot)
        if size:
            ob.data.shadow_soft_size = size
        sc.collection.objects.link(ob)
        return ob
    light("Key", "SUN", 1.82, (1.0, 0.78, 0.88), rot=(62, 0, 20))
    X, Y, Z = proj.cell_point(-1, 29, -2, 0.5, 0.6, 0.5)
    light("CaveGlow", "POINT", 1080, (1.0, 0.5, 0.12), loc=(X, Y, Z), size=2)
    X, Y, Z = proj.cell_point(-1, 14, -2, 0.5, 0.5, 0.5)
    light("CaveMouth", "POINT", 440, (1.0, 0.6, 0.2), loc=(X, Y, Z), size=1.5)
    X, Y, Z = proj.cell_point(-1, 15, -2, 0.5, 0.5, 0.25)
    light("MouthFloor", "POINT", 100, (1.0, 0.7, 0.2), loc=(X, Y, Z), size=0.8)
    X, Y, Z = proj.cell_point(-1, 8, -2, 0.5, 0.5, 0.2)
    light("PathGlow", "POINT", 170, (1.0, 0.8, 0.3), loc=(X, Y, Z), size=1.0)
    light("HeroFill", "POINT", 250, (1.0, 0.85, 0.7), loc=(0.2, 4.0, 1.0), size=1.5)
    light("FrontRight", "POINT", 147, (1.0, 0.65, 0.55), loc=(3.0, 3.5, -0.3), size=1.5)


def add_logo(x0=305, y0=10, x1=840, y1=115, Y=3.0):
    """The MINECRAFT logo: an unlit cutout plane facing the camera, covering the
    picture rectangle it occupies in the key art."""
    def pt(u, v):
        return ((u - proj.VPX) * Y / proj.F, Y, (proj.VPY - v) * Y / proj.F)
    corners = [pt(x0, y1), pt(x1, y1), pt(x1, y0), pt(x0, y0)]
    mesh = bpy.data.meshes.new("Logo")
    mesh.from_pydata(corners, [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for li, (u, v) in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = (u, v)
    mat = bpy.data.materials.new("Logo")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(mc.ROOT / "assets/derived/logo.png"))
    tex.interpolation = "Closest"
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    mat.surface_render_method = "DITHERED"
    mesh.materials.append(mat)
    ob = bpy.data.objects.new("Logo", mesh)
    bpy.context.scene.collection.objects.link(ob)
    ob.visible_shadow = False


def fit_head(ent, box, iters=4):
    """Scale and move the entity (keeping its distance) so its head's picture
    bounding box matches box = (u0, v0, u1, v1)."""
    from mathutils import Vector
    head = ent.parts["head"]
    for _ in range(iters):
        bpy.context.view_layer.update()
        pts = [proj.project(*(head.matrix_world @ Vector(c))) for c in head.bound_box]
        us, vs = [p[0] for p in pts], [p[1] for p in pts]
        hc = max(vs) - min(vs)
        uc, vc = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
        ut, vt = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        ht = box[3] - box[1]
        r = ent.root
        r.scale = tuple(x * ht / hc for x in r.scale)
        Y = (head.matrix_world.translation).y
        r.location.x += (ut - uc) * Y / proj.F
        r.location.z -= (vt - vc) * Y / proj.F


def build_entities(w):
    makers = {
        "steve": lambda n, p, y: mc.humanoid(n, E / "player/wide/steve.png", p, y),
        "alex": lambda n, p, y: mc.humanoid(n, E / "player/slim/alex.png", p, y, slim=True),
        "zombie": lambda n, p, y: mc.humanoid(n, E / "zombie/zombie.png", p, y, legacy=True),
        "skeleton": mc.skeleton, "creeper": mc.creeper, "pig": mc.pig,
        "sheep": mc.sheep, "chicken": mc.chicken, "enderman": mc.enderman,
        "rabbit": mc.rabbit, "bat": mc.bat, "salmon": mc.salmon,
    }
    ents = {}
    for e in w.entities:
        ent = makers[e["kind"]](e["name"], e["pos"], e["yaw"])
        ents[e["name"]] = ent
        ent.root.scale = (e.get("scale", 1.0) / 16,) * 3
        ent.pose(**e["pose"])
        if e.get("root_rot"):
            rx, ry, rz = e["root_rot"]
            ent.root.rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz + e["yaw"]))
        if e.get("head_box"):
            fit_head(ent, e["head_box"])
        for it in e.get("items", []):
            ent.item(it["part"], ITEMS / f"{it['tex']}.png", it["grip"], it["angle"],
                     it.get("size", 16.0), tuple(it.get("handle", (0.12, 0.12))), it["tex"])
    return ents


POSES = HERE / "poses.json"


def get_state(ent):
    """Pose parameters of a built entity (absolute values)."""
    r = ent.root
    return {"loc": [r.location.x, r.location.z], "scale": r.scale.x,
            "root": [math.degrees(a) for a in r.rotation_euler],
            "parts": {k: [math.degrees(a) for a in o.rotation_euler] for k, o in ent.parts.items()},
            "items": {k: [o.location.x, o.location.z, math.degrees(o.rotation_euler.y)]
                      for k, o in ent.items.items()}}


def set_state(ent, st):
    r = ent.root
    r.location.x, r.location.z = st["loc"]
    r.scale = (st["scale"],) * 3
    r.rotation_euler = tuple(math.radians(a) for a in st["root"])
    for k, v in st["parts"].items():
        if k in ent.parts:
            ent.parts[k].rotation_euler = tuple(math.radians(a) for a in v)
    for k, (x, z, ry) in st.get("items", {}).items():
        if k in ent.items:
            o = ent.items[k]
            o.location.x, o.location.z = x, z
            o.rotation_euler.y = math.radians(ry)


def apply_poses(ents):
    if POSES.exists():
        data = json.loads(POSES.read_text(encoding="utf-8"))
        for name, st in data.items():
            if name in ents:
                set_state(ents[name], st)


def build_scene():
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
                      material_kw=dict(emission=2.2, alpha=0.8), top_drop=2 / 16)
    for n, p in enumerate(w.plants):
        X, Y, Z = proj.cell_point(*p["cell"], 0.5, 0.5, 0.0)
        if p["tall"]:
            mc.plant(f"plant{n}b", p["tex"] + "_bottom", (X, Y, Z), 1.0, p["size"])
            mc.plant(f"plant{n}t", p["tex"] + "_top", (X, Y, Z + 1), 1.0, p["size"])
        else:
            mc.plant(f"plant{n}", p["tex"], (X, Y, Z), p["height"] * p["size"], p["size"],
                     emission=4.0 if p["tex"] == "torch" else 0.0)
    ents = build_entities(w)
    apply_poses(ents)
    if os.environ.get("LOGO", "1") == "1":
        add_logo()
    add_glow()
    return sc, w, ents


def add_glow(u=555, v=430, r=120, Y=11.0, color=(1.0, 0.62, 0.15), strength=None):
    """Soft radial glow card facing the camera (the light pouring out of the tunnel)."""
    strength = float(os.environ.get("GLOW", "0")) if strength is None else strength
    if strength <= 0:
        return
    def pt(uu, vv):
        return ((uu - proj.VPX) * Y / proj.F, Y, (proj.VPY - vv) * Y / proj.F)
    corners = [pt(u - r, v + r), pt(u + r, v + r), pt(u + r, v - r), pt(u - r, v - r)]
    mesh = bpy.data.meshes.new("Glow")
    mesh.from_pydata(corners, [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for li, c in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = c
    mat = bpy.data.materials.new("Glow")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sub = nt.nodes.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = (0.5, 0.5, 0.0)
    ln = nt.nodes.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.0, 0.5
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1.0, 0.0
    pw = nt.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 2.0
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tc.outputs["UV"], sub.inputs[0])
    nt.links.new(sub.outputs[0], ln.inputs[0])
    nt.links.new(ln.outputs["Value"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], pw.inputs[0])
    # additive: transparent everywhere, plus emission weighted by the falloff
    nt.links.new(pw.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(add.outputs[0], mix.inputs[2])
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    mat.surface_render_method = "BLENDED"
    mesh.materials.append(mat)
    ob = bpy.data.objects.new("Glow", mesh)
    bpy.context.scene.collection.objects.link(ob)
    ob.visible_shadow = False


def add_bloom(sc):
    """Soft glow around bright areas (the art's halo at the cave mouth)."""
    strength = float(os.environ.get("BLOOM", "1.0"))
    if strength <= 0:
        return
    try:
        sc.use_nodes = True
        nt = sc.node_tree if hasattr(sc, "node_tree") and sc.node_tree else None
        if nt is None:
            ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
            sc.compositing_node_group = ng
            nt = ng
            inp = nt.nodes.new("NodeGroupInput")
            out = nt.nodes.new("NodeGroupOutput")
            nt.interface.new_socket("Image", in_out="INPUT", socket_type="NodeSocketColor")
            nt.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            rl = nt.nodes.new("CompositorNodeRLayers")
            src, dst = rl.outputs["Image"], out.inputs[0]
        else:
            rl = nt.nodes.get("Render Layers") or nt.nodes.new("CompositorNodeRLayers")
            comp = nt.nodes.get("Composite") or nt.nodes.new("CompositorNodeComposite")
            src, dst = rl.outputs["Image"], comp.inputs["Image"]
        g = nt.nodes.new("CompositorNodeGlare")
        for attr, val in (("glare_type", "BLOOM"), ("quality", "HIGH"), ("threshold", 0.75),
                          ("mix", strength - 1.0), ("size", 8)):
            try:
                setattr(g, attr, val)
            except Exception:
                pass
        for nm, val in (("Type", "Bloom"), ("Threshold", 0.75), ("Strength", strength), ("Size", 0.6)):
            if nm in g.inputs:
                try:
                    g.inputs[nm].default_value = val
                except Exception:
                    pass
        nt.links.new(src, g.inputs[0])
        nt.links.new(g.outputs[0], dst)
    except Exception as ex:
        print("BLOOM failed:", ex)


def main():
    sc, w, ents = build_scene()
    add_bloom(sc)
    out = mc.ROOT / "output" / ("render_side.png" if os.environ.get("VIEW") == "side" else "render.png")
    sc.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "keyart.blend"))
    print("RENDERED", len(w.cells), "cells", len(w.plants), "plants", len(w.entities), "entities")


if __name__ == "__main__":
    main()
