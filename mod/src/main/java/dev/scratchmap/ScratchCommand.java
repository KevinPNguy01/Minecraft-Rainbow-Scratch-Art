package dev.scratchmap;

import com.mojang.brigadier.CommandDispatcher;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;

/**
 * /scratchmap setup [scale] [pen]   build the rainbow swirl floor around you and put a fresh canvas on it
 * /scratchmap here [scale] [pen]    a fresh canvas on the ground around you, no floor building
 * /scratchmap pen radius            pen radius in map pixels (0 = one pixel wide)
 * /scratchmap clear                 make the whole map black again
 * /scratchmap reveal                scratch everything (preview)
 * /scratchmap give                  a Scratch Map item
 * /scratchmap info / remove
 */
final class ScratchCommand {
	private ScratchCommand() {
	}

	static void register(CommandDispatcher<CommandSourceStack> d) {
		d.register(Commands.literal("scratchmap")
				.then(Commands.literal("setup")
						.executes(c -> setup(c, 1, 1, true))
						.then(Commands.argument("scale", IntegerArgumentType.integer(1, 16))
								.executes(c -> setup(c, IntegerArgumentType.getInteger(c, "scale"), 1, true))
								.then(Commands.argument("pen", IntegerArgumentType.integer(0, 16))
										.executes(c -> setup(c, IntegerArgumentType.getInteger(c, "scale"), IntegerArgumentType.getInteger(c, "pen"), true)))))
				.then(Commands.literal("here")
						.executes(c -> setup(c, 1, 1, false))
						.then(Commands.argument("scale", IntegerArgumentType.integer(1, 16))
								.executes(c -> setup(c, IntegerArgumentType.getInteger(c, "scale"), 1, false))
								.then(Commands.argument("pen", IntegerArgumentType.integer(0, 16))
										.executes(c -> setup(c, IntegerArgumentType.getInteger(c, "scale"), IntegerArgumentType.getInteger(c, "pen"), false)))))
				.then(Commands.literal("pen").then(Commands.argument("radius", IntegerArgumentType.integer(0, 16)).executes(ScratchCommand::pen)))
				.then(Commands.literal("clear").executes(ScratchCommand::clear))
				.then(Commands.literal("reveal").executes(ScratchCommand::reveal))
				.then(Commands.literal("give").executes(ScratchCommand::give))
				.then(Commands.literal("info").executes(ScratchCommand::info))
				.then(Commands.literal("remove").executes(ScratchCommand::remove)));
	}

	private static int setup(CommandContext<CommandSourceStack> ctx, int scale, int pen, boolean build) throws CommandSyntaxException {
		ServerPlayer player = ctx.getSource().getPlayerOrException();
		ServerLevel level = ctx.getSource().getServer().overworld();
		if (player.level() != level) {
			ctx.getSource().sendFailure(Component.literal("The scratch map only works in the Overworld."));
			return 0;
		}
		if (LayoutBuilder.busy()) {
			ctx.getSource().sendFailure(Component.literal("Still building the last floor."));
			return 0;
		}
		LayoutBuilder.Layout layout;
		try {
			layout = LayoutBuilder.readLayout();
		} catch (Exception e) {
			ctx.getSource().sendFailure(Component.literal("Could not read the layout: " + e.getMessage()));
			return 0;
		}
		int cx = player.getBlockX(), cz = player.getBlockZ();
		if (build) {
			int y = player.getBlockY() - 1;
			LayoutBuilder.start(level, player, layout, cx, cz, y, scale, pen);
			ctx.getSource().sendSuccess(() -> Component.literal("Building a " + layout.width() * scale + " x " + layout.height() * scale
					+ " block swirl floor around you. Stay nearby."), false);
		} else {
			int w = layout.width() * scale, h = layout.height() * scale;
			Canvas c = new Canvas(cx - w / 2, cz - h / 2, layout.width(), layout.height(), scale, pen);
			c.dirty = true;
			Canvas.current = c;
			Canvas.broadcastAll(ctx.getSource().getServer());
			ctx.getSource().sendSuccess(() -> Component.literal("New scratch map over " + w + " x " + h + " blocks around you."), false);
		}
		giveIfMissing(player);
		return 1;
	}

	private static Canvas need(CommandContext<CommandSourceStack> ctx) {
		if (Canvas.current == null) ctx.getSource().sendFailure(Component.literal("No scratch map yet: run /scratchmap setup"));
		return Canvas.current;
	}

	private static int pen(CommandContext<CommandSourceStack> ctx) {
		Canvas c = need(ctx);
		if (c == null) return 0;
		c.pen = IntegerArgumentType.getInteger(ctx, "radius");
		c.dirty = true;
		for (ServerPlayer p : ctx.getSource().getServer().getPlayerList().getPlayers()) {
			net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking.send(p, c.info());
		}
		Canvas.broadcastAll(ctx.getSource().getServer());
		ctx.getSource().sendSuccess(() -> Component.literal("Pen radius " + c.pen + " (" + (2 * c.pen + 1) + " pixels wide)"), false);
		return 1;
	}

	private static int clear(CommandContext<CommandSourceStack> ctx) {
		Canvas c = need(ctx);
		if (c == null) return 0;
		java.util.Arrays.fill(c.pixels, 0);
		c.dirty = true;
		Canvas.broadcastAll(ctx.getSource().getServer());
		ctx.getSource().sendSuccess(() -> Component.literal("Scratch map cleared."), false);
		return 1;
	}

	private static int reveal(CommandContext<CommandSourceStack> ctx) {
		Canvas c = need(ctx);
		if (c == null) return 0;
		c.revealAll(ctx.getSource().getServer().overworld());
		Canvas.broadcastAll(ctx.getSource().getServer());
		ctx.getSource().sendSuccess(() -> Component.literal("Revealed every loaded part of the map."), false);
		return 1;
	}

	private static int give(CommandContext<CommandSourceStack> ctx) throws CommandSyntaxException {
		ServerPlayer p = ctx.getSource().getPlayerOrException();
		p.getInventory().add(new ItemStack(ScratchMap.SCRATCH_MAP));
		return 1;
	}

	private static void giveIfMissing(ServerPlayer p) {
		if (!p.getInventory().contains(new ItemStack(ScratchMap.SCRATCH_MAP))) p.getInventory().add(new ItemStack(ScratchMap.SCRATCH_MAP));
	}

	private static int info(CommandContext<CommandSourceStack> ctx) {
		Canvas c = need(ctx);
		if (c == null) return 0;
		int done = 0;
		for (int v : c.pixels) if (v != 0) done++;
		int d = done;
		ctx.getSource().sendSuccess(() -> Component.literal("Scratch map " + c.width + " x " + c.height + " px, " + c.scale
				+ " block(s) per pixel, from (" + c.x0 + ", " + c.z0 + ") to (" + (c.x0 + c.width * c.scale) + ", " + (c.z0 + c.height * c.scale)
				+ "), pen " + c.pen + ", " + d + " px scratched"), false);
		return 1;
	}

	private static int remove(CommandContext<CommandSourceStack> ctx) {
		Canvas.current = null;
		Canvas.broadcastAll(ctx.getSource().getServer());
		ctx.getSource().sendSuccess(() -> Component.literal("Scratch map removed."), false);
		return 1;
	}
}
