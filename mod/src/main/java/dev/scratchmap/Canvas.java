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

	final int x0, z0, width, height, scale, res;
	int pen;
	/** Block state id + 1 for scratched pixels, 0 for untouched ones. */
	final int[] pixels;
	private final Map<UUID, int[]> lastPixel = new HashMap<>();
	private final IntArrayList pending = new IntArrayList();
	boolean dirty;

	Canvas(int x0, int z0, int width, int height, int scale, int pen, int res) {
		this.res = res;
		this.x0 = x0;
		this.z0 = z0;
		this.width = width;
		this.height = height;
		this.scale = scale;
		this.pen = pen;
		this.pixels = new int[width * height];
	}

	/** Players whose pen is lifted (/scratchmap pen up): holding the map shows it but doesn't draw. */
	private static final java.util.Set<UUID> lifted = java.util.concurrent.ConcurrentHashMap.newKeySet();

	public static boolean isPenLifted(ServerPlayer p) {
		return lifted.contains(p.getUUID());
	}

	public static void setPenLifted(ServerPlayer p, boolean up) {
		if (up) lifted.add(p.getUUID());
		else lifted.remove(p.getUUID());
		penMoved(p); // a lifted pen forgets where it was, so putting it down starts a fresh line here
	}

	static boolean holding(ServerPlayer p) {
		return !p.isSpectator() && !lifted.contains(p.getUUID()) && (p.getMainHandItem().is(ScratchMap.SCRATCH_MAP) || p.getOffhandItem().is(ScratchMap.SCRATCH_MAP));
	}

	static void tick(MinecraftServer server) {
		Canvas c = current;
		if (c == null) return;
		for (ServerPlayer p : server.overworld().players()) {
			c.penMove(p);
		}
		if (!c.pending.isEmpty()) {
			c.flush(server);
		}
	}

	/**
	 * Moves this player's pen to where they are now: a line from the last spot if they are holding the map, else
	 * the pen lifts. Called every server tick and also for every movement and held-item packet (ServerPenMixin), so
	 * fast flying still traces the exact path instead of one chord per tick.
	 */
	public static void penMoved(ServerPlayer p) {
		Canvas c = current;
		if (c != null && p.level() == p.level().getServer().overworld()) {
			c.penMove(p);
		}
	}

	private void penMove(ServerPlayer p) {
		ServerLevel level = p.level();
		int cx = (int) Math.floor((p.getX() - x0) * res / scale);
		int cz = (int) Math.floor((p.getZ() - z0) * res / scale);
		if (!holding(p)) {
			lastPixel.remove(p.getUUID());
			return;
		}
		int[] last = lastPixel.get(p.getUUID());
		if (last == null) {
			stamp(level, cx, cz);
		} else if (last[0] != cx || last[1] != cz) {
			line(level, last[0], last[1], cx, cz);
		}
		lastPixel.put(p.getUUID(), new int[]{cx, cz});
	}

	/** Bresenham line of pen stamps, so fast movement still leaves an unbroken stroke. */
	private void line(ServerLevel level, int ax, int az, int bx, int bz) {
		int dx = Math.abs(bx - ax), dz = Math.abs(bz - az);
		if (dx > 64 * res || dz > 64 * res) { // teleported: don't draw a line across the map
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
		int wx = x0 + (int) Math.floor((px + 0.5) * scale / res), wz = z0 + (int) Math.floor((pz + 0.5) * scale / res);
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
		return new Net.Info(x0, z0, width, height, scale, pen, res);
	}

	/** Full state for one player: placement, then every scratched pixel. */
	static void sendAll(ServerPlayer p) {
		Canvas c = current;
		if (c == null) {
			ServerPlayNetworking.send(p, new Net.Info(0, 0, 0, 0, 1, 0, 1));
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

	/**
	 * Preview of a finished tracing: scratches every pixel on a line of the line art (guide.png), showing the
	 * floor block the layout put there. Only meaningful for a canvas made by /scratchmap setup.
	 */
	int traceLineArt(LayoutBuilder.Layout layout) throws IOException {
		java.awt.image.BufferedImage guide;
		try (InputStream in = LayoutBuilder.open("guide.png")) {
			guide = javax.imageio.ImageIO.read(in);
		}
		if (guide == null) throw new IOException("guide.png could not be read");
		// the line art at canvas size, then widened to the pen, as if each line had been walked with the map
		boolean[] line = new boolean[width * height];
		// sampled smoothly (bilinear), so the lines stay smooth when the canvas is finer than the line art
		int gw = guide.getWidth(), gh = guide.getHeight();
		int[] ga = new int[gw * gh];
		for (int gy = 0; gy < gh; gy++) for (int gx = 0; gx < gw; gx++) ga[gy * gw + gx] = guide.getRGB(gx, gy) >>> 24;
		for (int z = 0; z < height; z++) {
			double fy = Math.max(0, (z + 0.5) * gh / height - 0.5);
			int y0 = Math.min(gh - 1, (int) fy), y1 = Math.min(gh - 1, y0 + 1);
			double ty = fy - y0;
			for (int x = 0; x < width; x++) {
				double fx = Math.max(0, (x + 0.5) * gw / width - 0.5);
				int x0 = Math.min(gw - 1, (int) fx), x1 = Math.min(gw - 1, x0 + 1);
				double tx = fx - x0;
				double a = (ga[y0 * gw + x0] * (1 - tx) + ga[y0 * gw + x1] * tx) * (1 - ty)
						+ (ga[y1 * gw + x0] * (1 - tx) + ga[y1 * gw + x1] * tx) * ty;
				line[z * width + x] = a >= 90;
			}
		}
		int r = pen, r2 = r * r + r, count = 0;
		for (int z = 0; z < height; z++) {
			for (int x = 0; x < width; x++) {
				boolean hit = false;
				for (int dz = -r; dz <= r && !hit; dz++) {
					for (int dx = -r; dx <= r && !hit; dx++) {
						int nx = x + dx, nz = z + dz;
						hit = dx * dx + dz * dz <= r2 && nx >= 0 && nz >= 0 && nx < width && nz < height && line[nz * width + nx];
					}
				}
				if (!hit) continue;
				int lx = x * layout.width() / width, lz = z * layout.height() / height;
				BlockState state = layout.palette()[Byte.toUnsignedInt(layout.index()[lz * layout.width() + lx])];
				pixels[z * width + x] = Block.getId(state) + 1;
				count++;
			}
		}
		dirty = true;
		return count;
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
			if (in.readInt() != MAGIC) throw new IOException("not a scratch map file");
			int version = in.readInt();
			if (version != 1 && version != 2) throw new IOException("unknown scratch map version " + version);
			int x0 = in.readInt(), z0 = in.readInt(), w = in.readInt(), h = in.readInt(), scale = in.readInt(), pen = in.readInt();
			int res = version >= 2 ? in.readInt() : 1;
			Canvas c = new Canvas(x0, z0, w, h, scale, pen, res);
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
				out.writeInt(2);
				out.writeInt(c.x0); out.writeInt(c.z0); out.writeInt(c.width); out.writeInt(c.height);
				out.writeInt(c.scale); out.writeInt(c.pen); out.writeInt(c.res);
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
