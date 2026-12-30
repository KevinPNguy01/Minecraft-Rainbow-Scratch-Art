package dev.scratchmap.client;

/** Small hooks for the dev self test. */
public final class ScratchMapClientAccess {
	private ScratchMapClientAccess() {
	}

	public static boolean present() {
		return ClientCanvas.present();
	}

	/** 0 = empty map paper, 1 = black background, 2 = paper with darker colours, 3 = black map. */
	public static void style(int i) {
		ClientCanvas.setStyle(ClientCanvas.Style.values()[i]);
	}

	/** The floor's corner (x0, z0) in world blocks, or null before the map info arrives. */
	public static int[] origin() {
		var info = ClientCanvas.info;
		return info == null ? null : new int[]{info.x0(), info.z0()};
	}

	public static void bigView(boolean on) {
		ScratchMapClient.bigView = on;
	}
}
