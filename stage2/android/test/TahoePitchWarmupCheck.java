package dev.amautomix.diagnostics;

/** Host regression for the incoming NewTimePitch cold start: a 4096 window
 *  needs 3/4 window (3072) of history before the stretcher can run, and the
 *  history's own output must be dropped so the live block starts at song time. */
public final class TahoePitchWarmupCheck {
    public static void main(String[] args) {
        int window = 4096;
        int history = TahoePitchWarmup.historyFrames(window);
        require(history == 3584, "history " + history);
        require(!TahoePitchWarmup.shouldStartPitch(0.9392, 0, window),
                "cold incoming must not start the stretcher");
        require(!TahoePitchWarmup.shouldStartPitch(0.9392, 2048, window),
                "short history must not start the stretcher");
        require(TahoePitchWarmup.shouldStartPitch(0.9392, 3584, window),
                "7/8-window history starts the stretcher");
        require(TahoePitchWarmup.shouldStartPitch(1.005, 8192, window),
                "warm outgoing starts immediately");
        require(!TahoePitchWarmup.shouldStartPitch(1.0, 8192, window),
                "unity rate never starts the stretcher");

        // 3072 history frames at rate 0.9392 publish ~3271 output frames; the
        // warm-up must drop exactly those, not the live block.
        int drop = TahoePitchWarmup.dropOutputFrames(3072, 0.9392);
        require(drop == 3271, "history drop " + drop);
        require(TahoePitchWarmup.dropOutputFrames(3072, 1.0) == 3072, "unity drop");
        require(TahoePitchWarmup.dropOutputFrames(2048, 1.0) == 2048, "short drop");
        // Rate is bounded so a bad rate cannot divide by zero.
        require(TahoePitchWarmup.dropOutputFrames(1000, 0.0) == 5000, "low-rate clamp");
        require(TahoePitchWarmup.dropOutputFrames(1000, 10.0) == 200, "high-rate clamp");

        System.out.println("PASS: pitch warm-up waits for 3/4 window and drops exact history output");
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
