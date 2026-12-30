"""Minecraft-style building blocks for Blender: textured voxels, plants, entity box models.

Units: 1 Blender unit = 1 block. Entity parts are given in model pixels (1/16 block).
World axes: X right, Y away from the camera, Z up. Entities face -Y (towards the
camera) before their yaw is applied.
"""
import math
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
DERIVED = ROOT / "assets/derived"
ENTITY = ROOT / "assets/mc/assets/minecraft/textures/entity"

# --------------------------------------------------------------------- materials
_images, _mats = {}, {}


def image(path):
    path = str(path)
    if path not in _images:
        _images[path] = bpy.data.images.load(path)
    return _images[path]


def material(key, path, emission=0.0, rough=0.95, cutout=True, alpha=1.0):
    """Nearest-filtered textured material (one per texture/settings)."""
    mk = (key, emission, alpha)
    if mk in _mats:
        return _mats[mk]
    mat = bpy.data.materials.new(key)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image(path)
    tex.interpolation = "Closest"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Specular IOR Level"].default_value = 0.15
    if emission:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emission
    if cutout or alpha < 1:
        if alpha < 1:
            m = nt.nodes.new("ShaderNodeMath")
            m.operation = "MULTIPLY"
            m.inputs[1].default_value = alpha
            nt.links.new(tex.outputs["Alpha"], m.inputs[0])
            nt.links.new(m.outputs[0], bsdf.inputs["Alpha"])
        else:
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        mat.surface_render_method = "DITHERED"
    _mats[mk] = mat
    return mat


def block_mat(name, **kw):
    return material(name, DERIVED / f"{name}.png", **kw)


# --------------------------------------------------------------------- blocks
# block type -> (top, side, bottom) texture names in assets/derived
BLOCK_TEX = {
    "grass": ("grass_top", "grass_side", "dirt"),
    "dirt": ("dirt", "dirt", "dirt"),
    "path": ("dirt_path_top", "dirt_path_side", "dirt"),
    "stone": ("stone", "stone", "stone"),
    "cobble": ("cobblestone", "cobblestone", "cobblestone"),
    "mossy": ("mossy_cobblestone", "mossy_cobblestone", "mossy_cobblestone"),
    "oak_log": ("oak_log_top", "oak_log", "oak_log_top"),
    "birch_log": ("birch_log_top", "birch_log", "birch_log_top"),
    "dark_oak_log": ("dark_oak_log_top", "dark_oak_log", "dark_oak_log_top"),
    "oak_leaves": ("oak_leaves",) * 3,
    "dark_oak_leaves": ("dark_oak_leaves",) * 3,
    "birch_leaves": ("birch_leaves",) * 3,
    "water": ("water",) * 3,
}
LEAVES = {"oak_leaves", "dark_oak_leaves", "birch_leaves"}

# face: (neighbour offset, origin, u axis, v axis, which texture: 0 top 1 side 2 bottom)
FACES = [
    ((0, -1, 0), (0, 0, 0), (1, 0, 0), (0, 0, 1), 1),
    ((0, 1, 0), (1, 1, 0), (-1, 0, 0), (0, 0, 1), 1),
    ((-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), 1),
    ((1, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), 1),
    ((0, 0, 1), (0, 0, 1), (1, 0, 0), (0, 1, 0), 0),
    ((0, 0, -1), (0, 1, 0), (1, 0, 0), (0, -1, 0), 2),
]


def _add(a, b, s=1.0):
    return tuple(x + s * y for x, y in zip(a, b))


def voxel_mesh(name, cells, origin=(0, 0, 0), occluders=None, material_kw=None, top_drop=0.0):
    """cells: {(i, j, k): block type}. Builds one mesh of the faces touching air.
    occluders: more cells that hide faces but are not built. top_drop lowers top faces
    (water surface)."""
    occluders = occluders or {}
    material_kw = material_kw or {}
    verts, faces, uvs, mats = [], [], [], []
    keys = []
    for (i, j, k), bt in cells.items():
        top, side, bottom = BLOCK_TEX[bt]
        for d, o, u, v, which in FACES:
            key = (i + d[0], j + d[1], k + d[2])
            nb = cells.get(key, occluders.get(key))
            if nb is not None and (nb not in LEAVES or bt in LEAVES):
                continue
            base = _add(origin, (i + o[0], j + o[1], k + o[2]))
            quad = [base, _add(base, u), _add(_add(base, u), v), _add(base, v)]
            if top_drop and (i, j, k + 1) not in cells:
                quad = [(x, y, z - top_drop if z > k + origin[2] + 0.5 else z) for x, y, z in quad]
            n = len(verts)
            verts += quad
            faces.append((n, n + 1, n + 2, n + 3))
            uvs += [(0, 0), (1, 0), (1, 1), (0, 1)]
            tex = (top, side, bottom)[which]
            if tex not in keys:
                keys.append(tex)
            mats.append(keys.index(tex))
    return _mesh_object(name, verts, faces, uvs, mats, [block_mat(t, **material_kw) for t in keys])


def _mesh_object(name, verts, faces, uvs, mat_idx, materials, collection=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    uv = mesh.uv_layers.new(name="UVMap")
    for li, loop in enumerate(mesh.loops):
        uv.data[li].uv = uvs[loop.vertex_index]
    for m in materials:
        mesh.materials.append(m)
    for p, mi in zip(mesh.polygons, mat_idx):
        p.material_index = mi
    obj = bpy.data.objects.new(name, mesh)
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def plant(name, tex, loc, height=1.0, size=1.0, yaw=45.0, emission=0.0):
    """Cross-shaped plant (two crossed quads) standing on loc (block-bottom centre)."""
    verts, faces, uvs = [], [], []
    h = size * 0.5
    for ang in (yaw, yaw + 90):
        c, s = math.cos(math.radians(ang)) * h, math.sin(math.radians(ang)) * h
        n = len(verts)
        verts += [(-c, -s, 0), (c, s, 0), (c, s, height), (-c, -s, height)]
        faces.append((n, n + 1, n + 2, n + 3))
        uvs += [(0, 0), (1, 0), (1, 1), (0, 1)]
    obj = _mesh_object(name, verts, faces, uvs, [0, 0],
                       [block_mat(tex, emission=emission)])
    obj.location = loc
    return obj


def quad(name, tex, corners, emission=0.0, alpha=1.0, uv_repeat=(1, 1)):
    """One textured quad from 4 corners (counter-clockwise seen from the front)."""
    ru, rv = uv_repeat
    return _mesh_object(name, list(corners), [(0, 1, 2, 3)],
                        [(0, 0), (ru, 0), (ru, rv), (0, rv)], [0],
                        [block_mat(tex, emission=emission, alpha=alpha)])


# --------------------------------------------------------------------- entities
def _box_geometry(size, inflate, uv, tex_size, mirror):
    """Vertices/faces/uvs of a model box. size=(w, h, d) pixels: w along X, h along Z,
    d along Y. Box min corner at the origin. Standard Minecraft box UV layout."""
    w, h, d = size
    U, V = uv
    TW, TH = tex_size
    g = inflate
    rects = {
        "front": (U + d, V + d, w, h), "back": (U + 2 * d + w, V + d, w, h),
        "-x": (U, V + d, d, h), "+x": (U + d + w, V + d, d, h),
        "top": (U + d, V, w, d), "bottom": (U + d + w, V, w, d),
    }
    if mirror:
        rects["-x"], rects["+x"] = rects["+x"], rects["-x"]
    X, Y, Z = w + 2 * g, d + 2 * g, h + 2 * g
    frames = {  # origin, u axis, v axis (scaled)
        "front": ((0, 0, 0), (X, 0, 0), (0, 0, Z)),
        "back": ((X, Y, 0), (-X, 0, 0), (0, 0, Z)),
        "-x": ((0, Y, 0), (0, -Y, 0), (0, 0, Z)),
        "+x": ((X, 0, 0), (0, Y, 0), (0, 0, Z)),
        "top": ((0, 0, Z), (X, 0, 0), (0, Y, 0)),
        "bottom": ((0, Y, 0), (X, 0, 0), (0, -Y, 0)),
    }
    verts, faces, uvs = [], [], []
    for f, (o, u, v) in frames.items():
        o = (o[0] - g, o[1] - g, o[2] - g)
        px, py, pw, ph = rects[f]
        n = len(verts)
        verts += [o, _add(o, u), _add(_add(o, u), v), _add(o, v)]
        faces.append((n, n + 1, n + 2, n + 3))
        for cu, cv in ((0, 0), (1, 0), (1, 1), (0, 1)):
            if mirror:
                cu = 1 - cu
            uvs.append(((px + cu * pw) / TW, 1 - (py + (1 - cv) * ph) / TH))
    return verts, faces, uvs


class Entity:
    """A posable box model. Parts are added in model pixels relative to their pivot."""

    def __init__(self, name, tex_path, tex_size, location, yaw=0.0, scale=1.0):
        self.name = name
        self.tex = tex_path
        self.tex_size = tex_size
        self.root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(self.root)
        self.root.location = location
        self.root.rotation_euler = (0, 0, math.radians(yaw))
        self.root.scale = (scale / 16,) * 3
        self.parts = {}
        self.items = {}

    def part(self, name, size, uv, pivot, offset, parent=None, inflate=0.0, mirror=False,
             tex=None, tex_size=None, rot=(0, 0, 0)):
        """Add a box. pivot: rotation point (pixels, in the parent's space);
        offset: box min corner relative to the pivot."""
        verts, faces, uvs = _box_geometry(size, inflate, uv, tex_size or self.tex_size, mirror)
        verts = [_add(v, offset) for v in verts]
        mat = material(f"{self.name}_{Path(tex or self.tex).stem}", tex or self.tex)
        obj = _mesh_object(f"{self.name}.{name}", verts, faces, uvs, [0] * len(faces), [mat])
        obj.parent = self.parts[parent] if parent else self.root
        obj.location = pivot
        obj.rotation_euler = tuple(math.radians(a) for a in rot)
        self.parts[name] = obj
        return obj

    def item(self, part, tex_path, grip, angle, size=16.0, handle=(0.12, 0.12), name="item"):
        """Held item as a flat textured quad in the part's local XZ plane (facing the
        camera when the part isn't yawed). grip: hand point (pixels, part-local);
        angle: direction the item's tip points, degrees from local +X towards +Z;
        handle: the grip's position in the texture (fraction from bottom-left)."""
        a1, a2 = math.radians(angle - 45), math.radians(angle + 45)
        ua = (math.cos(a1) * size, 0, math.sin(a1) * size)
        va = (math.cos(a2) * size, 0, math.sin(a2) * size)
        o = tuple(g - handle[0] * x - handle[1] * y for g, x, y in zip(grip, ua, va))
        corners = [o, _add(o, ua), _add(_add(o, ua), va), _add(o, va)]
        corners = [tuple(c - g for c, g in zip(cc, grip)) for cc in corners]  # origin at the grip
        mat = material(f"item_{Path(tex_path).stem}", tex_path)
        obj = _mesh_object(f"{self.name}.{name}", corners, [(0, 1, 2, 3)],
                           [(0, 0), (1, 0), (1, 1), (0, 1)], [0], [mat])
        obj.parent = self.parts[part] if part else self.root
        obj.location = grip
        self.items[name] = obj
        return obj

    def pose(self, **rots):
        for name, (rx, ry, rz) in rots.items():
            self.parts[name].rotation_euler = (math.radians(rx), math.radians(ry), math.radians(rz))


# ------------------------------------------------------------ entity definitions
def humanoid(name, tex, location, yaw=0, slim=False, overlay=True, legacy=False, size=(64, 64)):
    """Player / zombie layout. legacy=True: left limbs mirror the right ones (zombie)."""
    e = Entity(name, tex, size, location, yaw)
    aw = 3 if slim else 4
    e.part("body", (8, 12, 4), (16, 16), (0, 0, 12), (-4, -2, 0))
    e.part("head", (8, 8, 8), (0, 0), (0, 0, 24), (-4, -4, 0))
    if overlay:
        e.part("hat", (8, 8, 8), (32, 0), (0, 0, 0), (-4, -4, 0), parent="head", inflate=0.5)
    e.part("arm_r", (aw, 12, 4), (40, 16), (-5, 0, 22), (-aw + 1, -2, -10))
    e.part("leg_r", (4, 12, 4), (0, 16), (-1.9, 0, 12), (-2, -2, -12))
    if legacy:
        e.part("arm_l", (aw, 12, 4), (40, 16), (5, 0, 22), (-1, -2, -10), mirror=True)
        e.part("leg_l", (4, 12, 4), (0, 16), (1.9, 0, 12), (-2, -2, -12), mirror=True)
    else:
        e.part("arm_l", (aw, 12, 4), (32, 48), (5, 0, 22), (-1, -2, -10))
        e.part("leg_l", (4, 12, 4), (16, 48), (1.9, 0, 12), (-2, -2, -12))
    if overlay and not legacy:
        e.part("jacket", (8, 12, 4), (16, 32), (0, 0, 0), (-4, -2, 0), parent="body", inflate=0.25)
        e.part("sleeve_r", (aw, 12, 4), (40, 32), (0, 0, 0), (-aw + 1, -2, -10), parent="arm_r", inflate=0.25)
        e.part("sleeve_l", (aw, 12, 4), (48, 48), (0, 0, 0), (-1, -2, -10), parent="arm_l", inflate=0.25)
        e.part("pants_r", (4, 12, 4), (0, 32), (0, 0, 0), (-2, -2, -12), parent="leg_r", inflate=0.25)
        e.part("pants_l", (4, 12, 4), (0, 48), (0, 0, 0), (-2, -2, -12), parent="leg_l", inflate=0.25)
    return e


def skeleton(name, location, yaw=0):
    e = Entity(name, ENTITY / "skeleton/skeleton.png", (64, 32), location, yaw)
    e.part("body", (8, 12, 4), (16, 16), (0, 0, 12), (-4, -2, 0))
    e.part("head", (8, 8, 8), (0, 0), (0, 0, 24), (-4, -4, 0))
    e.part("arm_r", (2, 12, 2), (40, 16), (-5, 0, 22), (-1, -1, -10))
    e.part("arm_l", (2, 12, 2), (40, 16), (5, 0, 22), (-1, -1, -10), mirror=True)
    e.part("leg_r", (2, 12, 2), (0, 16), (-2, 0, 12), (-1, -1, -12))
    e.part("leg_l", (2, 12, 2), (0, 16), (2, 0, 12), (-1, -1, -12), mirror=True)
    return e


def creeper(name, location, yaw=0):
    e = Entity(name, ENTITY / "creeper/creeper.png", (64, 32), location, yaw)
    e.part("body", (8, 12, 4), (16, 16), (0, 0, 6), (-4, -2, 0))
    e.part("head", (8, 8, 8), (0, 0), (0, 0, 18), (-4, -4, 0))
    for nm, x, y in (("leg_fr", -2, -4), ("leg_fl", 2, -4), ("leg_br", -2, 4), ("leg_bl", 2, 4)):
        e.part(nm, (4, 6, 4), (0, 16), (x, y, 6), (-2, -2, -6))
    return e


def pig(name, location, yaw=0):
    e = Entity(name, ENTITY / "pig/pig_temperate.png", (64, 64), location, yaw)
    # body box is 10x16x8 lying along Y: modelled upright then tipped forward 90 deg
    e.part("body", (10, 16, 8), (28, 8), (0, 2, 13), (-5, -4, -8), rot=(90, 0, 0))
    e.part("head", (8, 8, 8), (0, 0), (0, -6, 12), (-4, -8, -4))
    e.part("snout", (4, 3, 1), (16, 16), (0, 0, 0), (-2, -9, -3), parent="head")
    for nm, x, y in (("leg_fr", -3, -5), ("leg_fl", 3, -5), ("leg_br", -3, 7), ("leg_bl", 3, 7)):
        e.part(nm, (4, 6, 4), (0, 16), (x, y, 6), (-2, -2, -6))
    return e


def sheep(name, location, yaw=0):
    e = Entity(name, ENTITY / "sheep/sheep.png", (64, 32), location, yaw)
    wool = ENTITY / "sheep/sheep_wool.png"
    e.part("body", (8, 16, 6), (28, 8), (0, 1, 19), (-4, -3, -8), rot=(90, 0, 0))
    e.part("body_wool", (8, 16, 6), (28, 8), (0, 0, 0), (-4, -3, -8), parent="body",
           inflate=1.75, tex=wool, tex_size=(64, 32))
    e.part("head", (6, 6, 8), (0, 0), (0, -8, 18), (-3, -6, -2))
    e.part("head_wool", (6, 6, 6), (0, 0), (0, 0, 0), (-3, -4, -2), parent="head",
           inflate=0.6, tex=wool, tex_size=(64, 32))
    for nm, x, y in (("leg_fr", -3, -5), ("leg_fl", 3, -5), ("leg_br", -3, 7), ("leg_bl", 3, 7)):
        e.part(nm, (4, 12, 4), (0, 16), (x, y, 12), (-2, -2, -12))
        e.part(nm + "_wool", (4, 6, 4), (0, 16), (0, 0, 0), (-2, -2, -6), parent=nm,
               inflate=0.5, tex=wool, tex_size=(64, 32))
    return e


def chicken(name, location, yaw=0):
    e = Entity(name, ENTITY / "chicken/chicken_temperate.png", (64, 32), location, yaw)
    e.part("body", (6, 8, 6), (0, 9), (0, 0, 8), (-3, -3, -4), rot=(90, 0, 0))
    e.part("head", (4, 6, 3), (0, 0), (0, -4, 9), (-2, -2, 0))
    e.part("beak", (4, 2, 2), (14, 0), (0, 0, 0), (-2, -4, 2), parent="head")
    e.part("wattle", (2, 2, 2), (14, 4), (0, 0, 0), (-1, -3, 0), parent="head")
    e.part("wing_r", (1, 4, 6), (24, 13), (-3, 0, 11), (-1, -3, -4))
    e.part("wing_l", (1, 4, 6), (24, 13), (3, 0, 11), (0, -3, -4))
    e.part("leg_r", (3, 5, 3), (26, 0), (-2, 1, 5), (-1, -3, -5))
    e.part("leg_l", (3, 5, 3), (26, 0), (1, 1, 5), (-1, -3, -5))
    return e


def enderman(name, location, yaw=0):
    e = Entity(name, ENTITY / "enderman/enderman.png", (64, 32), location, yaw)
    e.part("body", (8, 12, 4), (32, 16), (0, 0, 30), (-4, -2, 0))
    e.part("head", (8, 8, 8), (0, 0), (0, 0, 42), (-4, -4, 0))
    e.part("arm_r", (2, 30, 2), (56, 0), (-5, 0, 40), (-1, -1, -28))
    e.part("arm_l", (2, 30, 2), (56, 0), (5, 0, 40), (-1, -1, -28), mirror=True)
    e.part("leg_r", (2, 30, 2), (56, 0), (-2, 0, 30), (-1, -1, -30))
    e.part("leg_l", (2, 30, 2), (56, 0), (2, 0, 30), (-1, -1, -30), mirror=True)
    return e


def rabbit(name, location, yaw=0):
    """Rabbit, rearing up (as in the key art). Boxes read from the 64x64 texture."""
    e = Entity(name, ENTITY / "rabbit/rabbit_brown.png", (64, 64), location, yaw)
    e.part("body", (8, 6, 10), (0, 0), (0, 4, 3), (-4, -10, 0), rot=(-35, 0, 0))
    e.part("head", (5, 5, 5), (0, 16), (0, -9, 4), (-2.5, -4, 0), parent="body", rot=(25, 0, 0))
    e.part("ear_r", (2, 5, 1), (26, 0), (-1.5, -1, 5), (-1, 0, 0), parent="head", rot=(10, 0, -8))
    e.part("ear_l", (2, 5, 1), (32, 0), (1.5, -1, 5), (-1, 0, 0), parent="head", rot=(10, 0, 8))
    e.part("haunch_r", (2, 4, 6), (20, 16), (-3.5, 2, 0), (-1, -4, 0))
    e.part("haunch_l", (2, 4, 6), (20, 16), (3.5, 2, 0), (-1, -4, 0))
    e.part("foot_r", (2, 1, 7), (36, 18), (-3.5, 2, 0), (-1, -6, 0))
    e.part("foot_l", (2, 1, 7), (36, 18), (3.5, 2, 0), (-1, -6, 0))
    e.part("arm_r", (2, 6, 2), (26, 24), (-2, -8, 1), (-1, -1, -6), parent="body", rot=(50, 0, 0))
    e.part("arm_l", (2, 6, 2), (42, 24), (2, -8, 1), (-1, -1, -6), parent="body", rot=(50, 0, 0))
    return e


def bat(name, location, yaw=0):
    """Bat with wings raised."""
    e = Entity(name, ENTITY / "bat/bat.png", (32, 32), location, yaw)
    e.part("body", (3, 5, 2), (0, 11), (0, 0, 2), (-1.5, -1, 0))
    e.part("head", (4, 3, 3), (0, 0), (0, 0, 7), (-2, -1.5, 0))
    e.part("wing_r", (8, 7, 0), (12, 0), (-1.5, 0, 6), (-8, 0, -6), rot=(0, -35, 0))
    e.part("wing_l", (8, 7, 0), (12, 8), (1.5, 0, 6), (0, 0, -6), rot=(0, 35, 0), mirror=True)
    return e


def salmon(name, location, yaw=0):
    """Salmon: front and rear body halves (the front is named head for fitting)."""
    e = Entity(name, ENTITY / "fish/salmon.png", (32, 32), location, yaw)
    e.part("head", (3, 5, 8), (0, 0), (0, 0, 0), (-1.5, -8, 0))
    e.part("rear", (3, 5, 8), (0, 13), (0, 0, 0), (-1.5, 0, 0), rot=(0, 0, 12))
    return e
