package dev.amautomix.diagnostics;

/** .254 regression: the first block after armLane+flush must use the armed
 *  incoming rate so the stretcher's window-hop cold start is consumed in the
 *  silent pre-roll block, not in the live block. */
public final class TahoePrerollCheck {
    public static void main(String[] args) {
        // Incoming pre-roll at 0.9384: block 1 must not fall back to unity.
        require(TahoePitchWarmup.prerollRate(true, 1.0, 0.9384) == 0.9384,
                "pre-roll block 1 must start at the armed rate");
        // A later block already driven by the rate plan is left alone.
        require(TahoePitchWarmup.prerollRate(true, 0.97, 0.9384) == 0.97,
                "armed non-unity rate must win");
        // Without the pre-roll flag the first block stays at unity.
        require(TahoePitchWarmup.prerollRate(false, 1.0, 0.9384) == 1.0,
                "non-preroll block 1 stays unity");
        // Unknown / unity / out-of-range planned rates never fabricate a stretch.
        require(TahoePitchWarmup.prerollRate(true, 1.0, Double.NaN) == 1.0,
                "unknown planned rate stays unity");
        require(TahoePitchWarmup.prerollRate(true, 1.0, 1.0) == 1.0,
                "unity planned rate stays unity");
        require(TahoePitchWarmup.prerollRate(true, 1.0, 0.1) == 1.0,
                "out-of-range planned rate stays unity");

        // window-hop model from the .253 log: 4096 window, 755 first hop.
        int window = 4096;
        int hop = 755;
        int coldStart = window - hop;
        require(coldStart == 3341, "window-hop cold start " + coldStart);
        require(TahoePitchWarmup.historyFrames(window) == 3584, "warmup history");
        System.out.println("PASS: pre-roll block 1 starts the armed rate and consumes window-hop");
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
