package dev.scratchmap.client.mixin;

import com.llamalad7.mixinextras.injector.ModifyExpressionValue;
import com.mojang.blaze3d.vertex.PoseStack;
import dev.scratchmap.ScratchMap;
import dev.scratchmap.client.ScratchMapRenderer;
import net.minecraft.client.renderer.FirstPersonHandsAndItemsRenderer;
import net.minecraft.client.renderer.SubmitNodeCollector;
import net.minecraft.client.renderer.state.level.FirstPersonHandsAndItemsRenderState;
import net.minecraft.world.item.ItemStack;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/**
 * Holds the scratch map exactly like a vanilla filled map: the same one- and two-handed poses,
 * swing and pitch tilt. Only the paper and picture drawn at the end are swapped for ours.
 */
@Mixin(FirstPersonHandsAndItemsRenderer.class)
abstract class FirstPersonMapMixin {
	/** Take vanilla's "this item is a map" branch for the scratch map too. */
	@ModifyExpressionValue(method = "submitArmWithItem", at = @At(value = "INVOKE",
			target = "Lnet/minecraft/world/item/ItemStack;has(Lnet/minecraft/core/component/DataComponentType;)Z"))
	private boolean scratchmap$treatAsMap(boolean isMap, @com.llamalad7.mixinextras.sugar.Local(argsOnly = true) ItemStack stack) {
		return isMap || stack.is(ScratchMap.SCRATCH_MAP);
	}

	@Inject(method = "submitMap", at = @At("HEAD"), cancellable = true)
	private void scratchmap$submitMap(PoseStack poseStack, SubmitNodeCollector collector, int light, boolean mainHand,
			FirstPersonHandsAndItemsRenderState state, CallbackInfo ci) {
		ItemStack stack = mainHand ? state.mainHandItem : state.offHandItem;
		if (stack.is(ScratchMap.SCRATCH_MAP)) {
			ScratchMapRenderer.submitHeld(poseStack, collector, light);
			ci.cancel();
		}
	}
}
