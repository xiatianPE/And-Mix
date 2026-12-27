package dev.amautomix.diagnostics;

public final class TahoeTransitionComplexityCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
    private static void near(double actual, double expected, String label) {
        if (Math.abs(actual - expected) > 1e-9)
            throw new AssertionError(label + " expected=" + expected + " actual=" + actual);
    }

    public static void main(String[] args) {
        near(TahoeTransitionComplexity.maxPreferred(59.999), 2.0, "short song preferred cap");
        near(TahoeTransitionComplexity.maxPreferred(60.0), 15.0, "60s threshold");
        near(TahoeTransitionComplexity.maxPreferred(240.0), 105.0, "long song preferred");
        near(TahoeTransitionComplexity.maxPreferred(0.5), 0.5, "tiny song preferred");
        near(TahoeTransitionComplexity.maxOutgoing(30.0), 30.0, "short outgoing");
        near(TahoeTransitionComplexity.maxOutgoing(120.0), 60.0, "long outgoing cap");
        near(TahoeTransitionComplexity.maxIncoming(30.0), 2.0, "short incoming");
        near(TahoeTransitionComplexity.maxIncoming(120.0), 45.0, "120s incoming");
        near(TahoeTransitionComplexity.maxIncoming(240.0), 60.0, "long incoming cap");

        require(TahoeTransitionComplexity.allowedMask(false, 0, 0) == 0xF,
                "non-spatial playback must allow all complexities");
        require(TahoeTransitionComplexity.allowedMask(true, 0, 2) == 1,
                "spatial low close-match is fallback-only");
        require(TahoeTransitionComplexity.allowedMask(true, 1, 2) == 9,
                "spatial close-match + high drift is beat-or-fallback");
        require(TahoeTransitionComplexity.allowedMask(true, 1, 1) == 1,
                "spatial close-match + low drift is fallback-only");
        require(TahoeTransitionComplexity.allowedMask(true, 2, 2) == 0xF,
                "spatial high confidence allows all");
        require(TahoeTransitionComplexity.allowedMask(true, 2, 1) == 1,
                "spatial high match + low drift is fallback-only");

        require(!TahoeTransitionComplexity.fitsPreferred(30.0, 0.0, 3.0),
                "short song preferred duration must reject > min(D,2)");
        require(TahoeTransitionComplexity.fitsPreferred(60.0, 0.0, 15.0),
                "60s preferred duration accepts (D-30)/2");
        require(TahoeTransitionComplexity.fitsOutgoing(120.0, 75.0, 120.0),
                "outgoing boundary start==D-pref accepted");
        require(!TahoeTransitionComplexity.fitsOutgoing(120.0, 74.9, 120.0),
                "outgoing boundary start<D-pref rejected");
        require(TahoeTransitionComplexity.fitsOutgoing(240.0, 135.0, 180.0),
                "outgoing boundary end==D-60 accepted");
        require(!TahoeTransitionComplexity.fitsOutgoing(240.0, 135.0, 179.9),
                "outgoing boundary end<D-60 rejected");
        require(TahoeTransitionComplexity.fitsIncoming(120.0, 0.0, 45.0),
                "incoming boundary end==maxPreferred accepted");
        require(!TahoeTransitionComplexity.fitsIncoming(120.0, 0.0, 45.1),
                "incoming boundary end>maxPreferred rejected");
        require(!TahoeTransitionComplexity.fitsIncoming(246.587, 37.84, 67.16),
                "Glamorous in=37.84..67.16 exceeds 60s cap");
        require(TahoeTransitionComplexity.fitsIncoming(246.587, 8.53, 37.84),
                "Glamorous in=8.53..37.84 fits 60s cap");
        require(TahoeTransitionComplexity.fitsPreferred(Double.NaN, 0.0, 100.0),
                "unknown duration is adapter uncertainty, not rejection");

        require(TahoeBeatRecipeSupport.recipeLength(8) == 8
                        && TahoeBeatRecipeSupport.recipeLength(9) == 8
                        && TahoeBeatRecipeSupport.recipeLength(12) == 16,
                "recipe lengths");
        require(TahoeBeatRecipeSupport.minimumCandidateBars() == 16,
                "dynamic minBars is max(active style bar counts)");
        var diagnostic = TahoeBeatRecipeSupport.diagnosticBarCounts();
        require(diagnostic.contains(4) && diagnostic.contains(8) && diagnostic.contains(16),
                "diagnostic bar counts derive from active styles");
        System.out.println("PASS: 25G83 duration gate, non-spatial all-complexities, dynamic minBars");
    }
}
