package dev.scratchmap.test.mixin;

import dev.scratchmap.test.Video;
import net.minecraft.client.Minecraft;
import net.minecraft.network.protocol.game.ServerboundMovePlayerPacket;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Mutable;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * While recording, every movement packet the player sends carries the pen state in its horizontal-collision bit
 * (always false for the flying player otherwise). Movement packets reach the server in order, so the pen lifts and
 * lowers at exactly the right spot; a chat command would go through another queue and land early or late.
 */
@Mixin(ServerboundMovePlayerPacket.class)
abstract class VideoPenSendMixin {
	@Shadow @Final @Mutable protected boolean horizontalCollision;

	@Inject(method = "<init>(DDDFFZZZZ)V", at = @At("TAIL"))
	private void scratchmap$tagPen(CallbackInfo ci) {
		if (Video.active && Minecraft.getInstance().isSameThread()) { // built by the client, not decoded by the server
			horizontalCollision = Video.penUp;
		}
	}
}
