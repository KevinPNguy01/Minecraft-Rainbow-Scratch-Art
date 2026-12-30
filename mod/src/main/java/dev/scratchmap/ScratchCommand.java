package dev.scratchmap;

import com.mojang.brigadier.CommandDispatcher;
import net.minecraft.commands.arguments.IntegerArgument;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;

/**
 * /scratchmap setup [scale] [pen] [res]  build the rainbow swirl floor around you and put a fresh canvas on it
 * /scratchmap here [scale] [pen] [res]   a fresh canvas on the ground around you, no floor building
 * /scratchmap pen radius            pen radius in map pixels (0 = one pixel wide)
 * /scratchmap pen up|down          lift your pen to move without drawing while holding the map, or put it back down
 * /scratchmap clear                 make the whole map empty again
 * /scratchmap reveal                scratch everything (preview)
 * /scratchmap trace                 fill in the line art as if traced (preview)
 * /scratchmap give                  a Scratch Map item
 * /scratchmap info / remove
 */
final class ScratchCommand {
	private ScratchCommand() {
	}

	static void register(CommandDispatcher<CommandSourceStack> d) {
		d.register(Commands.literal("scratchmap")
				.then(setupArgs("setup", true))
				.then(setupArgs("here", false))
				.then(Commands.literal("pen").then(Commands.argument("radius", IntegerArgument.integer(0, 16)).executes(ScratchCommand::pen))
						.then(Commands.literal("up").executes(c -> lift(c, true)))
						.then(Commands.literal("down").executes(c -> lift(c, false))))
				.then(Commands.literal("clear").executes(ScratchCommand::clear))
				.then(Commands.literal("reveal").executes(ScratchCommand::reveal))
				.then(Commands.literal("trace").executes(ScratchCommand::trace))
				.then(Commands.literal("give").executes(ScratchCommand::give))
				.then(Commands.literal("info").executes(ScratchCommand::info))
				.then(Commands.literal("remove").executes(ScratchCommand::remove)));
	}

	/** [scale] [pen] [res]: blocks per step (1-16), pen radius in pixels, map pixels per step (1-4). */
	private static com.mojang.brigadier.builder.LiteralArgumentBuilder<CommandSourceStack> setupArgs(String name, boolean build) {
		return Commands.literal(name)
				.executes(c -> setup(c, 1, 1, DEFAULT_RES, build))
				.then(Commands.argument("scale", IntegerArgument.integer(1, 16))
						.executes(c -> setup(c, IntegerArgument.getInteger(c, "scale"), 1, DEFAULT_RES, build))
						.then(Commands.argument("pen", IntegerArgument.integer(0, 16))
								.executes(c -> setup(c, IntegerArgument.getInteger(c, "scale"), IntegerArgument.getInteger(c, "pen"), DEFAULT_RES, build))
								.then(Commands.argument("res", IntegerArgument.integer(1, 4))
										.executes(c -> setup(c, IntegerArgument.getInteger(c, "scale"), IntegerArgument.getInteger(c, "pen"),
												IntegerArgument.getInteger(c, "res"), build)))));
	}

	static final int DEFAULT_RES = 2;

	private static int setup(CommandContext<CommandSourceStack> ctx, int scale, int pen, int res, boolean build) throws CommandSyntaxException {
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
			LayoutBuilder.start(level, player, layout, cx, cz, y, scale, pen, res);
			ctx.getSource().sendSuccess(() -> Component.literal("Building a " + layout.width() * scale + " x " + layout.height() * scale
					+ " block swirl floor around you. Stay nearby."), false);
		} else {
			int w = layout.width() * scale, h = layout.height() * scale;
			Canvas c = new Canvas(cx - w / 2, cz - h / 2, layout.width() * res, layout.height() * res, scale, pen, res);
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

	private static int lift(CommandContext<CommandSourceStack> ctx, boolean up) throws CommandSyntaxException {
		ServerPlayer p = ctx.getSource().getPlayerOrException();
		Canvas.setPenLifted(p, up);
		ctx.getSource().sendSuccess(() -> Component.literal(up ? "Pen up: holding the map won't draw." : "Pen down."), false);
		return 1;
	}

	private static int pen(CommandContext<CommandSourceStack> ctx) {
		Canvas c = need(ctx);
		if (c == null) return 0;
		c.pen = IntegerArgument.getInteger(ctx, "radius");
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

	private static int trace(CommandContext<CommandSourceStack> ctx) {
		Canvas c = need(ctx);
		if (c == null) return 0;
		try {
			int n = c.traceLineArt(LayoutBuilder.readLayout());
			Canvas.broadcastAll(ctx.getSource().getServer());
			ctx.getSource().sendSuccess(() -> Component.literal("Traced the line art (" + n + " pixels)."), false);
			return 1;
		} catch (java.io.IOException e) {
			ctx.getSource().sendFailure(Component.literal("Could not trace: " + e.getMessage()));
			return 0;
		}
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
		int bw = c.width * c.scale / c.res, bh = c.height * c.scale / c.res;
		ctx.getSource().sendSuccess(() -> Component.literal("Scratch map " + c.width + " x " + c.height + " px over " + bw + " x " + bh
				+ " blocks (" + c.res + " px per " + c.scale + " block(s)), from (" + c.x0 + ", " + c.z0 + ") to (" + (c.x0 + bw) + ", " + (c.z0 + bh)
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
