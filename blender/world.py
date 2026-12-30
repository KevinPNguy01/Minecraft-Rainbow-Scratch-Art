"""The key-art scene as data: blocks, plants, water, entities. Pure Python (no bpy).

Layout is written in picture terms with the fitted camera (proj.py):
  front(bt, u0, v0, u1, v1)  block whose front face is that picture rectangle
  fill_top(bt, poly, k)      every cell whose top face at level k shows inside poly
  fill_front(bt, poly, j)    every cell whose front face in row j shows inside poly
  box(bt, i0, i1, j0, j1, k0, k1)  inclusive cell ranges
build() -> dict(cells, plants, entities, water)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import proj  # noqa: E402
from proj import G, inside  # noqa: E402

GROUND = -3          # top level of the ground the heroes stand on


class World:
    def __init__(self):
        self.cells = {}
        self.plants = []      # (texture, cell, height_blocks, size)
        self.entities = []    # dict(kind, name, cell or xyz, yaw, pose)
        self.water = []       # cells holding water

    # ---------------------------------------------------------------- blocks
    def put(self, bt, c, replace=True):
        if replace or c not in self.cells:
            self.cells[c] = bt

    def box(self, bt, i0, i1, j0, j1, k0, k1, replace=True):
        for i in range(min(i0, i1), max(i0, i1) + 1):
            for j in range(min(j0, j1), max(j0, j1) + 1):
                for k in range(min(k0, k1), max(k0, k1) + 1):
                    self.put(bt, (i, j, k), replace)

    def clear(self, i0, i1, j0, j1, k0, k1):
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                for k in range(k0, k1 + 1):
                    self.cells.pop((i, j, k), None)

    def fill_top(self, bt, poly, k, depth=1, j_range=(1, 80), replace=True):
        """Cells whose top face (level k) centre shows inside poly; `depth` cells deep down."""
        for i in range(-60, 61):
            for j in range(*j_range):
                X, Y, Z = proj.cell_point(i, j, k, 0.5, 0.5, 1.0)
                if Y <= 0.2:
                    continue
                if inside(poly, *proj.project(X, Y, Z)):
                    for kk in range(k - depth + 1, k + 1):
                        self.put(bt, (i, j, kk), replace)

    def fill_front(self, bt, poly, j, deep=1, replace=True):
        """Cells whose front face (row j) centre shows inside poly; `deep` cells back."""
        for i in range(-60, 61):
            for k in range(-10, 40):
                X, Y, Z = proj.cell_point(i, j, k, 0.5, 0.0, 0.5)
                if inside(poly, *proj.project(X, Y, Z)):
                    for jj in range(j, j + deep):
                        self.put(bt, (i, jj, k), replace)

    def front(self, bt, u0, v0, u1, v1, wide=1, deep=1, down=None, replace=True):
        """Snap the block whose front face is the rectangle; returns its cell."""
        sys.path.insert(0, str(Path(__file__).parent))
        from fit_grid import snap_block
        i, j, k, n, h, _, _ = snap_block((u0, v0, u1, v1, wide), F=G["F"], VPX=G["VPX"],
                                         VPY=G["VPY"], OX=G["OX"], OY=G["OY"], OZ=G["OZ"])
        lo = k if down is None else down
        self.box(bt, i, i + n - 1, j, j + deep - 1, lo, k + h - 1, replace)
        return i, j, k

    # ---------------------------------------------------------------- others
    def plant(self, tex, c, height=1.0, size=1.0, tall=False):
        self.plants.append(dict(tex=tex, cell=c, height=height, size=size, tall=tall))

    def plant_at(self, tex, u, v, k=GROUND, **kw):
        """Plant standing on the top of level k, at the picture position of its base."""
        c = proj.top_cell(u, v, k)
        self.plant(tex, (c[0], c[1], k + 1), **kw)

    def ray_hit(self, u, v, max_y=60.0):
        """First solid cell hit by the camera ray through picture pixel (u, v)."""
        Y = 1.0
        while Y < max_y:
            X, Z = (u - proj.VPX) * Y / proj.F, (proj.VPY - v) * Y / proj.F
            c = (int((X - proj.OX) // 1), int((Y - proj.OY) // 1), int((Z - proj.OZ) // 1))
            if c in self.cells or c in set(self.water):
                return c
            Y += 0.01
        return None

    def plant_ray(self, tex, u, v, tall=False, size=1.0, px=None):
        """Plant whose base shows at (u, v): stands on the block the ray hits there.
        px: its height in the picture (pixels); scales it to match."""
        c = self.ray_hit(u, v + 2)
        if c is None:
            return
        above = (c[0], c[1], c[2] + 1)
        if above in self.cells:
            return
        if px:
            Y = proj.OY + c[1] + 0.5
            size = px * Y / (proj.F * (2.0 if tall else 0.8))
        self.plant(tex, above, tall=tall, size=size)

    def entity(self, kind, name, pos, yaw=0.0, pose=None, **kw):
        self.entities.append(dict(kind=kind, name=name, pos=pos, yaw=yaw, pose=pose or {}, **kw))

    def grassify(self):
        """Dirt with air above becomes grass (natural terrain)."""
        for c, bt in list(self.cells.items()):
            if bt == "dirt" and (c[0], c[1], c[2] + 1) not in self.cells:
                self.cells[c] = "grass"


# ======================================================================== layout
def build_arch(w):
    """The cave hill: observed arch blocks continue back into the hill; the hill's top
    is the arch's top row (nothing above it), the tunnel stays open below."""
    stone = {"arch_r2_b", "arch_r2_c", "arch_l_1", "arch_l_2", "arch_l_3", "arch_l_4",
             "arch_r_1", "pillar_3", "arch_r_2"}
    BACK = 30
    arch = [b for b in G["blocks"] if b["kind"] == "arch"]
    top = max(b["cell"][2] for b in arch)
    for b in arch:
        i, j, k = b["cell"]
        bt = "stone" if b["name"] in stone else "dirt"
        w.box(bt, i, i, j, BACK, k, k, replace=False)
        w.box("dirt", i, i, j + 1, BACK, k + 1, top, replace=False)   # hill behind, up to the top row
    # left wall of the mouth down to the ground, pillar under the pig
    w.box("stone", -3, -3, 20, BACK, GROUND + 1, 0, replace=False)
    w.box("dirt", 2, 3, 19, BACK, GROUND + 1, -2, replace=False)
    w.box("dirt", -3, 3, BACK, BACK + 1, GROUND + 1, top, replace=False)   # back of the tunnel


MODEL_H = {"steve": 2.0, "alex": 2.0, "zombie": 2.0, "skeleton": 2.0, "creeper": 1.625,
           "pig": 1.0, "sheep": 1.41, "chicken": 0.94, "enderman": 3.125,
           "rabbit": 0.9, "bat": 0.6, "salmon": 0.32}


def place(w, kind, name, u, v, Y, top=None, yaw=0.0, pose=None, scale=None, **kw):
    """Entity whose feet show at picture (u, v), Y blocks from the camera. If top (the
    picture row of its head) is given, it is scaled to match the picture's size."""
    X = (u - proj.VPX) * Y / proj.F
    Z = (proj.VPY - v) * Y / proj.F
    if scale is None:
        scale = 1.0 if top is None else (v - top) * Y / (proj.F * MODEL_H[kind])
    w.entity(kind, name, (X, Y, Z), yaw=yaw, pose=pose, scale=scale, **kw)


def fc(u, v, j):
    return proj.front_cell(u, v, j)


def tc(u, v, k):
    return proj.top_cell(u, v, k)


def build_ground(w):
    w.box("dirt", -40, 40, 3, 70, GROUND - 3, GROUND)
    # near-left foreground is one level lower (pond level)
    for i in range(-40, 41):
        for j in range(3, 12):
            X, Y, Z = proj.cell_point(i, j, GROUND, 0.5, 0.5, 1.0)
            u, v = proj.project(X, Y, Z)
            if u < 430 - (627 - v) * 0.6:
                w.cells.pop((i, j, GROUND), None)


def build_pond(w):
    """Pond one level down, fed by a 2-wide, 3-tall waterfall from a ledge (row 17)."""
    pond = [(150, 548), (330, 538), (470, 538), (545, 572), (525, 640), (140, 640)]
    for i in range(-60, 61):
        for j in range(3, 40):
            X, Y, Z = proj.cell_point(i, j, GROUND - 1, 0.5, 0.5, 1.0)
            if inside(pond, *proj.project(X, Y, Z)):
                w.cells.pop((i, j, GROUND), None)
                w.water.append((i, j, GROUND - 1))
                w.cells.pop((i, j, GROUND - 1), None)
    # ledge behind / left of the waterfall (top at level -1); the fall is columns -9..-8
    w.box("dirt", -16, -8, 17, 28, GROUND, -1)
    w.clear(-9, -8, 17, 19, GROUND, -1)
    for k in range(GROUND, 0):
        w.water += [(-9, 17, k), (-8, 17, k)]
    w.water += [(-9, 18, -1), (-8, 18, -1), (-9, 19, -1), (-8, 19, -1)]
    w.box("dirt", -9, -8, 18, 19, GROUND, -2)
    w.box("dirt", -10, -10, 16, 16, GROUND, -2)        # mushroom ledge left of the fall
    # flat grass ledges in the pond's left half, level with the water (flowers stand on them)
    isl = [(150, 560), (250, 560), (305, 598), (305, 627), (215, 627)]
    for i in range(-60, 61):
        for j in range(3, 40):
            c = (i, j, GROUND - 1)
            X, Y, Z = proj.cell_point(i, j, GROUND - 1, 0.5, 0.5, 1.0)
            if c in w.water and inside(isl, *proj.project(X, Y, Z)):
                w.water.remove(c)
                w.put("dirt", c)


def build_left_tree(w):
    """Big oak in front on the left: 1-wide trunk (row 8) under a canopy whose front
    is row 6, two blocks tall (levels 0-1) with a layer on top set back a row."""
    ti, tj, _ = fc(70, 420, 8)
    w.box("oak_log", ti, ti, tj, tj, GROUND + 1, -1)
    w.box("oak_leaves", -20, -4, 6, 8, 0, 1)        # front face 2 tall, right edge x~205
    w.box("oak_leaves", -20, -5, 7, 8, 2, 2)        # block on top, set back a row


def build_left_mid_trees(w):
    """Darker trees behind, left of the arch."""
    w.fill_front("oak_leaves", [(335, 190), (430, 190), (430, 262), (335, 262)], 18, deep=3)
    w.fill_front("oak_leaves", [(380, 150), (470, 150), (470, 200), (380, 200)], 20, deep=3)
    w.fill_front("oak_leaves", [(250, 255), (400, 255), (400, 335), (250, 335)], 16, deep=3)
    w.fill_front("oak_leaves", [(300, 330), (470, 330), (470, 400), (300, 400)], 21, deep=2)
    i, j, _ = fc(300, 420, 21)
    w.box("birch_log", i, i, j, j, GROUND + 1, -1)


def build_right_trees(w):
    # big tree on the right: canopy front row 6, bottom level 1 (its left face is the
    # long diagonal), a layer on top set back a row, a lower leaf block at row 11,
    # trunk in row 10 at the frame edge
    w.box("oak_leaves", 3, 12, 6, 10, 1, 1)
    w.box("oak_leaves", 4, 12, 7, 9, 2, 2)
    w.box("oak_leaves", 4, 5, 11, 12, 0, 0)
    w.box("oak_log", 6, 6, 10, 10, GROUND + 1, 0)
    # tree behind the arch on the right, and the dark one over the enderman
    w.fill_front("oak_leaves", [(650, 140), (760, 140), (760, 235), (650, 235)], 22, deep=3)
    w.fill_front("dark_oak_leaves", [(760, 165), (860, 165), (860, 235), (760, 235)], 22, deep=3)
    w.fill_front("dark_oak_leaves", [(735, 230), (800, 230), (800, 300), (735, 300)], 22, deep=3)
    i, j, _ = fc(815, 400, 24)
    w.box("dark_oak_log", i, i, j, j, GROUND + 1, 1)
    i, j, _ = fc(1025, 420, 14)
    w.box("birch_log", i, i, j, j, GROUND + 1, GROUND + 1)


def build_forest(w):
    """Dark woods filling the background behind everything (rows 30+)."""
    for i in range(-40, 41):
        top = 1 + (i * 7 + 3) % 3 - (1 if abs(i) < 4 else 0)
        for j in range(31, 37):
            for k in range(GROUND + 1, top + 1):
                w.put("dark_oak_leaves", (i, j, k), replace=False)
        if i % 5 == 0:
            w.box("dark_oak_log", i, i, 30, 30, GROUND + 1, top - 1, replace=False)


def build_right_terrain(w):
    w.fill_front("dirt", [(700, 330), (760, 330), (760, 500), (700, 500)], 17, deep=3)
    w.fill_front("stone", [(880, 300), (960, 300), (960, 420), (880, 420)], 16, deep=2)
    w.fill_front("dirt", [(905, 430), (1115, 430), (1115, 520), (905, 520)], 12, deep=4)
    # front grass blocks, bottom right, top at the heroes' level; lower ground in front
    for i in range(-30, 31):
        for j in range(1, 8):
            w.cells.pop((i, j, GROUND), None)
    # the heroes' grass runs right down to the bottom of the frame in the centre
    w.fill_top("dirt", [(505, 545), (705, 540), (725, 640), (545, 640)], GROUND, j_range=(1, 9))
    # the big grass block bottom right (front face from y~555)
    w.fill_front("dirt", [(770, 555), (1300, 555), (1300, 700), (770, 700)], 8, deep=3)
    # the pond reaches the heroes' platform: near cells there sit one level down
    for i in range(-3, -1):
        for j in range(4, 10):
            w.cells.pop((i, j, GROUND), None)
            if (i, j, GROUND - 1) not in w.water:
                w.cells.pop((i, j, GROUND - 1), None)
                w.water.append((i, j, GROUND - 1))


def build_left_terrain(w):
    w.fill_front("dirt", [(360, 362), (440, 362), (440, 470), (360, 470)], 19, deep=3)
    w.fill_front("dirt", [(345, 446), (390, 446), (390, 540), (345, 540)], 12, deep=2)
    pass  # (near-left leaf bush removed: the art shows the grass bank and lilac there)


PLANTS = [  # (texture, picture x, picture y of the plant's base, tall)
    # on top of the arch
    ("oxeye_daisy", 478, 186, False), ("allium", 503, 196, False), ("short_grass", 525, 196, False),
    ("tall_grass", 598, 172, True), ("allium", 640, 185, False), ("short_grass", 455, 186, False),
    ("short_grass", 680, 214, False),
    # left
    ("oxeye_daisy", 200, 400, False), ("lilac", 30, 595, True, 185), ("allium", 342, 452, False),
    ("short_grass", 345, 548, False, 40), ("tall_grass", 330, 535, True, 70), ("short_grass", 160, 400, False),
    ("short_grass", 395, 362, False), ("tall_grass", 425, 240, True), ("brown_mushroom", 135, 447, False),
    ("dandelion", 245, 585, False, 30), ("oxeye_daisy", 285, 600, False, 45), ("dandelion", 30, 545, False, 25),
    ("short_grass", 230, 495, False), ("sugar_cane", 388, 627, False, 55),
    # centre / right
    ("poppy", 548, 612, False, 35), ("oxeye_daisy", 705, 482, False, 30), ("tall_grass", 745, 485, True, 70),
    ("cornflower", 905, 515, False, 50), ("cornflower", 762, 612, False, 45), ("red_mushroom", 875, 553, False, 25),
    ("tall_grass", 890, 390, True), ("allium", 870, 362, False), ("oxeye_daisy", 737, 332, False),
    ("allium", 805, 312, False), ("dandelion", 868, 296, False), ("short_grass", 760, 340, False),
    ("short_grass", 930, 432, False), ("short_grass", 1000, 440, False), ("tall_grass", 770, 520, True, 60),
]


def build_plants(w):
    for tex, u, v, tall, *px in PLANTS:
        w.plant_ray(tex, u, v, tall=tall, px=px[0] if px else None)
    c = w.ray_hit(816, 421)
    if c:
        w.plant("torch", (c[0], c[1], c[2] + 1), height=0.625, size=1.0)
    # grass tufts by Steve's foot (small: they are near the camera)
    for u, v in ((470, 575), (490, 590), (455, 600)):
        w.plant_ray("short_grass", u, v, px=40)


def build_entities(w):
    # heroes jumping out of the cave towards the camera
    place(w, "steve", "steve", 535, 560, 7.6, head_box=(503, 382, 565, 442), yaw=-12, root_rot=(15, 0, 0),
          pose=dict(head=(0, 0, -12), arm_r=(0, 100, 0), arm_l=(-55, 0, -10),
                    leg_r=(-55, 20, 0), leg_l=(35, 0, 0)),
          items=[dict(part=None, tex="iron_sword", grip=(-9, -1, 27), angle=125, size=10)])
    place(w, "alex", "alex", 600, 585, 6.6, head_box=(573, 397, 647, 472), yaw=8, root_rot=(25, 0, 0),
          pose=dict(head=(0, 0, 5), arm_r=(20, 0, 0), arm_l=(-55, -30, 0),
                    leg_r=(-20, 0, 0), leg_l=(45, 0, 0)),
          items=[dict(part=None, tex="diamond_pickaxe", grip=(3, -9, 28), angle=50, size=9)])
    place(w, "sheep", "sheep", 420, 522, 9.2, top=400, head_box=(425, 440, 462, 478), yaw=35, root_rot=(0, -10, 0),
          pose=dict(leg_fr=(-40, 0, 0), leg_fl=(-40, 0, 0), leg_br=(40, 0, 0), leg_bl=(40, 0, 0)))
    place(w, "creeper", "creeper", 412, 400, 18.5, top=320, head_box=(398, 320, 432, 352), yaw=5)
    place(w, "skeleton", "skeleton", 258, 494, 18.2, top=395, head_box=(240, 397, 270, 425), yaw=-55,
          pose=dict(arm_r=(-90, 0, 0), arm_l=(-90, 0, 25), head=(0, 0, -10)),
          items=[dict(part="arm_l", tex="bow", grip=(0, -1, -10), angle=-90, size=14)])
    place(w, "zombie", "zombie", 848, 498, 13.7, top=380, head_box=(835, 380, 870, 415), yaw=-55,
          pose=dict(arm_r=(-90, 0, 0), arm_l=(-90, 0, 0), leg_r=(-30, 0, 0), leg_l=(30, 0, 0)))
    place(w, "pig", "pig", 683, 357, 19.2, top=290, head_box=(648, 300, 686, 336), yaw=-50)
    place(w, "chicken", "chicken", 660, 614, 5.6, top=528, head_box=(667, 525, 705, 570), yaw=8,
          pose=dict(wing_r=(0, 120, 0), wing_l=(0, -120, 0)))
    place(w, "enderman", "enderman", 795, 420, 26, top=262, head_box=(780, 262, 812, 290))
    place(w, "rabbit", "rabbit", 1000, 435, 12, top=380, yaw=-90, head_box=(982, 388, 1010, 410))
    place(w, "salmon", "fish1", 350, 578, 13, yaw=95, head_box=(345, 563, 372, 578))
    place(w, "salmon", "fish2", 403, 585, 12, yaw=80, head_box=(400, 568, 422, 585))
    # figures deep in the tunnel, silhouetted by the glow
    place(w, "zombie", "cave_zombie1", 532, 395, 27, top=345, yaw=15,
          pose=dict(arm_r=(-80, 0, 0), arm_l=(-80, 0, 0), leg_r=(-20, 0, 0), leg_l=(20, 0, 0)))
    place(w, "zombie", "cave_zombie2", 560, 392, 29, top=342, yaw=-20,
          pose=dict(arm_r=(-70, 0, 0), arm_l=(-90, 0, 0)))
    place(w, "bat", "bat", 592, 300, 20, top=270, yaw=0, head_box=(585, 284, 600, 296))


def build():
    w = World()
    build_ground(w)
    build_arch(w)
    build_pond(w)
    build_left_terrain(w)
    build_right_terrain(w)
    build_left_tree(w)
    build_left_mid_trees(w)
    build_right_trees(w)
    build_forest(w)
    w.grassify()
    build_plants(w)
    build_entities(w)
    return w


if __name__ == "__main__":
    w = build()
    print(len(w.cells), "cells", len(w.plants), "plants", len(w.entities), "entities")
