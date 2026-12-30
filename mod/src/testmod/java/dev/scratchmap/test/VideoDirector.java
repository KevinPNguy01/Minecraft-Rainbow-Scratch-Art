package dev.scratchmap.test;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import dev.scratchmap.ScratchMap;
import java.nio.file.Path;
import java.util.function.Consumer;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.tutorial.TutorialSteps;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.Difficulty;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;

/**
 * Dev-only: records the tracing video (-Dscratchmap.video=work/video). Makes a fresh flat world with the swirl
 * floor, digs the holes the take fills in, fills the hotbar with leftover gradient blocks and the Scratch Map,
 * loads the whole floor, then hands over to {@link Video} for the frame-by-frame recording.
 */
public class VideoDirector implements ClientModInitializer {
	private static final String WORLD = "smvideo";
	private int phase, ticks;
	private volatile boolean serverDone;
	private volatile boolean allLoaded;

	@Override
	public void onInitializeClient() {
		String dir = System.getProperty("scratchmap.video");
		if (dir == null) return;
		try {
			Video.load(Path.of(dir));
		} catch (Exception e) {
			throw new RuntimeException("could not read the take in " + dir, e);
		}
		ClientTickEvents.START_CLIENT_TICK.register(Video::onTick);
		ClientTickEvents.END_CLIENT_TICK.register(this::tick);
	}

	private void tick(Minecraft mc) {
		mc.options.pauseOnLostFocus = false;
		if (Video.active || Video.finished) return;
		switch (phase) {
			case 0 -> {
				mc.options.onboardAccessibility = false;
				mc.options.tutorialStep = TutorialSteps.NONE;
				mc.options.renderDistance().set(16);
				mc.options.simulationDistance().set(12);
				mc.options.fov().set(70);
				mc.options.enableVsync().set(false);
				mc.options.framerateLimit().set(260);
				mc.options.save();
				if (mc.gui.overlay() == null && mc.gui.screen() != null && mc.level == null) {
					phase = 1;
					if (mc.getLevelSource().levelExists(WORLD)) {
						try (var access = mc.getLevelSource().createAccess(WORLD)) {
							access.deleteLevel();
						} catch (java.io.IOException e) {
							throw new RuntimeException(e);
						}
					}
					LevelSettings settings = new LevelSettings(WORLD, GameType.CREATIVE,
							new LevelSettings.DifficultySettings(Difficulty.PEACEFUL, false, false), true, WorldDataConfiguration.DEFAULT);
					mc.createWorldOpenFlows().createFreshLevel(WORLD, settings, new WorldOptions(12345L, false, false),
							WorldPresets::createTestWorldDimensions, new TitleScreen());
				}
			}
			case 1 -> {
				if (mc.player != null && mc.getSingleplayerServer() != null && ++ticks > 60) {
					phase = 2;
					ticks = 0;
					onServer(mc, p -> {
						command(p, "time set noon");
						command(p, "gamerule advance_time false");
						command(p, "gamerule advance_weather false");
						command(p, "weather clear");
						command(p, "gamerule spawn_mobs false");
						command(p, "gamerule send_command_feedback false");
						command(p, "scratchmap setup");
					});
				}
			}
			case 2 -> { // wait for the floor
				if (dev.scratchmap.client.ScratchMapClientAccess.present() && dev.scratchmap.client.ScratchMapClientAccess.origin() != null) {
					phase = 3;
					int[] o = dev.scratchmap.client.ScratchMapClientAccess.origin();
					Video.ox = o[0];
					Video.oz = o[1];
					onServer(mc, p -> prepare(p, o[0], o[1]));
				}
			}
			case 3 -> { // wait for the server side, the whole floor loaded, and the terrain around the start built
				if (!serverDone) return;
				// the first frame's slot from now on, so the hand's switch animation is long over when recording starts
				mc.player.getInventory().setSelectedSlot(Video.slot[0]);
				onServer(mc, p -> allLoaded = floorLoaded(p.level()));
				if (!allLoaded || ++ticks < 100 || !mc.levelRenderer.hasRenderedAllSections()) return;
				phase = 4;
				mc.player.getInventory().setSelectedSlot(Video.slot[0]);
				dev.scratchmap.client.ScratchMapClientAccess.style(3);
				mc.gui.hud.getChat().clearMessages(false);
				mc.gui.toastManager().clear();
				try {
					Video.start(mc, System.getProperty("scratchmap.video.out", "video.mp4"),
							System.getProperty("scratchmap.video.ffmpeg", "ffmpeg"));
				} catch (Exception e) {
					throw new RuntimeException(e);
				}
			}
			default -> {
			}
		}
	}

	private void prepare(ServerPlayer p, int x0, int z0) {
		ServerLevel level = p.level();
		JsonArray floor = Video.setup.getAsJsonArray("floor");
		int w = floor.get(0).getAsInt(), h = floor.get(1).getAsInt();
		int cx0 = Math.floorDiv(x0, 16), cz0 = Math.floorDiv(z0, 16), cx1 = Math.floorDiv(x0 + w - 1, 16), cz1 = Math.floorDiv(z0 + h - 1, 16);
		for (int a = cx0; a <= cx1; a += 16) {
			for (int b = cz0; b <= cz1; b += 16) {
				command(p, "forceload add " + a * 16 + " " + b * 16 + " " + Math.min(cx1, a + 15) * 16 + " " + Math.min(cz1, b + 15) * 16);
			}
		}
		command(p, "scratchmap clear");
		JsonArray start = Video.setup.getAsJsonArray("start");
		double sx = x0 + start.get(0).getAsDouble(), sz = z0 + start.get(1).getAsDouble();
		int top = level.getHeight(Heightmap.Types.WORLD_SURFACE, (int) Math.floor(sx), (int) Math.floor(sz));
		Video.oy = top;
		for (JsonElement e : Video.holes()) {
			JsonArray hole = e.getAsJsonArray();
			BlockPos pos = new BlockPos(x0 + hole.get(0).getAsInt(), top - 1, z0 + hole.get(1).getAsInt());
			String expect = hole.get(2).getAsString();
			String was = BuiltInRegistries.BLOCK.getKey(level.getBlockState(pos).getBlock()).toString();
			if (!was.equals(expect)) Video.LOG.warn("hole at {} is {} but the plan expects {}", pos, was, expect);
			level.setBlock(pos, Blocks.AIR.defaultBlockState(), 3);
		}
		var inv = p.getInventory();
		inv.clearContent();
		for (JsonElement e : Video.setup.getAsJsonArray("hotbar")) {
			JsonArray s = e.getAsJsonArray();
			inv.setItem(s.get(0).getAsInt(), new ItemStack(BuiltInRegistries.ITEM.getValue(Identifier.parse(s.get(1).getAsString())), s.get(2).getAsInt()));
		}
		inv.setItem(Video.setup.get("mapSlot").getAsInt(), new ItemStack(ScratchMap.SCRATCH_MAP));
		inv.setSelectedSlot(Video.slot[0]);
		double sy = Video.setup.has("startY") ? Video.setup.get("startY").getAsDouble() : 0;
		p.getAbilities().flying = sy > 0.05;
		p.onUpdateAbilities();
		p.connection.teleport(sx, top + sy, sz, Video.camYaw[0], Video.camPitch[0]);
		Video.LOG.info("floor corner {}, {}, top y {}; start {}, {}", x0, z0, top, sx, sz);
		serverDone = true;
	}

	private boolean floorLoaded(ServerLevel level) {
		JsonArray floor = Video.setup.getAsJsonArray("floor");
		int x0 = (int) Video.ox, z0 = (int) Video.oz, w = floor.get(0).getAsInt(), h = floor.get(1).getAsInt();
		for (int cx = Math.floorDiv(x0, 16); cx <= Math.floorDiv(x0 + w - 1, 16); cx++) {
			for (int cz = Math.floorDiv(z0, 16); cz <= Math.floorDiv(z0 + h - 1, 16); cz++) {
				if (!level.hasChunk(cx, cz)) return false;
			}
		}
		return true;
	}

	private static void onServer(Minecraft mc, Consumer<ServerPlayer> task) {
		MinecraftServer server = mc.getSingleplayerServer();
		server.executeBlocking(() -> task.accept(server.getPlayerList().getPlayer(mc.player.getUUID())));
	}

	private static void command(ServerPlayer p, String cmd) {
		Video.LOG.info("/{}", cmd);
		MinecraftServer server = p.level().getServer();
		server.getCommands().performPrefixedCommand(p.createCommandSourceStack().withSuppressedOutput(), cmd);
	}
}
