package dev.scratchmap.client;

/** Small hooks for the dev self test. */
public final class ScratchMapClientAccess {
	private ScratchMapClientAccess() {
	}

	public static boolean present() {
		return ClientCanvas.present();
	}

	public static void bigView(boolean on) {
		ScratchMapClient.bigView = on;
	}
}
