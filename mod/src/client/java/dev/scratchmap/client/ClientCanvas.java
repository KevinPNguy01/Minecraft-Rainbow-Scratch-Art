package dev.scratchmap.client;

import java.io.InputStream;
import com.mojang.blaze3d.platform.NativeImage;
import com.mojang.blaze3d.systems.RenderSystem;
import dev.scratchmap.Net;
import dev.scratchmap.ScratchMap;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.texture.ExternalTextureProvider;
import net.minecraft.client.renderer.texture.TextureResources;
import net.minecraft.resources.Identifier;
import net.minecraft.util.ARGB;
import net.minecraft.world.level.block.Block;

/** This client's copy of the canvas, kept in a texture that the HUD draws. */
final class ClientCanvas {
	static final Identifier TEXTURE = ScratchMap.id("canvas");
	private static final int COAT = 0x15141A;

	static Net.Info info;
	static int[] pixels = new int[0];
	static boolean guide = true;

	private static NativeImage image;
	private static TextureResources texture;
	private static float[] guideAlpha;
	private static boolean fullRedraw, upload;
	private static int[] changed = new int[0];
	private static int changedCount;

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

	static void toggleGuide() {
		guide = !guide;
		fullRedraw = true;
	}

	/** Bring the texture up to date. Call on the render thread before drawing. */
	static boolean prepare() {
		if (!present()) return false;
		int w = info.width(), h = info.height();
		if (image == null || image.getWidth() != w || image.getHeight() != h) {
			release();
			image = new NativeImage(w, h, false);
			guideAlpha = loadGuide(w, h);
			texture = TextureResources.from2dImage(() -> "scratchmap canvas", image,
					RenderSystem.getSamplerCache().getClampToEdge(com.mojang.renderpearl.api.textures.FilterMode.NEAREST));
			Minecraft.getInstance().getTextureManager().registerProvider(TEXTURE, new ExternalTextureProvider(texture));
			fullRedraw = true;
		}
		if (fullRedraw) {
			for (int i = 0; i < pixels.length; i++) paint(i);
			fullRedraw = false;
			changedCount = 0;
			upload = true;
		} else if (changedCount > 0) {
			for (int k = 0; k < changedCount; k++) paint(changed[k]);
			changedCount = 0;
			upload = true;
		}
		if (upload) {
			image.writeToGpuTexture(RenderSystem.getDevice().createCommandEncoder(), texture.texture());
			upload = false;
		}
		return true;
	}

	private static void paint(int i) {
		int w = info.width();
		int x = i % w, y = i / w;
		int v = pixels[i];
		int rgb;
		if (v != 0) {
			rgb = BlockColorSampler.colorOf(Block.stateById(v - 1));
		} else {
			// black scratch coat with a little grain, and the line art faintly showing through as a guide
			int n = ((x * 73856093) ^ (y * 19349663)) >>> 27;
			int c = COAT + n * 0x010101;
			if (guide && guideAlpha != null) {
				float a = guideAlpha[i] * 0.45f;
				c = ARGB.color(lerp(ARGB.red(c), 230, a), lerp(ARGB.green(c), 230, a), lerp(ARGB.blue(c), 235, a)) & 0xFFFFFF;
			}
			rgb = c;
		}
		image.setPixel(x, y, 0xFF000000 | rgb);
	}

	private static int lerp(int a, int b, float t) {
		return Math.round(a + (b - a) * t);
	}

	/** The line art at the canvas size (alpha only), or null if it isn't there. */
	private static float[] loadGuide(int w, int h) {
		try (InputStream in = ClientCanvas.class.getResourceAsStream("/data/scratchmap/layout/guide.png")) {
			if (in == null) return null;
			try (NativeImage g = NativeImage.read(in)) {
				float[] out = new float[w * h];
				for (int y = 0; y < h; y++) {
					for (int x = 0; x < w; x++) {
						int gx = x * g.getWidth() / w, gy = y * g.getHeight() / h;
						out[y * w + x] = ARGB.alpha(g.getPixel(gx, gy)) / 255f;
					}
				}
				return out;
			}
		} catch (Exception e) {
			ScratchMap.LOGGER.warn("No tracing guide", e);
			return null;
		}
	}

	static void release() {
		if (texture != null) {
			Minecraft.getInstance().getTextureManager().release(TEXTURE);
			texture = null;
		}
		if (image != null) {
			image.close();
			image = null;
		}
	}
}
