# Key-art parity: progress notes

Goal: the Blender scene matches the launcher key art (input/minecraft-key-art.jpg) as closely as possible.
Line art is on hold.

## Loop
- Render: `"/c/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -P blender/render.py` (RES=2 for 2x; LOGO=0 hides logo)
- Score: `python blender/stats.py` (mean abs error per pixel; lower is better; 31.4 as of 2026-12-13 ~07:00)
- Look: `python blender/compare.py [x0 y0 x1 y1]` -> work/render_compare.png (art | render, blend below)
- Measure the art: `python blender/gridzoom.py name x0 y0 x1 y1 [scale] [src]` -> work/name.png
- Textures: `python blender/prep_textures.py` (tints: GRASS, FOLIAGE, WATER; stone tinted lavender)

## Done
- Trees: left oak (2-tier canopy), right oak (canopy rows 6-10, trunk i=6 j=10), dark oak, birches, background forest rows 31-36
- Arch hill trimmed to the arch top row; tunnel lights CaveGlow (j=29), CaveMouth, PathGlow, FrontRight
- Entities: steve, alex (leaning toward camera via root_rot applied BEFORE fit_head), sheep, creeper, skeleton,
  zombie, pig, chicken, enderman, rabbit, bat, 2 salmon, 2 cave zombies. head_box fitting in render.fit_head
- Plants placed by ray (World.plant_ray, optional px = picture height)
- Logo: assets/derived/logo.png cut from the art, unlit camera plane (render.add_logo)
- Foreground: centre grass to frame bottom, right grass block front at j=8, pond widened, grass ledges in pond

## Next ideas
- Cave zombies still too bright/green (art: dark silhouettes)
- Left canopy shape (art bottom edge ~y330, underside visible), lilac bush, dark red flower at (125,500)
- Right-centre terraces with flowers (760-900, 290-330), vines on the right trunk
- Alex's legs/feet; Steve's leg pose; pickaxe angle
- Colour: row 1 (y 157-313) render lacks blue; right canopy too bright

## In flight (2026-12-13 ~11:00)
- Bloom: render.add_bloom (compositor glare, BLOOM env, default 1.0) gave 29.02 -> 28.94.
- Lighting sweep 2 running: `python blender/sweep.py` -> work/sweep2.log, work/sweep_best.json. Bake the
  multipliers into the light energies in render.setup_lights when done (CaveGlow, CaveMouth, PathGlow,
  FrontRight, HeroFill, MouthFloor, Key, amb).
- Glow card (render.add_glow, GLOW env) tested 1/2/4: all worse; default 0. Score 28.51.
