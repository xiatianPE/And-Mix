package dev.amautomix.diagnostics;

/** Beat-specific original c8470 gate over c9444 (acousticness) and c94d0
 * (danceability). Component semantics only; the original witness calls are
 * not executed here. */
public final class BeatPreferenceCheck {
    private static void eq(Boolean actual, Boolean expected, String label) {
        if (!java.util.Objects.equals(actual, expected))
            throw new AssertionError(label + " actual=" + actual + " expected=" + expected);
    }
    private static TahoeMusicalInput input(boolean acousticKnown, Double acoustic,
                                           boolean danceKnown, Double dance) {
        return new TahoeMusicalInput(TahoeMusicalInput.ABSENT_TONALITY, null,
                acousticKnown, acoustic, danceKnown, dance);
    }
    public static void main(String[] args) {
        // c9444: absent passes; inside [0.85,1.0] rejects; NaN rejects.
        eq(TahoeMusicalInput.acousticnessPreference(true, null), true, "acoustic absent");
        eq(TahoeMusicalInput.acousticnessPreference(false, null), null, "acoustic unresolved");
        eq(TahoeMusicalInput.acousticnessPreference(true, 0.0), true, "acoustic 0");
        eq(TahoeMusicalInput.acousticnessPreference(true, 0.8499999999999999), true, "acoustic below");
        eq(TahoeMusicalInput.acousticnessPreference(true, 0.85), false, "acoustic lower bound");
        eq(TahoeMusicalInput.acousticnessPreference(true, 1.0), false, "acoustic upper bound");
        eq(TahoeMusicalInput.acousticnessPreference(true, 1.0000000000000002), true, "acoustic above");
        eq(TahoeMusicalInput.acousticnessPreference(true, Double.NaN), false, "acoustic NaN");
        eq(TahoeMusicalInput.acousticnessPreference(true, Double.POSITIVE_INFINITY), true, "acoustic +inf");
        eq(TahoeMusicalInput.acousticnessPreference(true, Double.NEGATIVE_INFINITY), true, "acoustic -inf");
        // c94d0: absent passes; below 0.3 rejects; NaN passes (unordered).
        eq(TahoeMusicalInput.danceabilityPreference(true, null), true, "dance absent");
        eq(TahoeMusicalInput.danceabilityPreference(false, null), null, "dance unresolved");
        eq(TahoeMusicalInput.danceabilityPreference(true, 0.29999999999999993), false, "dance below");
        eq(TahoeMusicalInput.danceabilityPreference(true, 0.3), true, "dance lower bound");
        eq(TahoeMusicalInput.danceabilityPreference(true, 1.0), true, "dance upper bound");
        eq(TahoeMusicalInput.danceabilityPreference(true, 1.0000000000000002), false, "dance above");
        eq(TahoeMusicalInput.danceabilityPreference(true, Double.NaN), true, "dance NaN");
        eq(TahoeMusicalInput.danceabilityPreference(true, Double.NEGATIVE_INFINITY), false, "dance -inf");
        eq(TahoeMusicalInput.danceabilityPreference(true, Double.POSITIVE_INFINITY), false, "dance +inf");
        // c8470 conjunction: both lanes, unknown does not grant or deny.
        var known = input(true, 0.5, true, 0.5);
        eq(TahoeMusicalInput.beatPreference(known, known), true, "both pass");
        eq(TahoeMusicalInput.beatPreference(known, null), null, "missing lane");
        eq(TahoeMusicalInput.beatPreference(null, known), null, "missing lead");
        var acousticFail = input(true, 0.9, true, 0.5);
        eq(TahoeMusicalInput.beatPreference(known, acousticFail), false, "known fail dominates");
        var acousticUnknown = input(false, 0.9, true, 0.5);
        eq(TahoeMusicalInput.beatPreference(known, acousticUnknown), null, "unknown not fail");
        var danceFail = input(true, 0.5, true, 0.1);
        eq(TahoeMusicalInput.beatPreference(danceFail, known), false, "dance fail");
        var absent = input(true, null, true, null);
        eq(TahoeMusicalInput.beatPreference(absent, absent), true, "absent passes");
        System.out.println("PASS: original Beat acousticness/danceability gates and unknown-vs-absent conjunction");
    }
}
