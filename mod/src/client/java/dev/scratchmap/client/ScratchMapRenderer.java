package dev.scratchmap.client;

import java.io.InputStream;
import com.mojang.blaze3d.platform.NativeImage;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.vertex.PoseStack;
import com.mojang.math.Axis;
import dev.scratchmap.Net;
import dev.scratchmap.ScratchMap;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.client.renderer.SubmitNodeCollector;
import net.minecraft.client.renderer.rendertype.RenderTypes;
import net.minecraft.client.renderer.texture.ExternalTextureProvider;
import net.minecraft.client.renderer.texture.TextureAtlasSprite;
import net.minecraft.client.renderer.texture.TextureResources;
import net.minecraft.data.AtlasIds;
import net.minecraft.resources.Identifier;

/**
 * Draws the scratch map the way vanilla draws a held filled map: the same paper texture, the same
 * transforms and the same player marker, but rectangular (the canvas aspect) and at a higher resolution.
 *
 * Units are vanilla "map units": a vanilla map's picture is 128 x 128 units with a 7 unit paper border.
 * The scratch map keeps the same area and bottom edge, so it reads as the same size of paper, just wider.
 */
public final class ScratchMapRenderer {
	private static final Identifier[] PAPER_IDS = {ScratchMap.id("paper"), ScratchMap.id("paper_black")};
	/** Black map colours: the paper and vanilla's darker edge pixels, recoloured. */
	static final int BLACK_MAP_FILL = 0x141318, BLACK_MAP_OUTLINE = 0x4C4856;
	private static final Identifier VANILLA_PAPER = Identifier.withDefaultNamespace("textures/map/map_background.png");
	private static final Identifier PLAYER = Identifier.withDefaultNamespace("player");
	private static final Identifier PLAYER_OFF_MAP = Identifier.withDefaultNamespace("player_off_map");
	private static final float BORDER = 7f;

	private static final NativeImage[] paperImages = new NativeImage[2];
	private static final TextureResources[] paperTextures = new TextureResources[2];
	private static float paperAspect;

	private ScratchMapRenderer() {
	}

	/** Picture size in map units: same area as vanilla's 128 x 128, at the canvas aspect. */
	static float contentWidth(Net.Info info) {
		return (float) (128.0 * Math.sqrt(aspect(info)));
	}

	static float contentHeight(Net.Info info) {
		return (float) (128.0 / Math.sqrt(aspect(info)));
	}

	private static float aspect(Net.Info info) {
		return info.width() / (float) info.height();
	}

	/**
	 * Called in place of vanilla's submitMap, with the pose stack exactly as vanilla has it there.
	 * Mirrors FirstPersonHandsAndItemsRenderer.submitMap.
	 */
	public static void submitHeld(PoseStack poseStack, SubmitNodeCollector collector, int light) {
		poseStack.rotateDegrees(Axis.YP, 180.0F);
		poseStack.rotateDegrees(Axis.ZP, 180.0F);
		poseStack.scale(0.38F, 0.38F, 0.38F);
		poseStack.translate(-0.5F, -0.5F, 0.0F);
		poseStack.scale(0.0078125F, 0.0078125F, 0.0078125F);

		boolean canvas = ClientCanvas.prepare();
		Net.Info info = ClientCanvas.info;
		// with no canvas yet, it is just an empty square map, like a vanilla map with no data
		float cw = canvas ? contentWidth(info) : 128f, ch = canvas ? contentHeight(info) : 128f;
		// centred left/right; bottom edge where vanilla's is (y 128 is the edge nearest the hands), so the hands
		// still grip the paper even though it is shorter than a vanilla map
		float x0 = 64f - cw / 2f, y0 = 128f - ch, x1 = x0 + cw, y1 = y0 + ch;

		Identifier paper = preparePaper(cw + 2 * BORDER, ch + 2 * BORDER) ? paperId() : VANILLA_PAPER;
		float bx0 = x0 - BORDER, by0 = y0 - BORDER, bx1 = x1 + BORDER, by1 = y1 + BORDER;
		collector.submitCustomGeometry(poseStack, RenderTypes.text(paper), (pose, buffer) -> {
			buffer.addVertex(pose, bx0, by1, 0.0F).setColor(-1).setUv(0.0F, 1.0F).setLight(light);
			buffer.addVertex(pose, bx1, by1, 0.0F).setColor(-1).setUv(1.0F, 1.0F).setLight(light);
			buffer.addVertex(pose, bx1, by0, 0.0F).setColor(-1).setUv(1.0F, 0.0F).setLight(light);
			buffer.addVertex(pose, bx0, by0, 0.0F).setColor(-1).setUv(0.0F, 0.0F).setLight(light);
		});
		if (!canvas) return;

		// the picture, just above the paper (vanilla MapRenderer uses z -0.01)
		collector.submitCustomGeometry(poseStack, RenderTypes.text(ClientCanvas.TEXTURE), (pose, buffer) -> {
			buffer.addVertex(pose, x0, y1, -0.01F).setColor(-1).setUv(0.0F, 1.0F).setLight(light);
			buffer.addVertex(pose, x1, y1, -0.01F).setColor(-1).setUv(1.0F, 1.0F).setLight(light);
			buffer.addVertex(pose, x1, y0, -0.01F).setColor(-1).setUv(1.0F, 0.0F).setLight(light);
			buffer.addVertex(pose, x0, y0, -0.01F).setColor(-1).setUv(0.0F, 0.0F).setLight(light);
		});

		// the player marker, placed and sized like a vanilla map decoration
		Marker m = marker(info, x0, y0, cw, ch);
		if (m == null) return;
		poseStack.pushPose();
		poseStack.translate(m.x, m.y, -0.02F);
		poseStack.rotateDegrees(Axis.ZP, m.degrees);
		poseStack.scale(4.0F, 4.0F, 3.0F);
		poseStack.translate(-0.125F, 0.125F, 0.0F);
		TextureAtlasSprite s = m.sprite;
		collector.submitCustomGeometry(poseStack, RenderTypes.text(s.atlasLocation()), (pose, buffer) -> {
			buffer.addVertex(pose, -1.0F, 1.0F, 0f).setColor(-1).setUv(s.getU0(), s.getV0()).setLight(light);
			buffer.addVertex(pose, 1.0F, 1.0F, 0f).setColor(-1).setUv(s.getU1(), s.getV0()).setLight(light);
			buffer.addVertex(pose, 1.0F, -1.0F, 0f).setColor(-1).setUv(s.getU1(), s.getV1()).setLight(light);
			buffer.addVertex(pose, -1.0F, -1.0F, 0f).setColor(-1).setUv(s.getU0(), s.getV1()).setLight(light);
		});
		poseStack.popPose();
	}

	/** The optional big view (M): the same map, flat on screen. */
	static void drawGui(GuiGraphicsExtractor g) {
		if (!ClientCanvas.prepare()) return;
		Net.Info info = ClientCanvas.info;
		float cw = contentWidth(info), ch = contentHeight(info);
		float fw = cw + 2 * BORDER, fh = ch + 2 * BORDER;
		int sw = g.guiWidth(), sh = g.guiHeight();
		float unit = Math.min(sw * 0.94f / fw, sh * 0.90f / fh);
		int bx0 = Math.round((sw - fw * unit) / 2f), by0 = Math.round((sh - fh * unit) / 2f);
		int bx1 = Math.round(bx0 + fw * unit), by1 = Math.round(by0 + fh * unit);
		int x0 = Math.round(bx0 + BORDER * unit), y0 = Math.round(by0 + BORDER * unit);
		int x1 = Math.round(bx1 - BORDER * unit), y1 = Math.round(by1 - BORDER * unit);

		boolean paper = preparePaper(fw, fh);
		g.blit(paper ? paperId() : VANILLA_PAPER, bx0, by0, bx1, by1, 0f, 1f, 0f, 1f);
		g.blit(ClientCanvas.TEXTURE, x0, y0, x1, y1, 0f, 1f, 0f, 1f);

		Marker m = marker(info, 0f, 0f, x1 - x0, y1 - y0);
		if (m == null) return;
		float size = 8f * (x1 - x0) / cw; // 8 map units, like vanilla
		var pose = g.pose();
		pose.pushMatrix();
		pose.translate(x0 + m.x, y0 + m.y);
		pose.rotate((float) Math.toRadians(m.degrees));
		int half = Math.max(2, Math.round(size / 2f));
		TextureAtlasSprite s = m.sprite;
		// vanilla puts v0 at +y (down on the map), so the sprite is flipped vertically; do the same here
		g.blit(s.atlasLocation(), -half, -half, half, half, s.getU0(), s.getU1(), s.getV1(), s.getV0());
		pose.popMatrix();
	}

	private record Marker(float x, float y, float degrees, TextureAtlasSprite sprite) {
	}

	/** Where the local player's marker goes, in the same space as the picture rectangle given. */
	private static Marker marker(Net.Info info, float x0, float y0, float w, float h) {
		LocalPlayer player = Minecraft.getInstance().player;
		if (player == null) return null;
		double fx = (player.getX() - info.x0()) / info.blocksPerPixel() / info.width();
		double fz = (player.getZ() - info.z0()) / info.blocksPerPixel() / info.height();
		boolean inside = fx >= 0 && fx <= 1 && fz >= 0 && fz <= 1;
		fx = Math.clamp(fx, 0.0, 1.0);
		fz = Math.clamp(fz, 0.0, 1.0);
		// same rotation steps as MapItemSavedData.calculateRotation (16 directions)
		double yRot = player.getYHeadRot(); // the way the player faces (follows the view; the video keeps it on the travel direction)
		double adj = yRot < 0.0 ? yRot - 8.0 : yRot + 8.0;
		byte rot = (byte) (adj * 16.0 / 360.0);
		float degrees = inside ? rot * 360 / 16.0F : 0f;
		var atlas = Minecraft.getInstance().getAtlasManager().getAtlasOrThrow(AtlasIds.MAP_DECORATIONS);
		TextureAtlasSprite sprite = atlas.getSprite(inside ? PLAYER : PLAYER_OFF_MAP);
		return new Marker((float) (x0 + fx * w), (float) (y0 + fz * h), degrees, sprite);
	}

	/**
	 * Builds rectangular copies of vanilla's empty map paper (map_background.png): the corners and edges are
	 * kept as they are and the middle is repeated, so the border keeps the same thickness as on a vanilla map
	 * instead of stretching. Two copies: the paper as it is, and a black map (same ragged shape, the paper
	 * turned near-black and vanilla's darker edge pixels turned into a grey outline).
	 * Uses whatever texture the resource packs give.
	 */
	private static boolean preparePaper(float frameW, float frameH) {
		float aspect = frameW / frameH;
		if (paperTextures[0] != null && Math.abs(aspect - paperAspect) < 1e-3f) return true;
		try (InputStream in = Minecraft.getInstance().getResourceManager().open(VANILLA_PAPER); NativeImage src = NativeImage.read(in)) {
			int s = src.getWidth();
			int paperColour = src.getPixel(s / 2, src.getHeight() / 2) & 0xFFFFFF;
			// vanilla stretches s texels over 142 units, so keep that density
			float perUnit = s / (128f + 2 * BORDER);
			int tw = even(Math.round(frameW * perUnit)), th = even(Math.round(frameH * perUnit));
			int b = Math.max(2, (s / 16) & ~1); // 4 texels of the 64 px texture: covers the ragged edge
			releasePaper();
			for (int v = 0; v < 2; v++) {
				NativeImage out = new NativeImage(tw, th, true);
				for (int y = 0; y < th; y++) {
					int sy = slice(y, th, s, b);
					for (int x = 0; x < tw; x++) {
						int c = src.getPixel(slice(x, tw, s, b), sy);
						if (v == 1 && (c >>> 24) != 0) c = (c & 0xFF000000) | ((c & 0xFFFFFF) == paperColour ? BLACK_MAP_FILL : BLACK_MAP_OUTLINE);
						out.setPixel(x, y, c);
					}
				}
				final int variant = v;
				paperImages[v] = out;
				paperTextures[v] = TextureResources.from2dImage(() -> "scratchmap paper " + variant, out,
						RenderSystem.getSamplerCache().getClampToEdge(com.mojang.renderpearl.api.textures.FilterMode.NEAREST));
				out.writeToGpuTexture(RenderSystem.getDevice().createCommandEncoder(), paperTextures[v].texture());
				Minecraft.getInstance().getTextureManager().registerProvider(PAPER_IDS[v], new ExternalTextureProvider(paperTextures[v]));
			}
			paperAspect = aspect;
			return true;
		} catch (Exception e) {
			ScratchMap.LOGGER.warn("Could not build the map paper texture", e);
			return false;
		}
	}

	/** The paper texture for the current style (the black map has its own). */
	private static Identifier paperId() {
		return ClientCanvas.style == ClientCanvas.Style.BLACK_MAP ? PAPER_IDS[1] : PAPER_IDS[0];
	}

	private static int fill;

	/** The empty map paper's own colour (the middle of map_background.png), opaque. */
	static int paperFill() {
		if (fill == 0) {
			try (InputStream in = Minecraft.getInstance().getResourceManager().open(VANILLA_PAPER); NativeImage src = NativeImage.read(in)) {
				fill = 0xFF000000 | src.getPixel(src.getWidth() / 2, src.getHeight() / 2);
			} catch (Exception e) {
				fill = 0xFFD6BE96;
			}
		}
		return fill;
	}

	private static int even(int v) {
		return Math.max(2, v + (v & 1));
	}

	/** 9-slice lookup: keep b texels at each end, repeat the middle (an even length keeps the checker phase). */
	private static int slice(int t, int size, int src, int b) {
		if (t < b) return t;
		if (t >= size - b) return src - (size - t);
		int mid = src - 2 * b;
		return b + ((t - b) % mid);
	}

	private static void releasePaper() {
		for (int v = 0; v < 2; v++) {
			if (paperTextures[v] != null) {
				Minecraft.getInstance().getTextureManager().release(PAPER_IDS[v]);
				paperTextures[v] = null;
			}
			if (paperImages[v] != null) {
				paperImages[v].close();
				paperImages[v] = null;
			}
		}
	}

	/** Forget the paper after a resource reload so a new resource pack's map texture is picked up. */
	static void invalidatePaper() {
		paperAspect = -1f;
		fill = 0;
		releasePaper();
	}
}
