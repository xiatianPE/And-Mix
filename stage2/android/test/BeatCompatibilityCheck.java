package dev.amautomix.diagnostics;

/** c87e4 time-signature and c8d04 tempo compatibility component semantics. */
public final class BeatCompatibilityCheck {
    private static void check(boolean actual, boolean expected, String label) {
        if (actual != expected) throw new AssertionError(label);
    }
    public static void main(String[] args) {
        // c8d04: low byte 0xfc is incompatible; exact/half/double/stretched are compatible.
        check(TahoeBeatCompatibility.tempoCompatible(252), false, "0xfc incompatible");
        check(TahoeBeatCompatibility.tempoCompatible(0x100 | 252), false, "high bits do not hide 0xfc");
        check(TahoeBeatCompatibility.tempoCompatible(0), true, "half");
        check(TahoeBeatCompatibility.tempoCompatible(1), true, "same");
        check(TahoeBeatCompatibility.tempoCompatible(2), true, "double");
        check(TahoeBeatCompatibility.tempoCompatible(128), true, "stretched");
        check(TahoeBeatCompatibility.tempoCompatible(130), true, "stretched double");
        check(TahoeBeatCompatibility.tempoCompatible(251), true, "last compatible low byte");
        check(TahoeBeatCompatibility.tempoCompatible(253), false, "253 rejects");
        // c87e4: either absent optional is compatible; both present must be equal.
        check(TahoeBeatCompatibility.timeSignatureCompatible(null, 4L), true, "outgoing unavailable");
        check(TahoeBeatCompatibility.timeSignatureCompatible(4L, null), true, "incoming unavailable");
        check(TahoeBeatCompatibility.timeSignatureCompatible(null, null), true, "both unavailable");
        check(TahoeBeatCompatibility.timeSignatureCompatible(4L, 4L), true, "equal");
        check(TahoeBeatCompatibility.timeSignatureCompatible(4L, 3L), false, "different");
        // D2-08 tempo pre-gate: unobserved -> null; !=1 segments or missing BPM -> true.
        var failIfCalled = (java.util.function.ToIntBiFunction<Double, Double>) (a, b) -> {
            throw new AssertionError("tempo relationship must not run when segmentCount != 1 or BPM missing");
        };
        if (TahoeBeatCompatibility.tempoPreGate(false, true, 1, 120.0, 120.0, failIfCalled) != null)
            throw new AssertionError("unobserved lead must remain null");
        if (TahoeBeatCompatibility.tempoPreGate(true, false, 1, 120.0, 120.0, failIfCalled) != null)
            throw new AssertionError("unobserved follow must remain null");
        check(TahoeBeatCompatibility.tempoPreGate(true, true, 0, 120.0, 120.0, failIfCalled), true, "0 segments -> true");
        check(TahoeBeatCompatibility.tempoPreGate(true, true, 2, 120.0, 120.0, failIfCalled), true, "2 segments -> true");
        check(TahoeBeatCompatibility.tempoPreGate(true, true, 1, null, 120.0, failIfCalled), true, "missing lead BPM -> true");
        check(TahoeBeatCompatibility.tempoPreGate(true, true, 1, 120.0, null, failIfCalled), true, "missing follow BPM -> true");
        check(TahoeBeatCompatibility.tempoPreGate(true, true, 1, 120.0, 120.0, (a, b) -> 1), true, "single segment compatible");
        check(TahoeBeatCompatibility.tempoPreGate(true, true, 1, 120.0, 85.0, (a, b) -> 252), false, "single segment incompatible");
        System.out.println("PASS: c87e4 time-signature equality/absence and c8d04 tempo low-byte rules");
    }
}
