# MODLOG: Scratch Map

- Target: Minecraft 26.4, Fabric Loader 0.20.1, Fabric API 0.169.3+26.4, Loom 1.19-SNAPSHOT, JDK 25 (unobfuscated, Mojang names).
- Route: Fabric mod with its own hi-res canvas (not vanilla maps: vanilla map reveal radius is 64 blocks, 128x128 px).
- Server: Canvas.java stamps a disc (pen radius) along a Bresenham line between ticks for each player holding the item;
  samples WORLD_SURFACE heightmap top block; sends (index, stateId+1) pairs; full sync on join. Saved gzip to data/scratchmap.bin.
- Client: NativeImage + TextureResources.from2dImage + TextureManager.registerProvider(id, new ExternalTextureProvider(tex));
  updates via image.writeToGpuTexture(RenderSystem.getDevice().createCommandEncoder(), tex.texture()). Colours = average block texture.
- 26.4 gotchas:
  1. Brigadier IntegerArgumentType is refused ("Invalid argument type"): use net.minecraft.commands.arguments.IntegerArgument.
  2. Coloured blocks are ColorCollections (Blocks.CONCRETE.pick(DyeColor)), no Blocks.WHITE_CONCRETE.
  3. Fabric HudElement.extractRenderState(GuiGraphicsExtractor) takes no DeltaTracker.
  4. Options has no hideGui field.
  5. DynamicTexture is gone; see the client line above.
- Verified 2026-12-13 with runSelftest: floor built (402 ticks), circle + line drawn, no line while the map was put away,
  map colours match the floor after /scratchmap reveal.
- Untouched: the user's .minecraft. Tests only in mod/run-selftest.

## Tracing video, take 5 (2026-12-14) - kept
- Camera yaw follows the net direction the pen moved while drawing, averaged over ~0.5 s of video
  (VIEW_AVG in blender/video_timeline.py), with a quick spring (omega >= 6). Real speed: ~4 deg off the line;
  fast time-lapse: ~64 deg off (was ~102), because the tracer jumps between short strokes in all directions.
- The user prefers this: the held map stays steady in frame while the swirl background swings around.
- Take 4 (smoothed camera) kept as output/scratchmap_tracing_video*_take4.mp4.

## Tracing video, take 6 (2026-12-14)
- Camera yaw = the exact heading at each frame's game time (CAMERA_EXACT in video_timeline.py), the same as the
  map marker; hand tremor only at real speed. Time-lapse: median 56 deg of turn per frame, 5% over 250 deg.
- Gotcha: vanilla hand sway (LocalPlayer.xBob/yBob ease toward the view each tick) swung the held map off-centre
  on those turns. Video.beforeRender pins xBob/yBob (and the O copies) to the view on time-lapse frames.
- Take 5 (averaged camera) kept as output/scratchmap_tracing_video*_take5.mp4.
