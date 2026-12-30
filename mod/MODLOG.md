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
- Held like a vanilla map (2026-12-13): first person maps live in FirstPersonHandsAndItemsRenderer (26.4; was ItemInHandRenderer).
  Mixin: @ModifyExpressionValue on itemStack.has(DataComponents.MAP_ID) in submitArmWithItem (so the scratch map gets the vanilla
  one/two-handed map poses and pitch tilt), and @Inject HEAD cancellable on submitMap to draw our quads with the same transforms.
  Map units: vanilla picture 128x128 + 7 border; ours keeps the centre and area (170.7 x 96 at 16:9). Paper = 9-slice of
  textures/map/map_background_checkerboard.png (128 px over 142 units; keep 8 px ends, repeat the even-length middle so the checker
  phase holds), built at runtime from the resource manager. Picture at z -0.01, marker sprite (map_decorations atlas, "player" /
  "player_off_map") at z -0.02 with vanilla's 16-step rotation.
  Gotcha 6: RenderTypes.text draws the picture before the paper behind it, so semi-transparent picture pixels show the world, not
  the paper. Keep picture pixels opaque or fully clear (vanilla does); the pencil guide is pre-blended with the paper colour.
  Sources: unzipped the loom sources jars (from Minecraft-Fireworks' loom cache) to ~/mc264-decomp, outside the repo.
- Later (2026-12-13): pencil guide and G key removed; paper is now the plain textures/map/map_background.png (64 px, 9-slice ends
  of 4 px) so unexplored parts look like an empty vanilla map. /scratchmap trace fills guide.png lines (alpha >= 90) widened by the
  pen radius, with the layout's block per pixel (no world sampling, so it works for unloaded chunks). Verified with runSelftest.
- Resolution + styles (2026-12-13): Canvas/Net.Info gained res (pixels per scale blocks; default 2 -> 2048x1152 on the same
  1024x576 floor). Save format v2 (v1 loads as res 1). Client texture is now made by hand with a full mip chain
  (device.createTexture(label, 5, RGBA8_UNORM, w, h, 1, mips) + sampler LINEAR min / NEAREST mag / mipmaps) and dirty-rect
  uploads per level (NativeImage.writeToGpuTexture(enc, tex, mip, 0, x, y) writes a whole small image at an offset). The canvas
  is fully opaque (unexplored = paper's centre colour), so mip averaging never makes see-through pixels (gotcha 6).
  NativeImage.getPixelABGR is private in 26.4: use getPixel/setPixel (ARGB). Trace samples guide.png bilinearly.
  Styles (client, N key): paper / black (0x0E0E10 coat) / dark (colours x 0.70) / black map: a second paper texture recoloured
  from map_background.png (pixels equal to the paper centre colour -> 0x141318, other opaque pixels, i.e. vanilla's darker edge,
  -> outline 0x4C4856), with unexplored canvas pixels in the same fill so it is one sheet. Verified with runSelftest.
- Gradient floor + sharper held map (2026-12-13): layout script now dithers along a hue ramp (48 swirl hues -> nearest block in
  Lab -> 12 stops) with 64x64 void-and-cluster blue noise, so bands fade into each other (SM_DITHER=diffusion = old look).
  Canvas sampler: device.createSampler(clamp, clamp, LINEAR, NEAREST, min(16, limits.maxAnisotropy) unless
  hintsAndWorkarounds().anisotropyHasKnownIssues(), OptionalDouble.empty()); TextureResources.close() does not close the sampler,
  so it is closed separately. runSelftest takes -PsmWidth/-PsmHeight/-PsmFullscreen; verified at 1920x1080 and 2560x1440.
- Tracing video (2026-12-13): blender/export_strokes.py (pen-animation strokes) -> blender/video_timeline.py plans every
  tick + frame (work/video). Dev testmod VideoDirector/Video records frame by frame: DeltaTracker$Timer.advanceGameTime
  overridden while recording, Math.min(10, ticks) cap redirected in Minecraft.runTick, camera set before renderFrame,
  main render target copied to a GpuBuffer after it and piped to ffmpeg (rgba + vflip). Skin: AbstractClientPlayer.getSkin
  -> PlayerSkin.insecure(ResourceTexture). Run: ./gradlew runSelftest -PsmWidth=1920 -PsmHeight=1080 -PsmVideo=<abs work/video>
  -PsmVideoOut=<mp4> -PsmFfmpeg=<ffmpeg.exe>. Mod change: Canvas.penMoved on every move / held-item packet
  (ServerPenMixin), so fast flight traces the exact path. 26.4 gamerules are snake_case (advance_time).
- Untouched: the user's .minecraft. Tests only in mod/run-selftest.

## Tracing video, take 4 (2026-12-14)
- Opens in the sky over the swirl; the map is in hotbar slot 1; the first line is ~95 blocks down Steve's side
  (player strokes 188-191 chained into his leg), traced at real speed.
- The map stays in hand: between lines the pen is lifted instead of swapping items (no flicker).
  New command `/scratchmap pen up|down` (Canvas.setPenLifted). Gotcha: in 26.4 chat commands are run through the
  server's main task queue while movement packets go through `PacketProcessor`, so a command can overtake or trail
  the moves around it. The video therefore carries the pen state in the movement packet's horizontal-collision
  bit (testmod VideoPenSendMixin / VideoPenReceiveMixin), which stays in order.
- Item icon: vanilla map shape, black paper, light outline, one rainbow traced line (readable in a dark slot).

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

## Tracing video, take 7 (2026-12-14)
- HEIGHT 40 (was 150): the floor fills the view and single blocks show.
- Time-lapse hands: view + small sway in xBob/yBob (sines at ~0.1-0.25 Hz, plus a random nudge every 8 frames,
  eased); the view pitch gets a matching 0.3 deg wobble. The first version was too lively; this is the toned-down one.
- Finish: from ~450 blocks before the end (where the time-lapse slows down) the player faces one heading along
  the logo (STEADY_LEN / FINAL_YAW) and scribbles back and forth. Real-speed yaw steps are now at most 0.2 deg/frame.
  Gotcha: set a fixed heading as the unwound equivalent of the current yaw (yaw had wound to about -5850 deg), or
  the frame interpolation spins thousands of degrees.
- Take 6 kept as output/scratchmap_tracing_video*_take6.mp4; take 5 as *_take5.mp4.

## Tracing video, take 8 (2026-12-14)
- Pacing: 1.5 s look at the swirl, 4.5 s of the first line at real speed (FIRST_REAL), then the time-lapse
  (ramp up 240 frames). The detail/foliage pass runs DETAIL_BOOST = 3x faster (multiplier eases between passes).
  Real-speed ending: only the last ~10 blocks (FINAL_LEN), ramp down 200 frames. The look-down and big view are unchanged.
- After the tracing: no tremor or wobble. The camera eases to the exact planned yaw/pitch over 0.5 s.
- 126.6 s total; time-lapse up to 56x (about 170x in the detail pass).

## Tracing video, take 9 (2026-12-14)
- Opening: the player looks out across the floor at pitch 30 and pans 70 deg past the swirl centre, then tilts down to the map.
- The time-lapse is targeted at TIMELAPSE_SECONDS = 56 (frames with speed > real); smax about 100x; DETAIL_BOOST 4.
- Time-lapse sway is 1.5x take 8's (hands 2.1/0.9 + 1.0 nudge yaw, 1.8/0.75 + 0.9 pitch; view pitch wobble 0.45 deg).
- The big view is held 150 ticks (7.5 s). Total 80.6 s: 7.9 s real, then 56 s time-lapse, then 16.7 s real.
- Known glitch (also in take 7): frames 0 to about 20 show the held map sliding down. The equip animation is left over from setup; still to fix.

## Tracing video, take 10 (2026-12-14)
- Opening: look left 40 deg (28 ticks), then sweep right 80 deg (44 ticks), then tilt down to the map.
- Fix for the map flashing in the first frames: the client's selected slot is now set every tick while waiting in
  phase 3, not just at the start of recording, so the equip animation is long over by frame 0.
- Music: blender/video_music.py takes the raw recording (work/rec/take10_raw.mp4) and the song (the user's own
  album-version mp3 from Downloads; not shipped). Song 2:13.5 lands on the big view (bigFrame). The video and the
  music fade to black from song 2:17.5 over 2.5 s, and the video ends there. The song starts about 58 s in and
  fades in over 2 s. The final hold is 131 ticks so the video ends exactly when the fade finishes.

## Mob faces + pacing for take 11 (2026-12-14, not yet recorded)
- The creeper face, skeleton eyes and mouth, and zombie eyes are solid black in the line art. Zhang-Suen thinning turned
  them into stick figures ("Y" shapes, slanted dashes). pen_animation.py now has FACE_FEATURES (hand-read polygons in
  1308x736 source px). They are removed from the line mask before thinning and drawn instead as back-and-forth fill
  rows, one per floor block (FACE_FILLS). export_strokes.py puts the fills at the end of the mob pass.
  Preview: output/face_fix_preview.png. Old strokes kept as work/strokes_before_faces.json.
- The figure at the far right with the scribbled face is a rabbit, not a zombie (left as is).
- Pacing: TIMELAPSE_SECONDS = 54. The logo runs at DETAIL_BOOST (4x) like the detail pass; the slow-down ramp starts
  from that boosted speed. The base time-lapse speed drops to about 89x (was 102x).

## Tracing video, take 11 (2026-12-14)
- Faces are now pixel art on the floor grid (FACE_ART in pen_animation.py). The creeper is its 8x8 texture pattern,
  3 blocks per pixel and square, so the eyes' corners meet the mouth's corners exactly. The skeleton has 3-tall eyes
  and a 2-tall mouth. The zombie has two 7x4 eyes that step up one block with the head tilt. FACE_REMOVE takes the
  originals out of the line mask. Fill paths step only within the shape and lift the pen otherwise.
- Recorded and checked: the faces read clearly on the map. 78.8 s total; the time-lapse is 54 s.
- Raw recording: work/rec/take11_raw.mp4. The music goes on with blender/video_music.py (AUDIO_LEAD 0.5 s).

## Tracing video, take 12 (2026-12-14)
- Gotcha: re-exporting the strokes (face fix) renumbered them. first_line(seed=188) then picked a short stroke by Alex
  (take 11). The first stroke is now found by its endpoints (FIRST_AT), so it is the same 100-block Steve line again.
- After the first line, the rest of the player pass is reordered nearest-next from the first line's end. The next
  stroke starts about 2 blocks away, so it reads as one drawing growing, not a line and then a jump.
- Each face fill is inserted right after the last mob stroke near it (export_strokes.py), so faces are drawn with
  their own mob rather than at the end of the mob pass.
- Raw recording: work/rec/take12_raw.mp4.
