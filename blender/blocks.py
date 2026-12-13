"""Blocks observed in the key art.

Each entry: (u0, v0, u1, v1, wide, deep, name, kind)
  u0..v1  the front face as a pixel rectangle in the 1115x627 picture
  wide    how many blocks wide that face is (its height in blocks follows from
          the rectangle's proportions)
  deep    how many blocks it extends away from the camera
  kind    arch     part of the cave hill: extends back into the hill
          terrain  ground block: column filled down to the ground, `deep` deep
          log      tree trunk: column down to the ground
          leaves   canopy box
          water    the waterfall
Only `arch` blocks are used to fit the camera (blender/fit_grid.py); everything
else is snapped onto that grid.
"""

BLOCKS = [
    # ---- cave arch, top row
    (441, 184, 484, 228, 1, 1, "arch_top_l", "arch"),
    (528, 172, 574, 215, 1, 1, "arch_top_c1", "arch"),
    (574, 172, 620, 215, 1, 1, "arch_top_c2", "arch"),
    (620, 184, 662, 215, 1, 1, "arch_top_r", "arch"),
    # second row
    (484, 215, 528, 260, 1, 1, "arch_r2_a", "arch"),
    (528, 220, 575, 260, 1, 1, "arch_r2_b", "arch"),
    (577, 226, 618, 268, 1, 1, "arch_r2_c", "arch"),
    (620, 214, 665, 260, 1, 1, "arch_r2_d", "arch"),
    (665, 229, 704, 270, 1, 1, "arch_r2_e", "arch"),
    # left side of the mouth
    (441, 228, 484, 267, 1, 1, "arch_l_1", "arch"),
    (441, 267, 484, 306, 1, 1, "arch_l_2", "arch"),
    (486, 288, 528, 320, 1, 1, "arch_l_3", "arch"),
    (447, 320, 488, 361, 1, 1, "arch_l_4", "arch"),
    # right side of the mouth
    (607, 294, 647, 332, 1, 1, "arch_r_1", "arch"),
    (655, 280, 697, 315, 1, 1, "arch_r_2", "arch"),
    (697, 277, 740, 332, 1, 1, "arch_r_3", "arch"),
    # pillar under the pig
    (663, 357, 707, 400, 1, 1, "pillar_1", "arch"),
    (707, 357, 751, 400, 1, 1, "pillar_2", "arch"),
    (663, 400, 707, 440, 1, 1, "pillar_3", "arch"),

    # ---- left side
    (360, 362, 400, 402, 1, 2, "creeper_col_top", "terrain"),
    (398, 400, 440, 440, 1, 2, "creeper_step", "terrain"),
    (346, 446, 386, 490, 1, 2, "sheep_col_top", "terrain"),
    (122, 445, 152, 480, 1, 2, "mushroom_ledge", "terrain"),
    (122, 405, 222, 540, 2, 3, "waterfall", "water"),
    (0, 290, 125, 627, 2, 2, "trunk_left", "log"),
    (60, 30, 200, 140, 3, 5, "canopy_left_high", "leaves"),
    (0, 140, 170, 330, 3, 5, "canopy_left_low", "leaves"),

    # ---- centre foreground
    (650, 482, 700, 540, 1, 2, "chicken_back_block", "terrain"),
    (700, 455, 770, 520, 1, 2, "flower_ledge", "terrain"),

    # ---- right side
    (705, 330, 760, 400, 1, 2, "right_col_top", "terrain"),
    (880, 300, 960, 400, 2, 2, "stone_behind_zombie", "terrain"),
    (1035, 440, 1115, 520, 1, 2, "right_ledge", "terrain"),
    (865, 557, 994, 627, 1, 3, "front_right_block", "terrain"),
    (1035, 230, 1115, 627, 2, 2, "trunk_right", "log"),
    (960, 10, 1115, 170, 3, 5, "canopy_right_high", "leaves"),
    (1000, 170, 1115, 330, 2, 5, "canopy_right_low", "leaves"),
]
