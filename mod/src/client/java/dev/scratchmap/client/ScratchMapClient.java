package dev.scratchmap.client;

import com.mojang.blaze3d.platform.InputConstants;
import dev.scratchmap.Net;
import dev.scratchmap.ScratchMap;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.keymapping.v1.KeyMappingHelper;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayConnectionEvents;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.hud.VanillaHudElements;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.network.chat.Component;

public class ScratchMapClient implements ClientModInitializer {
	public static final KeyMapping.Category CATEGORY = KeyMapping.Category.register(ScratchMap.id("main"));
	static KeyMapping bigViewKey, guideKey;
	static boolean bigView;

	@Override
	public void onInitializeClient() {
		bigViewKey = KeyMappingHelper.registerKeyMapping(new KeyMapping("key.scratchmap.big_view", InputConstants.Type.KEYBOARD, InputConstants.KEY_M, CATEGORY));
		guideKey = KeyMappingHelper.registerKeyMapping(new KeyMapping("key.scratchmap.guide", InputConstants.Type.KEYBOARD, InputConstants.KEY_G, CATEGORY));

		ClientPlayNetworking.registerGlobalReceiver(Net.Info.TYPE, (p, ctx) -> ClientCanvas.accept(p));
		ClientPlayNetworking.registerGlobalReceiver(Net.Pixels.TYPE, (p, ctx) -> ClientCanvas.accept(p));
		ClientPlayConnectionEvents.DISCONNECT.register((handler, mc) -> ClientCanvas.reset());

		ClientTickEvents.END_CLIENT_TICK.register(mc -> {
			while (bigViewKey.consumeClick()) bigView = !bigView;
			while (guideKey.consumeClick()) {
				ClientCanvas.toggleGuide();
				if (mc.player != null) mc.player.sendOverlayMessage(Component.literal(ClientCanvas.guide ? "Tracing guide on" : "Tracing guide off"));
			}
		});

		HudElementRegistry.attachElementAfter(VanillaHudElements.CHAT, ScratchMap.id("map"), ScratchMapClient::draw);
	}

	static boolean holding(LocalPlayer p) {
		return p.getMainHandItem().is(ScratchMap.SCRATCH_MAP) || p.getOffhandItem().is(ScratchMap.SCRATCH_MAP);
	}

	private static void draw(GuiGraphicsExtractor g, DeltaTracker delta) {
		Minecraft mc = Minecraft.getInstance();
		LocalPlayer player = mc.player;
		if (player == null || mc.options.hideGui) return;
		boolean held = holding(player);
		if (!held && !bigView) return;
		if (!ClientCanvas.prepare()) return;
		Net.Info info = ClientCanvas.info;

		int sw = g.guiWidth(), sh = g.guiHeight();
		float aspect = info.width() / (float) info.height();
		int w, h, x0, y0;
		if (bigView) {
			w = Math.round(Math.min(sw * 0.94f, sh * 0.86f * aspect));
			h = Math.round(w / aspect);
			x0 = (sw - w) / 2;
			y0 = (sh - h) / 2;
		} else {
			w = Math.round(Math.min(sw * 0.42f, sh * 0.42f * aspect));
			h = Math.round(w / aspect);
			x0 = sw - w - 6;
			y0 = 6;
		}
		// frame, the canvas, then the player's position
		g.fill(x0 - 3, y0 - 3, x0 + w + 3, y0 + h + 3, 0xFF6B4F2A);
		g.fill(x0 - 2, y0 - 2, x0 + w + 2, y0 + h + 2, 0xFFD9C8A0);
		g.blit(ClientCanvas.TEXTURE, x0, y0, x0 + w, y0 + h, 0f, 1f, 0f, 1f);

		double px = (player.getX() - info.x0()) / info.scale() / info.width();
		double pz = (player.getZ() - info.z0()) / info.scale() / info.height();
		if (px >= 0 && px <= 1 && pz >= 0 && pz <= 1) {
			int mx = x0 + (int) Math.round(px * w), my = y0 + (int) Math.round(pz * h);
			int col = held ? 0xFFFF3030 : 0xFFFFFFFF;
			g.fill(mx - 2, my - 2, mx + 3, my + 3, 0xFF000000);
			g.fill(mx - 1, my - 1, mx + 2, my + 2, col);
		}
		String label = held ? "drawing" : "not drawing (hold the map to draw)";
		g.text(mc.font, Component.literal(label), x0, y0 + h + 5, 0xFFFFFFFF, true);
	}
}
