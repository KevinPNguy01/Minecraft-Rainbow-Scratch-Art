package dev.scratchmap.client.mixin;

import com.mojang.blaze3d.platform.NativeImage;
import java.io.InputStream;
import java.util.List;
import java.util.Optional;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.texture.SpriteContents;
import net.minecraft.client.resources.metadata.animation.FrameSize;
import net.minecraft.resources.Identifier;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * The Scratch Map's item icon is the vanilla empty map icon, recoloured when the atlas loads like the black map:
 * the paper becomes the dark fill, the ragged edge the grey outline (vanilla shading kept). Recolouring the game's
 * own texture at load time means no Mojang texture is shipped; the mod's own icon is only the fallback.
 */
@Mixin(SpriteContents.class)
abstract class ItemIconMixin {
	private static final Identifier SELF = Identifier.fromNamespaceAndPath("scratchmap", "item/scratch_map");
	private static final Identifier VANILLA = Identifier.withDefaultNamespace("textures/item/map.png");
	private static final int FILL = 0x141318, OUTLINE = 0x4C4856;

	@Shadow private NativeImage originalImage;

	@Inject(method = "<init>(Lnet/minecraft/resources/Identifier;Lnet/minecraft/client/resources/metadata/animation/FrameSize;Lcom/mojang/blaze3d/platform/NativeImage;Ljava/util/Optional;Ljava/util/List;Ljava/util/Optional;)V",
			at = @At("TAIL"))
	private void scratchmap$blackMapIcon(Identifier name, FrameSize frameSize, NativeImage image, Optional<?> animation,
			List<?> metadata, Optional<?> textureInfo, CallbackInfo ci) {
		if (!SELF.equals(name)) return;
		var res = Minecraft.getInstance().getResourceManager().getResource(VANILLA);
		if (res.isEmpty()) return;
		try (InputStream in = res.get().open(); NativeImage src = NativeImage.read(in)) {
			if (src.getWidth() != originalImage.getWidth() || src.getHeight() != originalImage.getHeight()) return;
			for (int y = 0; y < src.getHeight(); y++) {
				for (int x = 0; x < src.getWidth(); x++) {
					int argb = src.getPixel(x, y);
					int a = argb >>> 24;
					int r = argb >> 16 & 255, g = argb >> 8 & 255, b = argb & 255;
					double lum = 0.299 * r + 0.587 * g + 0.114 * b;
					int base;
					double k;
					if (lum >= 170) { // paper: dark fill, a touch of the vanilla shading
						base = FILL;
						k = 0.8 + 0.5 * (lum - 170) / 70.0;
					} else { // edge: grey outline
						base = OUTLINE;
						k = 0.85 + 0.35 * (lum - 100) / 40.0;
					}
					int rr = clamp((base >> 16 & 255) * k), gg = clamp((base >> 8 & 255) * k), bb = clamp((base & 255) * k);
					originalImage.setPixel(x, y, a << 24 | rr << 16 | gg << 8 | bb);
				}
			}
		} catch (Exception e) {
			// keep the mod's own icon
		}
	}

	private static int clamp(double v) {
		return (int) Math.max(0, Math.min(255, Math.round(v)));
	}
}
