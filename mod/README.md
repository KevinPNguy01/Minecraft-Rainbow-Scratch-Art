# Scratch Map (Fabric, Minecraft 26.4)

One big, high-resolution map (2048 x 1152 pixels over a 1024 x 576 block floor: 2 pixels per block by default). It looks and is held exactly
like a vanilla filled map (same paper texture, same one- and two-handed poses, tilts as you look up and down),
but it is rectangular and has 16x as many pixels across (2048 vs 128). While you hold it, a thin pen fills the map in under your feet
with the ground colour there. Put it away and you can walk anywhere without drawing. Unexplored parts are
plain empty map paper (vanilla's map_background.png), with no guide lines. Press **N** to switch style:
empty map paper, black background, empty map paper with darker colours, or a black map (the vanilla map's
ragged shape, all dark, with a grey outline).

## Use
- `/scratchmap setup [scale] [pen] [res]` builds the rainbow swirl floor (1024 x 576 blocks at scale 1) centred
  on you, one block below your feet, and gives you a Scratch Map. It takes about 20 seconds.
  `res` is map pixels per block (1-4, default 2): higher gives finer lines on the same floor.
- `/scratchmap here [scale] [pen] [res]` puts a fresh canvas on whatever ground is already around you.
- Hold the Scratch Map and walk to draw. Main hand with an empty off hand holds it in both hands, like a
  vanilla map; otherwise it is held in one hand. The white arrow is you, like a vanilla map marker.
- **M** toggles an optional flat big view of the map, **N** cycles the style.
- `/scratchmap pen <radius>`: 0 = 1 px line, 1 = 3 px (default, 1.5 blocks at res 2), 2 = 5 px ...
- `/scratchmap trace` previews a finished tracing: fills in every line of the line art at the pen width.
- `/scratchmap clear`, `/scratchmap reveal` (scratch all loaded ground), `/scratchmap info`,
  `/scratchmap give`, `/scratchmap remove`.

The canvas is saved in `<world>/data/scratchmap.bin`.

## Build
`./gradlew build` (JDK 25) gives `build/libs/scratchmap-1.0.0.jar`; needs Fabric Loader 0.20.1+ and Fabric API.
`./gradlew runSelftest` runs an automatic in-game test in `run-selftest/` (screenshots in its `screenshots/`);
add `-PsmWidth=1920 -PsmHeight=1080` or `-PsmFullscreen` to test other screen sizes.

The floor layout comes from `../blender/make_scratchmap_layout.py` (swirl settings: arms 4, twist 0.25,
rotation 295, centre 0.50/0.62, saturation 92%, brightness lift 175), turned into a smooth gradient of 12
blocks (chosen from 95) with blue-noise dithering.
