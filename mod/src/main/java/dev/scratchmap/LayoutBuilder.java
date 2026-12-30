package dev.scratchmap;

import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import com.google.gson.JsonArray;
import com.google.gson.JsonParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;

/**
 * Lays the rainbow swirl floor (data/scratchmap/layout: a palette of blocks and one palette index per pixel)
 * into the world, a few chunks per tick, then puts the canvas on top of it.
 */
public final class LayoutBuilder {
	private static final int CHUNKS_PER_TICK = 6;
	private static final int FLAGS = Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE;

	/** A layout read from the mod's resources. */
	public record Layout(int width, int height, BlockState[] palette, byte[] index) {
		BlockState at(int px, int pz) {
			return palette[index[pz * width + px] & 0xFF];
		}
	}

	private static Job job;

	private record Job(ServerLevel level, ServerPlayer owner, Layout layout, int x0, int z0, int y, int scale, int pen,
			int res, int cx0, int cz0, int cx1, int cz1, int[] next) {
	}

	private LayoutBuilder() {
	}

	public static Layout readLayout() throws IOException {
		BlockState[] palette;
		try (InputStream in = open("palette.json")) {
			JsonArray arr = JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonArray();
			palette = new BlockState[arr.size()];
			for (int i = 0; i < arr.size(); i++) {
				Identifier id = Identifier.parse(arr.get(i).getAsString());
				Block block = BuiltInRegistries.BLOCK.getValue(id);
				if (block == null || block == Blocks.AIR) {
					ScratchMap.LOGGER.warn("Unknown palette block {}, using smooth stone", id);
					block = Blocks.SMOOTH_STONE;
				}
				palette[i] = block.defaultBlockState();
			}
		}
		try (InputStream in = open("layout.bin"); DataInputStream data = new DataInputStream(in)) {
			int w = Short.toUnsignedInt(Short.reverseBytes(data.readShort()));
			int h = Short.toUnsignedInt(Short.reverseBytes(data.readShort()));
			byte[] idx = data.readNBytes(w * h);
			if (idx.length != w * h) throw new IOException("layout.bin is short");
			return new Layout(w, h, palette, idx);
		}
	}

	static InputStream open(String name) throws IOException {
		InputStream in = LayoutBuilder.class.getResourceAsStream("/data/scratchmap/layout/" + name);
		if (in == null) throw new IOException("missing layout resource " + name);
		return in;
	}

	static boolean busy() {
		return job != null;
	}

	/** Start building the floor centred on (cx, cz) with its top at y. */
	static void start(ServerLevel level, ServerPlayer owner, Layout layout, int cx, int cz, int y, int scale, int pen, int res) {
		int w = layout.width() * scale, h = layout.height() * scale;
		int x0 = cx - w / 2, z0 = cz - h / 2;
		job = new Job(level, owner, layout, x0, z0, y, scale, pen, res,
				Math.floorDiv(x0, 16), Math.floorDiv(z0, 16), Math.floorDiv(x0 + w - 1, 16), Math.floorDiv(z0 + h - 1, 16),
				new int[]{Math.floorDiv(x0, 16), Math.floorDiv(z0, 16), 0});
		Canvas.current = null;
		Canvas.broadcastAll(level.getServer());
	}

	static void tick(MinecraftServer server) {
		Job j = job;
		if (j == null) return;
		int total = (j.cx1 - j.cx0 + 1) * (j.cz1 - j.cz0 + 1);
		for (int n = 0; n < CHUNKS_PER_TICK && job != null; n++) {
			buildChunk(j, j.next[0], j.next[1]);
			j.next[2]++;
			if (++j.next[0] > j.cx1) {
				j.next[0] = j.cx0;
				if (++j.next[1] > j.cz1) {
					finish(server, j);
					return;
				}
			}
		}
		if (j.next[2] % 60 == 0 && j.owner != null) {
			j.owner.sendSystemMessage(Component.literal("Building the swirl floor: " + (100 * j.next[2] / total) + "%"), true);
		}
	}

	private static void buildChunk(Job j, int cx, int cz) {
		int w = j.layout.width() * j.scale, h = j.layout.height() * j.scale;
		BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
		BlockState support = Blocks.SMOOTH_STONE.defaultBlockState();
		BlockState air = Blocks.AIR.defaultBlockState();
		for (int x = cx * 16; x < cx * 16 + 16; x++) {
			if (x < j.x0 || x >= j.x0 + w) continue;
			for (int z = cz * 16; z < cz * 16 + 16; z++) {
				if (z < j.z0 || z >= j.z0 + h) continue;
				int px = (x - j.x0) / j.scale, pz = (z - j.z0) / j.scale;
				j.level.setBlock(pos.set(x, j.y - 1, z), support, FLAGS);
				j.level.setBlock(pos.set(x, j.y, z), j.layout.at(px, pz), FLAGS);
				for (int dy = 1; dy <= 4; dy++) {
					pos.set(x, j.y + dy, z);
					if (!j.level.getBlockState(pos).isAir()) j.level.setBlock(pos, air, FLAGS);
				}
			}
		}
	}

	private static void finish(MinecraftServer server, Job j) {
		job = null;
		Canvas c = new Canvas(j.x0, j.z0, j.layout.width() * j.res, j.layout.height() * j.res, j.scale, j.pen, j.res);
		c.dirty = true;
		Canvas.current = c;
		Canvas.broadcastAll(server);
		if (j.owner != null) {
			j.owner.sendSystemMessage(Component.literal("Swirl floor done: " + j.layout.width() * j.scale + " x " + j.layout.height() * j.scale
					+ " blocks from (" + c.x0 + ", " + c.z0 + "), map " + c.width + " x " + c.height
					+ " pixels. Hold the Scratch Map and walk to draw."), false);
		}
		ScratchMap.LOGGER.info("Built swirl floor {}x{} px at {}, {}, y {}", c.width, c.height, c.x0, c.z0, j.y);
	}

	static List<String> describe() {
		List<String> out = new ArrayList<>();
		Job j = job;
		if (j != null) out.add("building at " + j.x0 + ", " + j.z0);
		return out;
	}
}
