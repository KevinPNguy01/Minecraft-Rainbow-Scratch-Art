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
import net.minecraft.world.item.Items;
import net.minecraft.world.item.MapItem;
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

	private int phase, ticks, total, wait;
	private double cx, cy, cz;

	@Override
	public void onInitializeClient() {
		if (!Boolean.getBoolean("scratchmap.selftest") || System.getProperty("scratchmap.video") != null) return;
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
			case 6 -> { // held in hands like a vanilla map, at several pitches; one- and two-handed
				ticks++;
				switch (ticks) {
					case 2 -> onServer(mc, p -> {
						command(p, "scratchmap clear");
						command(p, "scratchmap trace");
					});
					case 3 -> { // let the chat messages fade first
						if (++wait < 230) ticks = 2;
					}
					case 5 -> look(mc, cx + 20, cz + 10, 50f);
					case 30 -> shot(mc, "03_paper_held");
					case 32 -> dev.scratchmap.client.ScratchMapClientAccess.bigView(true);
					case 36 -> shot(mc, "04_paper_big_view");
					case 38 -> dev.scratchmap.client.ScratchMapClientAccess.bigView(false);
					case 40 -> dev.scratchmap.client.ScratchMapClientAccess.style(1);
					case 60 -> shot(mc, "05_black_held");
					case 62 -> dev.scratchmap.client.ScratchMapClientAccess.bigView(true);
					case 66 -> shot(mc, "06_black_big_view");
					case 68 -> dev.scratchmap.client.ScratchMapClientAccess.bigView(false);
					case 70 -> dev.scratchmap.client.ScratchMapClientAccess.style(2);
					case 90 -> shot(mc, "07_dark_held");
					case 92 -> dev.scratchmap.client.ScratchMapClientAccess.bigView(true);
					case 96 -> shot(mc, "08_dark_big_view");
					case 98 -> {
						dev.scratchmap.client.ScratchMapClientAccess.bigView(false);
						dev.scratchmap.client.ScratchMapClientAccess.style(3);
					}
					case 110 -> shot(mc, "09_blackmap_held");
					case 112 -> dev.scratchmap.client.ScratchMapClientAccess.bigView(true);
					case 116 -> shot(mc, "09b_blackmap_big_view");
					case 118 -> {
						dev.scratchmap.client.ScratchMapClientAccess.bigView(false);
						look(mc, cx + 20, cz + 10, 20f);
					}
					case 122 -> shot(mc, "09c_blackmap_pitch20");
					case 125 -> {
						look(mc, cx + 20, cz + 10, 40f);
						onServer(mc, p -> {
							p.setItemSlot(EquipmentSlot.MAINHAND, new ItemStack(ScratchMap.SCRATCH_MAP));
							p.setItemSlot(EquipmentSlot.OFFHAND, new ItemStack(Items.TORCH));
						});
					}
					case 155 -> shot(mc, "10_blackmap_one_hand");
					case 160 -> onServer(mc, p -> {
						p.setItemSlot(EquipmentSlot.MAINHAND, ItemStack.EMPTY);
						p.setItemSlot(EquipmentSlot.OFFHAND, ItemStack.EMPTY);
						p.connection.teleport(cx + 20, cy + 1, cz + 10, 0f, 25f);
					});
					case 200 -> shot(mc, "11_floor_ground_view");
					case 205 -> onServer(mc, p -> {
						p.getAbilities().flying = true;
						p.onUpdateAbilities();
						p.connection.teleport(cx, cy + 110, cz + 70, 180f, 60f);
					});
					case 330 -> shot(mc, "12_floor_from_above");
					case 335 -> { LOG.info("SELFTEST DONE"); mc.stop(); }
					default -> {
					}
				}
			}
			default -> {
			}
		}
	}

	private void move(Minecraft mc, double x, double z) {
		onServer(mc, p -> p.connection.teleport(x, cy, z, p.getYRot(), 30f));
	}

	private void look(Minecraft mc, double x, double z, float pitch) {
		onServer(mc, p -> p.connection.teleport(x, cy, z, 0f, pitch));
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
