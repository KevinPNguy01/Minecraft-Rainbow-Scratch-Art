package dev.scratchmap.test.mixin;

import dev.scratchmap.test.Video;
import net.minecraft.client.Minecraft;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Per-frame hooks for the recording: no 10-ticks-per-frame cap, camera before the frame, capture after it. */
@Mixin(Minecraft.class)
abstract class VideoFrameMixin {
	@Redirect(method = "runTick", at = @At(value = "INVOKE", target = "Ljava/lang/Math;min(II)I", ordinal = 0))
	private int scratchmap$noTickCap(int a, int b) {
		return Video.active ? b : Math.min(a, b);
	}

	@Inject(method = "runTick", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/Minecraft;renderFrame(Z)V"))
	private void scratchmap$beforeFrame(boolean advanceGameTime, CallbackInfo ci) {
		Video.beforeRender((Minecraft) (Object) this);
	}

	@Inject(method = "runTick", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/Minecraft;renderFrame(Z)V", shift = At.Shift.AFTER))
	private void scratchmap$afterFrame(boolean advanceGameTime, CallbackInfo ci) {
		Video.afterRender((Minecraft) (Object) this);
	}
}
