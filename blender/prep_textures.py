"""Prepare tinted / single-frame textures from the extracted vanilla assets.

Reads  assets/mc/assets/minecraft/textures/{block,entity}
Writes assets/derived/*.png (what blender/mc.py loads).
Run with plain Python:  python blender/prep_textures.py
"""
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets/mc/assets/minecraft/textures"
OUT = ROOT / "assets/derived"

GRASS = (0x79, 0xC0, 0x5A)      # bright plains green, as in the key art
FOLIAGE = (0x4E, 0x9A, 0x2E)
BIRCH = (0x80, 0xA7, 0x55)
WATER = (0x3F, 0x76, 0xE4)


def load(rel):
    im = Image.open(SRC / rel).convert("RGBA")
    if im.height > im.width and (SRC / (rel + ".mcmeta")).exists():
        im = im.crop((0, 0, im.width, im.width))           # first animation frame
    return im


def tint(im, rgb):
    r, g, b, a = im.split()
    col = Image.merge("RGB", (r, g, b))
    col = ImageChops.multiply(col, Image.new("RGB", im.size, rgb))
    return Image.merge("RGBA", (*col.split(), a))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = {
        "grass_top": tint(load("block/grass_block_top.png"), GRASS),
        "oak_leaves": tint(load("block/oak_leaves.png"), FOLIAGE),
        "dark_oak_leaves": tint(load("block/dark_oak_leaves.png"), FOLIAGE),
        "birch_leaves": tint(load("block/birch_leaves.png"), BIRCH),
        "short_grass": tint(load("block/short_grass.png"), GRASS),
        "tall_grass_bottom": tint(load("block/tall_grass_bottom.png"), GRASS),
        "tall_grass_top": tint(load("block/tall_grass_top.png"), GRASS),
        "fern": tint(load("block/fern.png"), GRASS),
        "vine": tint(load("block/vine.png"), FOLIAGE),
        "water": tint(load("block/water_still.png"), WATER),
        "lily_pad": tint(load("block/lily_pad.png"), (0x20, 0x80, 0x30)),
    }
    side = load("block/grass_block_side.png")
    side.alpha_composite(tint(load("block/grass_block_side_overlay.png"), GRASS))
    jobs["grass_side"] = side
    for name in ("dirt", "stone", "oak_log", "oak_log_top", "birch_log", "birch_log_top",
                 "dark_oak_log", "dark_oak_log_top", "oxeye_daisy", "cornflower", "allium",
                 "dandelion", "poppy", "azure_bluet", "lilac_bottom", "lilac_top",
                 "peony_bottom", "peony_top", "red_mushroom", "brown_mushroom", "torch",
                 "sugar_cane", "pink_tulip", "lily_of_the_valley", "dirt_path_top",
                 "dirt_path_side", "mossy_cobblestone", "cobblestone"):
        p = f"block/{name}.png"
        if (SRC / p).exists():
            im = load(p)
            if name == "sugar_cane":
                im = tint(im, GRASS)
            jobs[name] = im
    for name, im in jobs.items():
        im.save(OUT / f"{name}.png")
    print("wrote", len(jobs), "textures to", OUT)


if __name__ == "__main__":
    main()
