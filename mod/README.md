# Scratch Map (Fabric, Minecraft 26.4)

One big, high-resolution map (1024 x 576 pixels, 1 block per pixel by default). While you hold it, a thin
pen scratches the map open under your feet and shows the ground colour there. Put it away and you can
walk anywhere without drawing. A faint copy of the line art shows through the black coat as a tracing guide.

## Use
- `/scratchmap setup [scale] [pen]` builds the rainbow swirl floor (1024 x 576 blocks at scale 1) centred
  on you, one block below your feet, and gives you a Scratch Map. It takes about 20 seconds.
- `/scratchmap here [scale] [pen]` puts a fresh canvas on whatever ground is already around you.
- Hold the Scratch Map (main hand or off hand) and walk to draw. The red dot is you.
- **M** toggles the big view, **G** toggles the tracing guide.
- `/scratchmap pen <radius>`: 0 = 1 px line, 1 = 3 px (default), 2 = 5 px ...
- `/scratchmap clear`, `/scratchmap reveal` (scratch all loaded ground), `/scratchmap info`,
  `/scratchmap give`, `/scratchmap remove`.

The canvas is saved in `<world>/data/scratchmap.bin`.

## Build
`./gradlew build` (JDK 25) gives `build/libs/scratchmap-1.0.0.jar`; needs Fabric Loader 0.20.1+ and Fabric API.
`./gradlew runSelftest` runs an automatic in-game test in `run-selftest/` (screenshots in its `screenshots/`).

The floor layout comes from `../blender/make_scratchmap_layout.py` (swirl settings: arms 4, twist 0.25,
rotation 295, centre 0.50/0.62, saturation 92%, brightness lift 175), dithered onto 95 solid blocks.
