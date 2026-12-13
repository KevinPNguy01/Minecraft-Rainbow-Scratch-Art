package dev.scratchmap;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.ServerPlayConnectionEvents;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.CreativeModeTabs;
import net.minecraft.world.item.Item;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Scratch Map: one big, high-resolution map. While a player holds it, a thin pen scratches the map open
 * under their feet and shows the ground colour there; put it away and they move without drawing.
 */
public class ScratchMap implements ModInitializer {
	public static final String MOD_ID = "scratchmap";
	public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

	public static final Item SCRATCH_MAP;

	static {
		ResourceKey<Item> key = ResourceKey.create(Registries.ITEM, id("scratch_map"));
		SCRATCH_MAP = Registry.register(BuiltInRegistries.ITEM, key, new Item(new Item.Properties().stacksTo(1).setId(key)));
	}

	public static Identifier id(String path) {
		return Identifier.fromNamespaceAndPath(MOD_ID, path);
	}

	@Override
	public void onInitialize() {
		Net.register();
		CreativeModeTabEvents.modifyOutputEvent(CreativeModeTabs.TOOLS_AND_UTILITIES).register(out -> out.accept(SCRATCH_MAP));
		CommandRegistrationCallback.EVENT.register((dispatcher, ctx, sel) -> ScratchCommand.register(dispatcher));

		ServerLifecycleEvents.SERVER_STARTED.register(Canvas::load);
		ServerLifecycleEvents.AFTER_SAVE.register((server, flush, force) -> Canvas.save(server));
		ServerLifecycleEvents.SERVER_STOPPING.register(server -> {
			Canvas.save(server);
			Canvas.unload();
		});
		ServerTickEvents.END_SERVER_TICK.register(server -> {
			LayoutBuilder.tick(server);
			Canvas.tick(server);
		});
		ServerPlayConnectionEvents.JOIN.register((handler, sender, server) -> Canvas.sendAll(handler.player));
		LOGGER.info("Scratch Map loaded");
	}
}
