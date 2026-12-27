package dev.amautomix.diagnostics;

/** Host checks for the Song.Context decision rule: unknown defers, known absence
 *  and known presence both proceed but stay distinguishable. */
public final class BeatContextPolicyCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        var previous = new TahoeSmartClockPlan.PlaybackEndState(12.5, 11.0);

        require(TahoeBeatContextPolicy.decide(false, null) == TahoeBeatContextPolicy.Decision.DEFER,
                "unknown without state must defer");
        require(TahoeBeatContextPolicy.decide(false, previous) == TahoeBeatContextPolicy.Decision.DEFER,
                "unknown with stale state must defer");
        require(TahoeBeatContextPolicy.decide(true, null) == TahoeBeatContextPolicy.Decision.ABSENT,
                "known absence is a valid input");
        require(TahoeBeatContextPolicy.decide(true, previous) == TahoeBeatContextPolicy.Decision.PRESENT,
                "known presence carries the end state");
        require(TahoeBeatContextPolicy.Decision.ABSENT != TahoeBeatContextPolicy.Decision.DEFER,
                "absence must not be treated as unknown");

        System.out.println("PASS: beat context decision defers unknown and distinguishes absence");
    }
}
