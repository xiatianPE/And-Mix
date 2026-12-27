package dev.amautomix.diagnostics;

/** .249 regression: the outgoing DSP total must survive a flush/reconfigure
 *  and only clear when a new transition arms or disarmAll() completes. */
public final class TransitionFramesCheck {
    public static void main(String[] args) {
        var frames = new TahoeTransitionFrames();
        frames.observe(1_000);
        require(frames.total() == 1_000, "first block");
        frames.observe(4_000);
        require(frames.total() == 4_000, "monotonic total");
        frames.observe(2_500);
        require(frames.total() == 4_000, "flush must not reduce the total");
        frames.reset();
        require(frames.total() == 0, "disarm/new transition clears");
        frames.observe(7_000);
        require(frames.total() == 7_000, "next transition counts independently");
        System.out.println("PASS: transition-scoped DSP frames survive flush and clear after disarm");
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
