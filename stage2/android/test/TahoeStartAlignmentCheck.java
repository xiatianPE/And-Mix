package dev.amautomix.diagnostics;

/** Host regression for the physical AudioTrack.play() start compensation. */
public final class TahoeStartAlignmentCheck {
    public static void main(String[] args) {
        require(TahoeStartAlignment.framesForDelay(50_000_000L, 48_000) == 2_400,
                "50 ms at 48 kHz must advance 2400 incoming frames");
        require(TahoeStartAlignment.framesForDelay(100_000_000L, 44_100) == 4_410,
                "100 ms at 44.1 kHz must advance 4410 incoming frames");
        require(TahoeStartAlignment.framesForDelay(2_000_000L, 48_000) == 0,
                "2 ms is the compensation floor");
        require(TahoeStartAlignment.framesForDelay(-1L, 48_000) == 0, "negative delay");
        require(TahoeStartAlignment.framesForDelay(1_000_000_000L, 48_000) == 12_000,
                "delay is capped at 250 ms");
        require(TahoeStartAlignment.framesForDelay(50_000_000L, 0) == 0, "invalid rate");
        System.out.println("PASS: AudioTrack play blocking maps to incoming frame skip");
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
