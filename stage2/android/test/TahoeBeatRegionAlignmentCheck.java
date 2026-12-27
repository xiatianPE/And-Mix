package dev.amautomix.diagnostics;

import java.util.List;

/** Regression for the .252 Style 8/9 execution-region regression.
 *
 *  <p>The candidate generator may hand back a 16-bar search window; the Style 8
 *  and Style 9 recipes are authored for the 8-bar prepared span. Executing the
 *  raw window doubles every relative HP/LP ramp, so the lane reaches the
 *  hand-off while HP is still above LP (a band-stop). Style 12 keeps its
 *  16-beat shifted region.
 */
public final class TahoeBeatRegionAlignmentCheck {
    private static final int CHANNELS = 2;

    public static void main(String[] args) {
        // 13>17: raw 16-bar window 16.34..37.67, prepared 8-bar 27.0..37.67.
        var prepared = new TahoeDuration.Candidate(81, 27.00, 20, 113, 37.67, 28);
        var raw16 = new TahoeDuration.Candidate(49, 16.34, 12, 113, 37.67, 28);
        require(TahoeBeatRegionAlignment.executed(8, prepared, null) == prepared,
                "Style 8 must execute the prepared 8-bar region");
        require(TahoeBeatRegionAlignment.executed(9, prepared, null) == prepared,
                "Style 9 must execute the prepared 8-bar region");
        require(TahoeBeatRegionAlignment.executed(8, prepared, null).start() == 27.00,
                "Style 8 region start " + prepared.start());
        require(span(prepared) < span(raw16),
                "prepared span must be shorter than the raw 16-bar candidate");

        // 28>31: prepared 22.5..38.5 (8 bars); raw candidate starts at 6.5.
        var prepared28 = new TahoeDuration.Candidate(49, 22.50, 12, 113, 38.50, 28);
        var raw28 = new TahoeDuration.Candidate(1, 6.50, 0, 113, 38.50, 28);
        require(TahoeBeatRegionAlignment.executed(8, prepared28, null) == prepared28,
                "28>31 Style 8 must execute the prepared region");
        require(prepared28.start() == 22.50, "28>31 prepared start");

        // Style 12 owns the independent 16-beat shifted window.
        var twelve = new TahoeDuration.Candidate(65, 8.53, 16, 129, 37.84, 32);
        require(TahoeBeatRegionAlignment.executed(12, prepared, twelve) == twelve,
                "Style 12 must keep its shifted 16-bar region");
        require(span(twelve) > span(prepared), "Style 12 span must stay larger");

        // Hand-off must land after the relative filter ramp closes for Style 8.
        handoff("13>17", prepared, 12.16, 1.0, 1.0);
        handoff("28>31", prepared28, 15.01, 1.0, 0.75); // Style 9 relative end
        // Negative control: the raw 16-bar window hands off inside HP>LP.
        require(!opens(raw16, 12.16, 1.0), "raw 16-bar window must stay band-stopped");
        require(!opens(raw28, 15.01, 0.75), "raw 28>31 window must stay band-stopped");
        System.out.println("PASS: Style 8/9 execute the prepared 8-bar region; Style 12 keeps 16 bars");
    }

    private static void handoff(String pair, TahoeDuration.Candidate region,
                                double outgoingWindow, double incomingRate, double relativeEnd) {
        double handoffSong = region.start() + outgoingWindow * incomingRate;
        double effectEnd = region.start() + span(region) * relativeEnd;
        require(handoffSong >= effectEnd - 1e-9,
                pair + " hand-off " + handoffSong + " before filter end " + effectEnd);
        require(opens(region, outgoingWindow, relativeEnd), pair + " filter must be open at hand-off");
    }

    /** Style 8 = HP ease-out-2 20000->10 and LP ease-in-4 1200->20000 over 0..1. */
    private static boolean opens(TahoeDuration.Candidate region, double outgoingWindow,
                                 double relativeEnd) {
        double handoffSong = region.start() + outgoingWindow * 1.0;
        double x = (handoffSong - region.start()) / span(region);
        x = Math.max(0, Math.min(1, x));
        double hp = 20000 + (10 - 20000) * (1 - (1 - x) * (1 - x));
        double lp = 1200 + (20000 - 1200) * Math.pow(x, 4);
        if (x >= relativeEnd) { hp = 10; lp = 20000; }
        return hp <= 20.0 && lp >= 19000.0 && hp <= lp;
    }

    private static double span(TahoeDuration.Candidate candidate) {
        return candidate.end() - candidate.start();
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
