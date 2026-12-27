package dev.amautomix.diagnostics;

/** Default Beat compatibility gates decoded from c87e4/c8d04.
 *
 * c87e4 (time signature): compatible when either first time signature is
 * unavailable, otherwise the two encoded first time signatures must be equal.
 * c8d04 (tempo): the original calls the already-ported tempo relationship
 * helper and accepts any relationship whose low byte is <= 0xfb; 0xfc
 * (AM_APPLE_TEMPO_INCOMPATIBLE) rejects. Callers must supply resolved values
 * or null for an observed absent optional, never a guessed default. */
final class TahoeBeatCompatibility {
    static final int TEMPO_INCOMPATIBLE = 252;
    static final int TEMPO_MASK = 0xff;

    static boolean tempoCompatible(int relationship) {
        return (relationship & TEMPO_MASK) <= 0xfb;
    }

    static Boolean timeSignatureCompatible(Long outgoing, Long incoming) {
        if (outgoing == null || incoming == null) return Boolean.TRUE;
        return outgoing.equals(incoming);
    }

    /** 25G83 0x27ece1a14 / 26B131 0x2b5ea1520 tempo pre-gate:
     *  returns null while either song's tempo observation has not arrived;
     *  returns TRUE when outgoing has != 1 tempo segment or either first BPM is
     *  unavailable; otherwise checks {@link #tempoCompatible(int)} on the
     *  expanded (0.287) tempo relationship. */
    static Boolean tempoPreGate(boolean leadObserved, boolean followObserved,
                                int leadSegmentCount, Double leadFirstBpm,
                                Double followFirstBpm,
                                java.util.function.ToIntBiFunction<Double, Double> expandedRelationship) {
        if (!leadObserved || !followObserved) return null;
        if (leadSegmentCount != 1 || leadFirstBpm == null || followFirstBpm == null) {
            return Boolean.TRUE;
        }
        return tempoCompatible(expandedRelationship.applyAsInt(leadFirstBpm, followFirstBpm));
    }

    private TahoeBeatCompatibility() {}
}
