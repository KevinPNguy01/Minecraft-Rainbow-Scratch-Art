package dev.scratchmap.test.mixin;

import net.minecraft.client.Minecraft;
import net.minecraft.client.player.AbstractClientPlayer;
import net.minecraft.core.ClientAsset;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.player.PlayerModelType;
import net.minecraft.world.entity.player.PlayerSkin;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** In the video run, the local player wears the KNKevin skin (classic arms), bundled with the dev test mod. */
@Mixin(AbstractClientPlayer.class)
abstract class VideoSkinMixin {
	private static final PlayerSkin SKIN = PlayerSkin.insecure(
			new ClientAsset.ResourceTexture(Identifier.fromNamespaceAndPath("scratchmap_selftest", "skin/knkevin")), null, null, PlayerModelType.WIDE);

	@Inject(method = "getSkin", at = @At("HEAD"), cancellable = true)
	private void scratchmap$skin(CallbackInfoReturnable<PlayerSkin> cir) {
		if (System.getProperty("scratchmap.video") != null && (Object) this == Minecraft.getInstance().player) {
			cir.setReturnValue(SKIN);
		}
	}
}
