package dev.scratchmap;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;
import it.unimi.dsi.fastutil.ints.IntArrayList;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.core.BlockPos;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.storage.LevelResource;

/**
 * The one scratch canvas of a world (in the overworld). Each pixel covers scale x scale blocks starting at
 * (x0, z0); a pixel stays black until a player holding the Scratch Map passes over it, and then shows the
 * block on top of the ground there. Saved to {@code <world>/data/scratchmap.bin}.
 */
public final class Canvas {
	private static final int MAGIC = 0x5343524D; // "SCRM"
	private static final int MAX_PAIRS_PER_PACKET = 16384;

	static Canvas current;

	final int x0, z0, width, height, scale;
	int pen;
	/** Block state id + 1 for scratched pixels, 0 for untouched ones. */
	final int[] pixels;
	private final Map<UUID, int[]> lastPixel = new HashMap<>();
	private final IntArrayList pending = new IntArrayList();
	boolean dirty;

	Canvas(int x0, int z0, int width, int height, int scale, int pen) {
		this.x0 = x0;
		this.z0 = z0;
		this.width = width;
		this.height = height;
		this.scale = scale;
		this.pen = pen;
		this.pixels = new int[width * height];
	}

	static boolean holding(ServerPlayer p) {
		return !p.isSpectator() && (p.getMainHandItem().is(ScratchMap.SCRATCH_MAP) || p.getOffhandItem().is(ScratchMap.SCRATCH_MAP));
	}

	static void tick(MinecraftServer server) {
		Canvas c = current;
		if (c == null) return;
		ServerLevel level = server.overworld();
		for (ServerPlayer p : level.players()) {
			int cx = (int) Math.floor((p.getX() - c.x0) / c.scale);
			int cz = (int) Math.floor((p.getZ() - c.z0) / c.scale);
			if (!holding(p)) {
				c.lastPixel.remove(p.getUUID());
				continue;
			}
			int[] last = c.lastPixel.get(p.getUUID());
			if (last == null) {
				c.stamp(level, cx, cz);
			} else {
				c.line(level, last[0], last[1], cx, cz);
			}
			c.lastPixel.put(p.getUUID(), new int[]{cx, cz});
		}
		if (!c.pending.isEmpty()) {
			c.flush(server);
		}
	}

	/** Bresenham line of pen stamps, so fast movement still leaves an unbroken stroke. */
	private void line(ServerLevel level, int ax, int az, int bx, int bz) {
		int dx = Math.abs(bx - ax), dz = Math.abs(bz - az);
		if (dx > 64 || dz > 64) { // teleported: don't draw a line across the map
			stamp(level, bx, bz);
			return;
		}
		int sx = ax < bx ? 1 : -1, sz = az < bz ? 1 : -1, err = dx - dz;
		int x = ax, z = az;
		while (true) {
			stamp(level, x, z);
			if (x == bx && z == bz) break;
			int e2 = 2 * err;
			if (e2 > -dz) { err -= dz; x += sx; }
			if (e2 < dx) { err += dx; z += sz; }
		}
	}

	private void stamp(ServerLevel level, int cx, int cz) {
		int r = pen;
		int r2 = r * r + r; // rounder small discs than r*r
		for (int dz = -r; dz <= r; dz++) {
			for (int dx = -r; dx <= r; dx++) {
				if (dx * dx + dz * dz > r2) continue;
				int x = cx + dx, z = cz + dz;
				if (x < 0 || z < 0 || x >= width || z >= height) continue;
				int i = z * width + x;
				if (pixels[i] != 0) continue;
				int v = sample(level, x, z);
				if (v == 0) continue;
				pixels[i] = v;
				pending.add(i);
				pending.add(v);
				dirty = true;
			}
		}
	}

	/** The block on top of the ground at the middle of a pixel, as state id + 1; 0 if it can't be read yet. */
	int sample(ServerLevel level, int px, int pz) {
		int wx = x0 + px * scale + scale / 2, wz = z0 + pz * scale + scale / 2;
		if (!level.hasChunk(wx >> 4, wz >> 4)) return 0;
		int y = level.getHeight(Heightmap.Types.WORLD_SURFACE, wx, wz) - 1;
		if (y < level.getMinY()) return 0;
		BlockState state = level.getBlockState(new BlockPos(wx, y, wz));
		if (state.isAir()) return 0;
		return Block.getId(state) + 1;
	}

	private void flush(MinecraftServer server) {
		int[] all = pending.toIntArray();
		pending.clear();
		for (ServerPlayer p : server.getPlayerList().getPlayers()) {
			sendPairs(p, all);
		}
	}

	private static void sendPairs(ServerPlayer p, int[] pairs) {
		for (int off = 0; off < pairs.length; off += MAX_PAIRS_PER_PACKET * 2) {
			int len = Math.min(MAX_PAIRS_PER_PACKET * 2, pairs.length - off);
			int[] part = new int[len];
			System.arraycopy(pairs, off, part, 0, len);
			ServerPlayNetworking.send(p, new Net.Pixels(part));
		}
	}

	Net.Info info() {
		return new Net.Info(x0, z0, width, height, scale, pen);
	}

	/** Full state for one player: placement, then every scratched pixel. */
	static void sendAll(ServerPlayer p) {
		Canvas c = current;
		if (c == null) {
			ServerPlayNetworking.send(p, new Net.Info(0, 0, 0, 0, 1, 0));
			return;
		}
		ServerPlayNetworking.send(p, c.info());
		IntArrayList pairs = new IntArrayList();
		for (int i = 0; i < c.pixels.length; i++) {
			if (c.pixels[i] != 0) {
				pairs.add(i);
				pairs.add(c.pixels[i]);
			}
		}
		if (!pairs.isEmpty()) sendPairs(p, pairs.toIntArray());
	}

	static void broadcastAll(MinecraftServer server) {
		for (ServerPlayer p : server.getPlayerList().getPlayers()) sendAll(p);
	}

	/** Scratch every pixel (for previews and testing). */
	void revealAll(ServerLevel level) {
		for (int z = 0; z < height; z++) {
			for (int x = 0; x < width; x++) {
				int i = z * width + x;
				if (pixels[i] == 0) {
					int v = sample(level, x, z);
					if (v != 0) {
						pixels[i] = v;
						dirty = true;
					}
				}
			}
		}
	}

	// ---- persistence

	private static Path file(MinecraftServer server) {
		return server.getWorldPath(LevelResource.ROOT).resolve("data").resolve("scratchmap.bin");
	}

	static void load(MinecraftServer server) {
		current = null;
		Path f = file(server);
		if (!Files.exists(f)) return;
		try (InputStream raw = Files.newInputStream(f); DataInputStream in = new DataInputStream(new GZIPInputStream(raw))) {
			if (in.readInt() != MAGIC || in.readInt() != 1) throw new IOException("not a scratch map file");
			Canvas c = new Canvas(in.readInt(), in.readInt(), in.readInt(), in.readInt(), in.readInt(), in.readInt());
			for (int i = 0; i < c.pixels.length; i++) c.pixels[i] = in.readInt();
			current = c;
			ScratchMap.LOGGER.info("Loaded scratch map {}x{} at {}, {}", c.width, c.height, c.x0, c.z0);
		} catch (IOException e) {
			ScratchMap.LOGGER.error("Could not read {}", f, e);
		}
	}

	static void save(MinecraftServer server) {
		Canvas c = current;
		Path f = file(server);
		try {
			if (c == null) {
				Files.deleteIfExists(f);
				return;
			}
			if (!c.dirty && Files.exists(f)) return;
			Files.createDirectories(f.getParent());
			Path tmp = f.resolveSibling("scratchmap.bin.tmp");
			try (OutputStream raw = Files.newOutputStream(tmp); DataOutputStream out = new DataOutputStream(new GZIPOutputStream(raw))) {
				out.writeInt(MAGIC);
				out.writeInt(1);
				out.writeInt(c.x0); out.writeInt(c.z0); out.writeInt(c.width); out.writeInt(c.height);
				out.writeInt(c.scale); out.writeInt(c.pen);
				for (int v : c.pixels) out.writeInt(v);
			}
			Files.move(tmp, f, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
			c.dirty = false;
		} catch (IOException e) {
			ScratchMap.LOGGER.error("Could not save {}", f, e);
		}
	}

	static void unload() {
		current = null;
	}
}
