package dev.scratchmap.test.mixin;

import dev.scratchmap.test.Video;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** While recording, the game clock follows the video plan instead of the wall clock. */
@Mixin(targets = "net.minecraft.client.DeltaTracker$Timer")
abstract class VideoTimerMixin {
	@Shadow private float deltaTicks;
	@Shadow private float deltaTickResidual;
	@Shadow private long lastMs;

	@Inject(method = "advanceGameTime", at = @At("HEAD"), cancellable = true)
	private void scratchmap$videoClock(long currentMs, CallbackInfoReturnable<Integer> cir) {
		if (!Video.active) return;
		int n = Video.ticksForFrame();
		deltaTicks = n;
		deltaTickResidual = Video.partialTick();
		lastMs = currentMs;
		cir.setReturnValue(n);
	}
}
