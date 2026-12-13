package dev.scratchmap.test;

import java.util.function.Consumer;
import dev.scratchmap.ScratchMap;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.Difficulty;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Dev-only end-to-end test: fresh flat world, /scratchmap setup, then walk a circle holding the map, walk
 * away with it put away, and draw a straight line holding it again. Screenshots go to run-selftest/screenshots.
 */
public class SelfTest implements ClientModInitializer {
	private static final Logger LOG = LoggerFactory.getLogger("SM-SELFTEST");
	private static final String WORLD = "smselftest";

	private int phase, ticks, total;
	private double cx, cy, cz;

	@Override
	public void onInitializeClient() {
		if (!Boolean.getBoolean("scratchmap.selftest")) return;
		ClientTickEvents.END_CLIENT_TICK.register(this::tick);
	}

	private void tick(Minecraft mc) {
		mc.options.pauseOnLostFocus = false;
		if (++total > 20 * 600) {
			LOG.info("FAIL timed out in phase {}", phase);
			mc.stop();
			return;
		}
		switch (phase) {
			case 0 -> {
				if (mc.options.onboardAccessibility) {
					mc.options.onboardAccessibility = false;
					mc.options.save();
				}
				if (mc.gui.overlay() == null && mc.gui.screen() != null && mc.level == null) {
					phase = 1;
					if (mc.getLevelSource().levelExists(WORLD)) {
						try (var access = mc.getLevelSource().createAccess(WORLD)) {
							access.deleteLevel();
						} catch (java.io.IOException e) {
							LOG.info("FAIL could not delete old world {}", e.toString());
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
						command(p, "gamerule doDaylightCycle false");
						command(p, "scratchmap setup");
						cx = p.getX(); cy = p.getY(); cz = p.getZ();
					});
				}
			}
			case 2 -> { // wait for the floor
				ticks++;
				if (dev.scratchmap.client.ScratchMapClientAccess.present()) {
					LOG.info("floor built after {} ticks", ticks);
					phase = 3;
					ticks = 0;
					onServer(mc, p -> p.setItemSlot(EquipmentSlot.MAINHAND, new ItemStack(ScratchMap.SCRATCH_MAP)));
				}
			}
			case 3 -> { // circle, holding the map
				ticks++;
				double a = ticks / 180.0 * Math.PI * 2, r = 70;
				move(mc, cx + r * Math.cos(a), cz + r * Math.sin(a));
				if (ticks == 2) shot(mc, "01_start");
				if (ticks >= 182) { phase = 4; ticks = 0; onServer(mc, p -> p.setItemSlot(EquipmentSlot.MAINHAND, ItemStack.EMPTY)); }
			}
			case 4 -> { // walk away with the map put away: must not draw
				ticks++;
				move(mc, cx + 70 + ticks * 1.5, cz);
				if (ticks >= 60) { phase = 5; ticks = 0; onServer(mc, p -> p.setItemSlot(EquipmentSlot.MAINHAND, new ItemStack(ScratchMap.SCRATCH_MAP))); }
			}
			case 5 -> { // straight line, holding again
				ticks++;
				move(mc, cx + 160 + ticks * 2.0, cz - 80 + ticks * 1.0);
				if (ticks >= 100) { phase = 6; ticks = 0; shot(mc, "02_hud_after_drawing"); }
			}
			case 6 -> {
				ticks++;
				if (ticks == 5) dev.scratchmap.client.ScratchMapClientAccess.bigView(true);
				if (ticks == 15) shot(mc, "03_big_view");
				if (ticks == 20) onServer(mc, p -> command(p, "scratchmap info"));
				if (ticks == 25) onServer(mc, p -> command(p, "scratchmap reveal"));
				if (ticks == 60) shot(mc, "04_big_view_revealed_loaded");
				if (ticks == 65) {
					dev.scratchmap.client.ScratchMapClientAccess.bigView(false);
					onServer(mc, p -> {
						p.setItemSlot(EquipmentSlot.MAINHAND, ItemStack.EMPTY);
						p.getAbilities().flying = true;
						p.onUpdateAbilities();
						p.connection.teleport(cx, cy + 90, cz + 60, 180f, 60f);
					});
				}
				if (ticks == 160) shot(mc, "05_floor_from_above");
				if (ticks == 170) { LOG.info("SELFTEST DONE"); mc.stop(); }
			}
			default -> {
			}
		}
	}

	private void move(Minecraft mc, double x, double z) {
		onServer(mc, p -> p.connection.teleport(x, cy, z, p.getYRot(), 30f));
	}

	private void onServer(Minecraft mc, Consumer<ServerPlayer> task) {
		MinecraftServer server = mc.getSingleplayerServer();
		server.executeBlocking(() -> task.accept(server.getPlayerList().getPlayer(mc.player.getUUID())));
	}

	private void command(ServerPlayer p, String cmd) {
		LOG.info("/{}", cmd);
		p.level().getServer().getCommands().performPrefixedCommand(p.createCommandSourceStack(), cmd);
	}

	private void shot(Minecraft mc, String name) {
		Screenshot.grab(mc.gameDirectory, "sm_" + name + ".png", mc.gameRenderer.mainRenderTarget(), 1, msg -> LOG.info("screenshot {}", name));
	}
}
