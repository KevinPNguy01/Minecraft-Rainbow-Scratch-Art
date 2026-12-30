package dev.scratchmap.client;

import com.mojang.blaze3d.platform.NativeImage;
import com.mojang.blaze3d.systems.RenderSystem;
import dev.scratchmap.Net;
import dev.scratchmap.ScratchMap;
import net.minecraft.client.Minecraft;
import com.mojang.renderpearl.api.GpuFormat;
import com.mojang.renderpearl.api.commands.CommandEncoder;
import com.mojang.renderpearl.api.device.GpuDevice;
import com.mojang.renderpearl.api.textures.AddressMode;
import com.mojang.renderpearl.api.textures.FilterMode;
import com.mojang.renderpearl.api.textures.GpuSampler;
import com.mojang.renderpearl.api.textures.GpuTexture;
import com.mojang.renderpearl.api.textures.GpuTextureView;
import net.minecraft.client.renderer.texture.ExternalTextureProvider;
import net.minecraft.client.renderer.texture.TextureResources;
import net.minecraft.resources.Identifier;
import net.minecraft.world.level.block.Block;

/** This client's copy of the canvas, kept in a mipmapped texture. */
final class ClientCanvas {
	static final Identifier TEXTURE = ScratchMap.id("canvas");

	/** How the map is coloured. A client-side preference, cycled with N. */
	enum Style {
		PAPER("empty map paper"), BLACK("black background"), DARK("empty map paper, darker colours"), BLACK_MAP("black map");

		final String label;

		Style(String label) {
			this.label = label;
		}
	}

	/** Darker colours: about vanilla's darkest map shade (180/255). */
	private static final float DARK_SHADE = 0.70f;
	private static final int BLACK_COAT = 0xFF0E0E10;

	static Style style = Style.PAPER;
	static Net.Info info;
	static int[] pixels = new int[0];

	/** The picture and its mip levels (level k is 2^k times smaller). Fully opaque, so mip averaging is safe. */
	private static NativeImage[] levels;
	private static TextureResources texture;
	private static GpuSampler sampler;
	private static boolean fullRedraw;
	private static int[] changed = new int[0];
	private static int changedCount;
	/** Pixels changed since the last upload, as a rectangle on level 0 (x1, y1 exclusive). */
	private static int rx0 = Integer.MAX_VALUE, ry0 = Integer.MAX_VALUE, rx1, ry1;

	private ClientCanvas() {
	}

	static boolean present() {
		return info != null && info.width() > 0;
	}

	static void accept(Net.Info i) {
		info = i;
		pixels = new int[Math.max(0, i.width() * i.height())];
		changedCount = 0;
		fullRedraw = true;
	}

	static void accept(Net.Pixels p) {
		if (!present()) return;
		int[] pairs = p.pairs();
		for (int k = 0; k + 1 < pairs.length; k += 2) {
			int idx = pairs[k];
			if (idx < 0 || idx >= pixels.length) continue;
			pixels[idx] = pairs[k + 1];
			if (changedCount == changed.length) changed = java.util.Arrays.copyOf(changed, Math.max(1024, changed.length * 2));
			changed[changedCount++] = idx;
		}
	}

	static void reset() {
		info = null;
		pixels = new int[0];
		fullRedraw = true;
	}

	static void setStyle(Style s) {
		if (style != s) {
			style = s;
			fullRedraw = true;
		}
	}

	static Style cycleStyle() {
		setStyle(Style.values()[(style.ordinal() + 1) % Style.values().length]);
		return style;
	}

	/**
	 * Bring the texture up to date. Call on the render thread before drawing.
	 * The texture is mipmapped: held in the hand, the map is shown several times smaller than its pixel size,
	 * and without mip levels its thin lines would flicker and break up.
	 */
	static boolean prepare() {
		if (!present()) return false;
		int w = info.width(), h = info.height();
		if (levels == null || levels[0].getWidth() != w || levels[0].getHeight() != h) {
			release();
			int n = 1;
			while ((w >> n) >= 1 && (h >> n) >= 1) n++;
			levels = new NativeImage[n];
			for (int k = 0; k < n; k++) levels[k] = new NativeImage(Math.max(1, w >> k), Math.max(1, h >> k), false);
			GpuDevice device = RenderSystem.getDevice();
			GpuTexture tex = device.createTexture(() -> "scratchmap canvas", 5, GpuFormat.RGBA8_UNORM, w, h, 1, n);
			GpuTextureView view = device.createTextureView(tex);
			// smooth when shrunk (trilinear + anisotropic, so it stays sharp when the map is tilted away from you),
			// crisp pixels when enlarged
			var deviceInfo = device.getDeviceInfo();
			int aniso = deviceInfo.hintsAndWorkarounds().anisotropyHasKnownIssues() ? 1 : Math.max(1, Math.min(16, deviceInfo.limits().maxAnisotropy()));
			sampler = device.createSampler(AddressMode.CLAMP_TO_EDGE, AddressMode.CLAMP_TO_EDGE, FilterMode.LINEAR, FilterMode.NEAREST,
					aniso, java.util.OptionalDouble.empty());
			ScratchMap.LOGGER.info("Scratch map texture {}x{}, {} mip levels, {}x anisotropic", w, h, n, aniso);
			texture = new TextureResources(tex, view, sampler);
			Minecraft.getInstance().getTextureManager().registerProvider(TEXTURE, new ExternalTextureProvider(texture));
			fullRedraw = true;
		}
		int paper = ScratchMapRenderer.paperFill();
		if (paper != paperSeen) {
			paperSeen = paper;
			fullRedraw = true;
		}
		if (fullRedraw) {
			for (int i = 0; i < pixels.length; i++) paint(i);
			fullRedraw = false;
			changedCount = 0;
			rx0 = 0; ry0 = 0; rx1 = w; ry1 = h;
		} else if (changedCount > 0) {
			for (int k = 0; k < changedCount; k++) {
				int i = changed[k];
				paint(i);
				int x = i % w, y = i / w;
				rx0 = Math.min(rx0, x); ry0 = Math.min(ry0, y); rx1 = Math.max(rx1, x + 1); ry1 = Math.max(ry1, y + 1);
			}
			changedCount = 0;
		}
		if (rx1 > rx0 && ry1 > ry0) {
			upload();
			rx0 = Integer.MAX_VALUE; ry0 = Integer.MAX_VALUE; rx1 = 0; ry1 = 0;
		}
		return true;
	}

	private static int paperSeen;

	/** Rebuild the mip levels inside the changed rectangle and upload just that part of every level. */
	private static void upload() {
		CommandEncoder enc = RenderSystem.getDevice().createCommandEncoder();
		int x0 = rx0, y0 = ry0, x1 = rx1, y1 = ry1;
		for (int k = 0; k < levels.length; k++) {
			NativeImage img = levels[k];
			if (k > 0) {
				NativeImage up = levels[k - 1];
				x0 >>= 1; y0 >>= 1; x1 = (x1 + 1) >> 1; y1 = (y1 + 1) >> 1;
				x1 = Math.min(x1, img.getWidth()); y1 = Math.min(y1, img.getHeight());
				for (int y = y0; y < y1; y++) {
					for (int x = x0; x < x1; x++) img.setPixel(x, y, average(up, x * 2, y * 2));
				}
			}
			if (x0 == 0 && y0 == 0 && x1 == img.getWidth() && y1 == img.getHeight()) {
				img.writeToGpuTexture(enc, texture.texture(), k, 0, 0, 0);
			} else if (x1 > x0 && y1 > y0) {
				try (NativeImage part = new NativeImage(x1 - x0, y1 - y0, false)) {
					for (int y = y0; y < y1; y++) {
						for (int x = x0; x < x1; x++) part.setPixel(x - x0, y - y0, img.getPixel(x, y));
					}
					part.writeToGpuTexture(enc, texture.texture(), k, 0, x0, y0);
				}
			}
		}
	}

	/** Box filter of the 2x2 block at (x, y) on the level above (clamped at the edges). */
	private static int average(NativeImage up, int x, int y) {
		int xb = Math.min(x + 1, up.getWidth() - 1), yb = Math.min(y + 1, up.getHeight() - 1);
		int c0 = up.getPixel(x, y), c1 = up.getPixel(xb, y), c2 = up.getPixel(x, yb), c3 = up.getPixel(xb, yb);
		int out = 0;
		for (int sh = 0; sh < 32; sh += 8) {
			int sum = ((c0 >>> sh) & 255) + ((c1 >>> sh) & 255) + ((c2 >>> sh) & 255) + ((c3 >>> sh) & 255);
			out |= ((sum + 2) >> 2) << sh;
		}
		return out;
	}

	private static void paint(int i) {
		int w = info.width();
		int v = pixels[i];
		int argb;
		if (v == 0) {
			// unexplored: the empty map paper's colour (it is one flat colour inside), a black coat, or the black map's paper
			argb = switch (style) {
				case BLACK -> BLACK_COAT;
				case BLACK_MAP -> 0xFF000000 | ScratchMapRenderer.BLACK_MAP_FILL;
				default -> paperSeen;
			};
		} else {
			int rgb = BlockColorSampler.colorOf(Block.stateById(v - 1));
			if (style == Style.DARK) {
				rgb = (Math.round(((rgb >> 16) & 255) * DARK_SHADE) << 16) | (Math.round(((rgb >> 8) & 255) * DARK_SHADE) << 8)
						| Math.round((rgb & 255) * DARK_SHADE);
			}
			argb = 0xFF000000 | rgb;
		}
		levels[0].setPixel(i % w, i / w, argb);
	}

	static void release() {
		if (texture != null) {
			Minecraft.getInstance().getTextureManager().release(TEXTURE);
			texture = null;
		}
		if (sampler != null) {
			sampler.close();
			sampler = null;
		}
		if (levels != null) {
			for (NativeImage img : levels) img.close();
			levels = null;
		}
	}
}
