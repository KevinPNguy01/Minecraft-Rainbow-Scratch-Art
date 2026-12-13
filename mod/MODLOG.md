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
