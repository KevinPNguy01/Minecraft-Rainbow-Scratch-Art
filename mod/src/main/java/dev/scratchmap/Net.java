package dev.scratchmap;

import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;

/** Server-to-client messages: where the canvas is, and which pixels have been scratched open. */
public final class Net {
	private Net() {
	}

	/**
	 * Canvas placement. width == 0 means there is no canvas. Sending it also clears the client's pixels.
	 * A pixel covers scale / res blocks: scale blocks per step, res pixels per step.
	 */
	public record Info(int x0, int z0, int width, int height, int scale, int pen, int res) implements CustomPacketPayload {
		public static final Type<Info> TYPE = new Type<>(ScratchMap.id("info"));
		public static final StreamCodec<RegistryFriendlyByteBuf, Info> CODEC = StreamCodec.of(
				(buf, p) -> {
					buf.writeVarInt(p.x0); buf.writeVarInt(p.z0); buf.writeVarInt(p.width);
					buf.writeVarInt(p.height); buf.writeVarInt(p.scale); buf.writeVarInt(p.pen); buf.writeVarInt(p.res);
				},
				buf -> new Info(buf.readVarInt(), buf.readVarInt(), buf.readVarInt(), buf.readVarInt(), buf.readVarInt(), buf.readVarInt(), buf.readVarInt()));

		/** Blocks per pixel. */
		public double blocksPerPixel() {
			return scale / (double) res;
		}

		@Override
		public Type<Info> type() {
			return TYPE;
		}
	}

	/** Scratched pixels as pairs: pixel index, block state id + 1 (0 would mean "not scratched"). */
	public record Pixels(int[] pairs) implements CustomPacketPayload {
		public static final Type<Pixels> TYPE = new Type<>(ScratchMap.id("pixels"));
		public static final StreamCodec<RegistryFriendlyByteBuf, Pixels> CODEC = StreamCodec.of(
				(buf, p) -> buf.writeVarIntArray(p.pairs),
				buf -> new Pixels(buf.readVarIntArray()));

		@Override
		public Type<Pixels> type() {
			return TYPE;
		}
	}

	static void register() {
		PayloadTypeRegistry.clientboundPlay().register(Info.TYPE, Info.CODEC);
		PayloadTypeRegistry.clientboundPlay().register(Pixels.TYPE, Pixels.CODEC);
	}
}
