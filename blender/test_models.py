"""Line up every model and block type to check textures and UVs.
blender -b -P blender/test_models.py  -> work/test_models.png"""
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).parent))
import mc  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.view_settings.view_transform = "Standard"
sc.render.resolution_x, sc.render.resolution_y = 1600, 700
E = mc.ENTITY
mc.humanoid("steve", E / "player/wide/steve.png", (-7, 0, 0))
mc.humanoid("alex", E / "player/slim/alex.png", (-5.5, 0, 0), slim=True)
z = mc.humanoid("zombie", E / "zombie/zombie.png", (-4, 0, 0), legacy=True, overlay=True)
z.pose(arm_r=(-90, 0, 0), arm_l=(-90, 0, 0))
mc.skeleton("skel", (-2.5, 0, 0))
mc.creeper("creeper", (-1, 0, 0))
mc.pig("pig", (0.5, 0, 0), yaw=-30)
mc.sheep("sheep", (2.2, 0, 0), yaw=-30)
mc.chicken("chicken", (3.6, 0, 0), yaw=-30)
mc.enderman("ender", (5, 0, 0))
cells = {}
for n, bt in enumerate(["grass", "dirt", "stone", "oak_log", "birch_log", "dark_oak_log", "oak_leaves", "path"]):
    cells[(n - 4, 2, 0)] = bt
mc.voxel_mesh("blocks", cells, origin=(0, 2, -1))
for n, t in enumerate(["oxeye_daisy", "cornflower", "allium", "dandelion", "short_grass", "fern", "red_mushroom", "torch"]):
    mc.plant(f"p{n}", t, (-4.5 + n, 1.5, 0))
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.location = (-1, -11, 3.5)
cam.rotation_euler = (math.radians(80), 0, 0)
cam.data.lens = 30
sc.collection.objects.link(cam)
sc.camera = cam
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 3
sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
sc.collection.objects.link(sun)
w = bpy.data.worlds.new("w")
w.color = (0.4, 0.4, 0.5)
sc.world = w
sc.render.filepath = str(mc.ROOT / "work/test_models.png")
bpy.ops.render.render(write_still=True)
print("DONE")
