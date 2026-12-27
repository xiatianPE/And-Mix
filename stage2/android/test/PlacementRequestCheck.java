package dev.amautomix.diagnostics;

/** A repeated identical submission must not invalidate computed policy results,
 * and a millisecond-level refresh of the same transition must be treated as the
 * same occurrence. */
public final class PlacementRequestCheck {
    private static PlacementRequest request(long sequence, long epoch, long time, Object holder, Long duration) {
        return new PlacementRequest(sequence, epoch, time, duration, 185_550_657L,
                "controller", "lead", "follow", holder, "followHolder");
    }
    public static void main(String[] args) {
        Object holder = new Object();
        var first = request(1, 7, 140_016_326L, holder, 190_380_408L);
        var duplicate = request(2, 7, 140_016_326L, holder, 190_380_408L);
        if (!first.sameOccurrence(duplicate))
            throw new AssertionError("identical duplicate submission must keep the existing placement");
        if (first.sameOccurrence(request(3, 7, 140_016_327L, holder, 190_380_408L)))
            throw new AssertionError("different current time is a new placement");
        if (first.sameOccurrence(request(4, 7, 140_016_326L, new Object(), 190_380_408L)))
            throw new AssertionError("different holder occurrence is a new placement");
        if (first.sameOccurrence(request(5, 7, 140_016_326L, holder, null)))
            throw new AssertionError("missing observed duration is not the same placement");
        if (first.sameOccurrence(null))
            throw new AssertionError("null prior is not a duplicate");

        // Observed on-device: the same transition probed twice ~11-16ms apart,
        // sometimes under a newer planning epoch.
        var refreshed = request(6, 8, 140_016_338L, holder, 190_380_408L);
        if (!first.refreshedOccurrence(refreshed, 100_000L))
            throw new AssertionError("millisecond refresh with a newer epoch must keep the occurrence");
        if (first.sameOccurrence(refreshed))
            throw new AssertionError("refresh is not an identical submission");
        if (first.refreshedOccurrence(request(7, 7, 140_116_327L, holder, 190_380_408L), 100_000L))
            throw new AssertionError("a 100ms shift is a new placement");
        if (first.refreshedOccurrence(request(8, 7, 140_016_338L, new Object(), 190_380_408L), 100_000L))
            throw new AssertionError("a different holder is a new placement");
        if (first.refreshedOccurrence(null, 100_000L))
            throw new AssertionError("null prior cannot be a refresh");
        System.out.println("PASS: duplicate placement submissions preserve the existing policy occurrence");
    }
}
