package dev.scratchmap.mixin;

import dev.scratchmap.Canvas;
import net.minecraft.network.protocol.game.ServerboundMovePlayerPacket;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Draws on every movement / held-item update, not just once per tick (see Canvas.penMoved). */
@Mixin(ServerGamePacketListenerImpl.class)
abstract class ServerPenMixin {
	@Shadow public ServerPlayer player;

	@Inject(method = "handleMovePlayer", at = @At("TAIL"))
	private void scratchmap$afterMove(ServerboundMovePlayerPacket packet, CallbackInfo ci) {
		Canvas.penMoved(player);
	}

	@Inject(method = "handleSetCarriedItem", at = @At("TAIL"))
	private void scratchmap$afterSlot(ServerboundSetCarriedItemPacket packet, CallbackInfo ci) {
		Canvas.penMoved(player);
	}
}
