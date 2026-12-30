package dev.scratchmap.test.mixin;

import dev.scratchmap.Canvas;
import dev.scratchmap.test.Video;
import net.minecraft.network.protocol.game.ServerboundMovePlayerPacket;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** The server end of VideoPenSendMixin: on the server thread, before the move is drawn, lift or lower the pen. */
@Mixin(ServerGamePacketListenerImpl.class)
abstract class VideoPenReceiveMixin {
	@Shadow public ServerPlayer player;

	@Inject(method = "handleMovePlayer", at = @At(value = "INVOKE",
			target = "Lnet/minecraft/network/protocol/PacketUtils;ensureRunningOnSameThread(Lnet/minecraft/network/protocol/Packet;Lnet/minecraft/network/PacketListener;Lnet/minecraft/server/level/ServerLevel;)V",
			shift = At.Shift.AFTER))
	private void scratchmap$pen(ServerboundMovePlayerPacket packet, CallbackInfo ci) {
		if (!Video.active) return;
		boolean up = packet.horizontalCollision();
		if (Canvas.isPenLifted(player) != up) Canvas.setPenLifted(player, up);
	}
}
