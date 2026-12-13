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

    def entity(self, kind, name, pos, yaw=0.0, pose=None, **kw):
        self.entities.append(dict(kind=kind, name=name, pos=pos, yaw=yaw, pose=pose or {}, **kw))

    def grassify(self):
        """Dirt with air above becomes grass (natural terrain)."""
        for c, bt in list(self.cells.items()):
            if bt == "dirt" and (c[0], c[1], c[2] + 1) not in self.cells:
                self.cells[c] = "grass"


# ======================================================================== layout
def build_arch(w):
    """The cave hill: observed arch blocks continue back into the hill."""
    stone = {"arch_r2_b", "arch_r2_c", "arch_l_1", "arch_l_2", "arch_l_3", "arch_l_4",
             "arch_r_1", "pillar_3"}
    BACK = 30
    arch = [b for b in G["blocks"] if b["kind"] == "arch"]
    lowest = {}
    for b in arch:
        i, j, k = b["cell"]
        bt = "stone" if b["name"] in stone else "dirt"
        if i not in lowest or k < lowest[i][2]:
            lowest[i] = (i, j, k)
        w.box(bt, i, i, j, BACK, k, k, replace=False)
        w.box("dirt", i, i, j + 1, BACK, k + 1, 5, replace=False)   # hill above, behind
    for i, (_, j, k) in lowest.items():
        if i < -2 or i > 1:                                          # walls beside the cave
            w.box("dirt", i, i, j, BACK, GROUND + 1, k - 1, replace=False)
    w.box("dirt", -3, 3, BACK, BACK + 1, GROUND + 1, 5, replace=False)   # back of the tunnel


def build_ground(w):
    w.box("dirt", -40, 40, 4, 70, GROUND - 2, GROUND)


def build():
    w = World()
    build_ground(w)
    build_arch(w)
    w.grassify()
    return w


if __name__ == "__main__":
    w = build()
    print(len(w.cells), "cells", len(w.plants), "plants", len(w.entities), "entities")
