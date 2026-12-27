package dev.amautomix.diagnostics;

public final class TahoeRegionTransformCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        require(TahoeRegionTransform.kindFor(0) == TahoeRegionTransform.Kind.DOUBLED,
                "multiplier 0 is Doubled");
        require(TahoeRegionTransform.kindFor(1) == TahoeRegionTransform.Kind.COPY,
                "multiplier 1 is Copy");
        require(TahoeRegionTransform.kindFor(2) == TahoeRegionTransform.Kind.HALVED,
                "multiplier 2 is Halved");
        require(TahoeRegionTransform.kindFor(-1) == null, "unknown multiplier rejected");
        for (int multiplier = 0; multiplier <= 2; multiplier++) {
            require(TahoeRegionTransform.kindFor(multiplier) != TahoeRegionTransform.Kind.TRUNCATED,
                    "Scaled branch never emits Truncated");
        }

        var candidate = new TahoeDuration.Candidate(1, 1.0, 0, 9, 5.0, 4);
        var prepared = new TahoeDuration.PreparedBeatPair(candidate, candidate);
        var truncated = TahoeRegionTransform.truncated(prepared, 1);
        require(truncated != null
                        && truncated.kind() == TahoeRegionTransform.Kind.TRUNCATED
                        && truncated.multiplier() == 1
                        && truncated.candidate() == candidate,
                "Truncated is an independent transform");
        require(TahoeRegionTransform.truncated(prepared, -1) == null,
                "Truncated rejects an invalid multiplier");
        System.out.println("PASS: Scaled Doubled/Copy/Halved mutual exclusion and independent Truncated");
    }
}
