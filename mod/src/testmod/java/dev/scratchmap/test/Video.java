package dev.scratchmap.test;

import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.renderpearl.api.buffers.GpuBuffer;
import com.mojang.renderpearl.api.buffers.GpuBufferSlice;
import com.mojang.renderpearl.api.device.GpuDevice;
import com.mojang.renderpearl.api.textures.GpuTexture;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.item.component.SwingAnimation;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Frame-by-frame recording of a planned take (blender/video_timeline.py). While active, the game clock is driven
 * by the plan instead of the wall clock: before each frame the client runs exactly the game ticks up to that
 * frame's moment (each tick puts the player where the plan says, so the server sees a normal player moving), the
 * camera is set to the frame's yaw/pitch, and after rendering the frame is read back and piped to ffmpeg.
 */
public final class Video {
	static final Logger LOG = LoggerFactory.getLogger("SM-VIDEO");

	public static boolean active;
	/** The pen state the movement packets carry (see VideoPenSendMixin). */
	public static volatile boolean penUp;
	static double[] T;
	static float[] camYaw, camPitch, facing;
	static byte[] flags;
	static float[] px, py, pz;
	static byte[] slot;
	static final Map<Integer, List<JsonObject>> events = new HashMap<>();
	static JsonObject setup;
	static double ox, oy, oz;
	static int frame, ticksDone, waits, frames;
	static boolean ready;
	private static Process ffmpeg;
	private static Thread writer;
	private static final BlockingQueue<byte[]> queue = new ArrayBlockingQueue<>(6);
	private static final byte[] END = new byte[0];
	private static int width, height;
	static boolean finished;

	private Video() {
	}

	static void load(Path dir) throws IOException {
		setup = JsonParser.parseString(Files.readString(dir.resolve("setup.json"), StandardCharsets.UTF_8)).getAsJsonObject();
		ByteBuffer t = ByteBuffer.wrap(Files.readAllBytes(dir.resolve("ticks.bin"))).order(ByteOrder.LITTLE_ENDIAN);
		int n = t.getInt();
		px = new float[n]; py = new float[n]; pz = new float[n]; slot = new byte[n];
		for (int i = 0; i < n; i++) {
			px[i] = t.getFloat(); py[i] = t.getFloat(); pz[i] = t.getFloat(); slot[i] = t.get();
		}
		ByteBuffer f = ByteBuffer.wrap(Files.readAllBytes(dir.resolve("frames.bin"))).order(ByteOrder.LITTLE_ENDIAN);
		int m = f.getInt();
		T = new double[m]; camYaw = new float[m]; camPitch = new float[m]; facing = new float[m]; flags = new byte[m];
		for (int i = 0; i < m; i++) {
			T[i] = f.getDouble(); camYaw[i] = f.getFloat(); camPitch[i] = f.getFloat(); facing[i] = f.getFloat(); flags[i] = f.get();
		}
		String limit = System.getProperty("scratchmap.video.frames");
		frames = limit == null ? m : Math.min(m, Integer.parseInt(limit));
		for (JsonElement e : setup.getAsJsonArray("events")) {
			JsonObject o = e.getAsJsonObject();
			events.computeIfAbsent(o.get("t").getAsInt(), k -> new ArrayList<>()).add(o);
		}
		LOG.info("loaded take: {} ticks, {} frames (recording {})", n, m, frames);
	}

	static JsonArray holes() {
		return setup.getAsJsonArray("holes");
	}

	static void start(Minecraft mc, String out, String ffmpegExe) throws IOException {
		RenderTarget target = mc.gameRenderer.mainRenderTarget();
		width = target.width;
		height = target.height;
		ffmpeg = new ProcessBuilder(ffmpegExe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
				"-s", width + "x" + height, "-r", "60", "-i", "-", "-vf", "vflip", "-c:v", "libx264", "-preset", "medium",
				"-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out)
				.redirectErrorStream(true).redirectOutput(ProcessBuilder.Redirect.INHERIT).start();
		OutputStream os = ffmpeg.getOutputStream();
		writer = new Thread(() -> {
			try (os) {
				while (true) {
					byte[] b = queue.take();
					if (b == END) break;
					os.write(b);
				}
			} catch (IOException | InterruptedException e) {
				LOG.error("frame writer stopped", e);
			}
		}, "scratchmap video writer");
		writer.start();
		frame = 0;
		ticksDone = 0;
		apply(mc.player, 0);
		active = true;
		LOG.info("recording {}x{} to {}", width, height, out);
	}

	/** How many game ticks to run before this frame (called from the game clock). */
	public static int ticksForFrame() {
		if (frame >= frames) return 0;
		return Math.max(0, (int) Math.floor(T[frame]) - ticksDone);
	}

	public static float partialTick() {
		double t = T[Math.min(frame, frames - 1)];
		return (float) (t - Math.floor(t));
	}

	/** Start of each game tick while recording: the player is where the plan says after this tick. */
	static void onTick(Minecraft mc) {
		if (!active) return;
		int k = Math.min(++ticksDone, px.length - 1);
		apply(mc.player, k);
		List<JsonObject> evs = events.get(k);
		if (evs != null) {
			for (JsonObject e : evs) fire(mc, e);
		}
	}

	private static void apply(LocalPlayer p, int k) {
		p.setPos(ox + px[k], oy + py[k], oz + pz[k]);
		p.setDeltaMovement(Vec3.ZERO);
		if (py[k] > 0.05 && !p.getAbilities().flying) {
			p.getAbilities().flying = true;
			p.onUpdateAbilities();
		}
		if (p.getInventory().getSelectedSlot() != slot[k]) {
			p.getInventory().setSelectedSlot(slot[k]);
		}
	}

	private static void fire(Minecraft mc, JsonObject e) {
		LocalPlayer p = mc.player;
		switch (e.get("type").getAsString()) {
			case "place" -> {
				JsonArray h = holes().get(e.get("i").getAsInt()).getAsJsonArray();
				int x = (int) ox + h.get(0).getAsInt(), z = (int) oz + h.get(1).getAsInt();
				BlockPos support = new BlockPos(x, (int) oy - 2, z);
				var hit = new BlockHitResult(new Vec3(x + 0.5, oy - 1, z + 0.5), Direction.UP, support, false);
				mc.gameMode.useItemOn(p, InteractionHand.MAIN_HAND, hit);
				p.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT, false);
			}
			case "drop" -> mc.gameMode.dropItem(p, true);
			// lift / lower the pen (the map stays in hand): rides on the movement packets (VideoPenSendMixin)
			case "pen" -> penUp = !e.get("down").getAsBoolean();
			default -> LOG.warn("unknown event {}", e);
		}
	}

	/** A small random nudge that changes every 8 frames, easing from one value to the next (not every frame). */
	private static double nudge(int frame, int channel) {
		int k = frame / 8;
		double f = (frame % 8) / 8.0;
		f = f * f * (3 - 2 * f);
		double a = new java.util.Random(k * 7919L + channel).nextGaussian();
		double b = new java.util.Random((k + 1) * 7919L + channel).nextGaussian();
		return a + (b - a) * f;
	}

	/** Just before the frame is drawn: the camera at this frame's exact moment and angle. */
	public static void beforeRender(Minecraft mc) {
		if (!active || mc.player == null) return;
		LocalPlayer p = mc.player;
		double t = T[frame];
		int i = Math.min((int) Math.floor(t), px.length - 2);
		double f = t - i;
		double x = ox + px[i] + (px[i + 1] - px[i]) * f;
		double y = oy + py[i] + (py[i + 1] - py[i]) * f;
		double z = oz + pz[i] + (pz[i + 1] - pz[i]) * f;
		p.setPos(x, y, z);
		p.xo = p.xOld = x;
		p.yo = p.yOld = y;
		p.zo = p.zOld = z;
		p.setYRot(camYaw[frame]);
		p.setXRot(camPitch[frame]);
		p.yRotO = camYaw[frame];
		p.xRotO = camPitch[frame];
		p.setYHeadRot(facing[frame]); // the way the player is going: what the map marker shows
		// in the time-lapse the view can turn hundreds of degrees between frames; vanilla's hand sway trails turns
		// (it eases toward the view each tick), which would swing the held map off-centre. Keep it with the view.
		// Instead: the view plus a small, person-like sway (a slow drift and a little frame-to-frame jitter; the
		// hands turn by a tenth of this), so the sped-up shot still reads as someone holding the map.
		if (frame > 0 && T[frame] - T[frame - 1] > 0.5) {
			double ts = frame / 60.0;
			float sy = (float) (2.1 * Math.sin(ts * 0.7 + 1.0) + 0.9 * Math.sin(ts * 1.6 + 2.0) + 1.0 * nudge(frame, 1));
			float sx = (float) (1.8 * Math.sin(ts * 0.55 + 2.5) + 0.75 * Math.sin(ts * 1.3 + 0.4) + 0.9 * nudge(frame, 2));
			p.yBob = p.yBobO = camYaw[frame] + sy;
			p.xBob = p.xBobO = camPitch[frame] + sx;
		}
		p.yHeadRotO = facing[frame];
		dev.scratchmap.client.ScratchMapClientAccess.bigView((flags[frame] & 1) != 0);
		mc.gui.toastManager().clear();
	}

	/** Just after the frame is drawn: keep it (or draw it again while nearby terrain is still being built). */
	public static void afterRender(Minecraft mc) {
		if (!active) return;
		if (!mc.levelRenderer.hasRenderedAllSections() && waits < 15) {
			waits++;
			return;
		}
		waits = 0;
		capture(mc);
		frame++;
		if (frame % 600 == 0) LOG.info("frame {}/{} (game tick {})", frame, frames, ticksDone);
		if (frame >= frames) finish(mc);
	}

	private static void capture(Minecraft mc) {
		RenderTarget target = mc.gameRenderer.mainRenderTarget();
		GpuTexture tex = target.getColorTexture();
		if (tex == null || target.width != width || target.height != height) {
			throw new IllegalStateException("window size changed while recording");
		}
		GpuDevice device = RenderSystem.getDevice();
		int size = width * height * 4;
		GpuBuffer buffer = device.createBuffer(() -> "scratchmap video frame", 9, size);
		device.createCommandEncoder().copyTextureToBuffer(tex, buffer, 0L, 0);
		RenderSystem.queueFencedTask(() -> {
			byte[] bytes = new byte[size];
			try (GpuBufferSlice.MappedView read = buffer.map(true, false)) {
				read.data().get(0, bytes);
			}
			buffer.close();
			try {
				queue.put(bytes);
			} catch (InterruptedException e) {
				Thread.currentThread().interrupt();
			}
		});
	}

	private static void finish(Minecraft mc) {
		active = false;
		finished = true;
		RenderSystem.queueFencedTask(() -> {
			try {
				queue.put(END);
				writer.join();
				int code = ffmpeg.waitFor();
				LOG.info("VIDEO DONE: {} frames, ffmpeg exit {}", frames, code);
			} catch (InterruptedException e) {
				Thread.currentThread().interrupt();
			}
			mc.stop();
		});
	}
}
