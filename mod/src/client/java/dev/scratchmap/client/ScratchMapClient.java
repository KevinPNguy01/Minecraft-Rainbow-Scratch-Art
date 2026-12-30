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
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.player.LocalPlayer;

public class ScratchMapClient implements ClientModInitializer {
	public static final KeyMapping.Category CATEGORY = KeyMapping.Category.register(ScratchMap.id("main"));
	static KeyMapping bigViewKey, styleKey;
	static boolean bigView;

	@Override
	public void onInitializeClient() {
		bigViewKey = KeyMappingHelper.registerKeyMapping(new KeyMapping("key.scratchmap.big_view", InputConstants.Type.KEYBOARD, InputConstants.KEY_M, CATEGORY));
		styleKey = KeyMappingHelper.registerKeyMapping(new KeyMapping("key.scratchmap.style", InputConstants.Type.KEYBOARD, InputConstants.KEY_N, CATEGORY));

		ClientPlayNetworking.registerGlobalReceiver(Net.Info.TYPE, (p, ctx) -> ClientCanvas.accept(p));
		ClientPlayNetworking.registerGlobalReceiver(Net.Pixels.TYPE, (p, ctx) -> ClientCanvas.accept(p));
		ClientPlayConnectionEvents.DISCONNECT.register((handler, mc) -> ClientCanvas.reset());

		ClientTickEvents.END_CLIENT_TICK.register(mc -> {
			while (bigViewKey.consumeClick()) bigView = !bigView;
			while (styleKey.consumeClick()) {
				ClientCanvas.Style st = ClientCanvas.cycleStyle();
				if (mc.player != null) mc.player.sendOverlayMessage(net.minecraft.network.chat.Component.literal("Scratch Map style: " + st.label));
			}
		});

		HudElementRegistry.attachElementAfter(VanillaHudElements.CHAT, ScratchMap.id("map"), ScratchMapClient::draw);
	}

	static boolean holding(LocalPlayer p) {
		return p.getMainHandItem().is(ScratchMap.SCRATCH_MAP) || p.getOffhandItem().is(ScratchMap.SCRATCH_MAP);
	}

	/** The optional big view (M). Holding the map shows it in your hands like a vanilla map. */
	private static void draw(GuiGraphicsExtractor g) {
		Minecraft mc = Minecraft.getInstance();
		if (mc.player == null || !bigView) return;
		ScratchMapRenderer.drawGui(g);
	}
}
