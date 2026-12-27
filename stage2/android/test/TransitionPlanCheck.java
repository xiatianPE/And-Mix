package dev.amautomix.diagnostics;

import java.util.List;

/** Host checks for the frozen plan contract and the output↔song mapping. */
public final class TransitionPlanCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static void near(double actual, double expected, double tolerance, String label) {
        if (!(Math.abs(actual - expected) <= tolerance))
            throw new AssertionError(label + " expected=" + expected + " actual=" + actual);
    }

    private static TahoeDuration.ScheduleLane lane(double songStart, double songEnd, double rate) {
        double stretched = (songEnd - songStart) / rate;
        return new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(songStart, songEnd, 0, stretched, 0, stretched)));
    }

    public static void main(String[] args) {
        // Constant-rate inverse mapping.
        var constant = TahoeTimeMapping.of(10.0, 0.0, List.of(), 5.0);
        near(constant.songAt(2.0), 12.0, 1e-9, "constant forward");
        near(constant.outputAt(12.0), 2.0, 1e-9, "constant inverse");
        near(constant.rateAt(2.0), 1.0, 1e-9, "constant rate");
        require(!constant.ended(4.999), "not ended before window");
        require(constant.ended(5.0), "ended at window end");

        // Ramped mapping: round-trip across the ramp and outside it.
        var ramps = List.of(new TahoeDuration.RateRamp(10.0, 20.0, 1.0, 2.0));
        var ramped = TahoeTimeMapping.of(10.0, 0.0, ramps, 100.0);
        for (double song : new double[]{10.0, 12.5, 15.0, 20.0, 21.0}) {
            double output = ramped.outputAt(song);
            near(ramped.songAt(output), song, 1e-6, "round trip at song " + song);
        }
        near(ramped.outputAt(9.0), 0.0, 1e-12, "song before origin clamps to output origin");
        near(ramped.songAt(0.0), 10.0, 1e-12, "output origin maps to song origin");
        near(ramped.rateAt(0.0), 1.0, 1e-9, "rate at origin");
        near(ramped.rateAt(ramped.outputAt(15.0)), 1.5, 1e-6, "rate mid ramp");

        // Frozen Beat plan: geometry, rates, lane mapping.
        double outgoingRate = 1.1387;
        var outgoing = lane(100.0, 115.86, outgoingRate);
        var incoming = lane(16.34, 32.2, 1.0);
        var beat = new TahoeBeatMatchedPlan(8, 13, 17, 100_000_000L, 16_340_000L, 32_200_000L,
                outgoing, incoming, List.of(), List.of(),
                List.of(new TahoeDuration.RateRamp(100.0, 115.86, outgoingRate, outgoingRate)),
                List.of(new TahoeDuration.RateRamp(16.34, 32.2, 1.0, 1.0)));
        var plan = TahoeTransitionPlan.beat(beat, null, null);
        require(plan.algorithm() == TahoePolicySelector.Algorithm.BEAT_MATCHED, "beat algorithm");
        require(plan.style() == 8 && plan.lead() == 13 && plan.follow() == 17, "identity");
        near(plan.regions().outgoingStart(), 100.0, 1e-9, "outgoing start");
        near(plan.regions().incomingEnd(), 32.2, 1e-9, "incoming end");
        near(plan.outgoingOutputEnd(0.0), 15.86 / outgoingRate, 1e-6, "outgoing output span");
        var outMap = plan.outgoingMapping();
        near(outMap.songAt(100.0), 100.0, 1e-9, "outgoing origin maps to song origin");
        near(outMap.songAt(101.0), 100.0 + outgoingRate, 1e-6, "outgoing lane forward");
        near(outMap.rateAt(100.5), outgoingRate, 1e-9, "outgoing lane rate");
        require(outMap.ended(115.86), "outgoing lane ended");
        var inMap = plan.incomingMapping();
        near(inMap.songAt(16.34), 16.34, 1e-9, "incoming origin maps to song origin");
        near(inMap.songAt(17.34), 17.34, 1e-6, "incoming lane forward");
        near(inMap.rateAt(16.84), 1.0, 1e-9, "incoming lane rate");
        require(inMap.ended(32.2), "incoming lane ended");
        require(plan.describe().contains("style=8"), "plan description carries style");
        require(plan.equals(TahoeTransitionPlan.beat(beat, null, null)), "plan equality is stable");

        // Smart plan: no rates means unit mapping; regions bounded.
        var regions = new TahoeSmartCrossFade.StylingRegions(180.0, 192.0, 16.0, 31.86);
        var smart = TahoeTransitionPlan.smart(21, 22, 44, regions, List.of(), null, null);
        require(smart.algorithm() == TahoePolicySelector.Algorithm.SMART, "smart algorithm");
        near(smart.outgoingMapping().songAt(182.0), 182.0, 1e-9, "smart unit mapping");
        near(smart.outgoingMapping().songAt(2.0), 180.0, 1e-9, "smart clamps before origin");
        near(smart.pivot(), 16.0, 1e-9, "smart pivot is incoming start");
        boolean rejected = false;
        try {
            TahoeTransitionPlan.smart(1, 2, 44, new TahoeSmartCrossFade.StylingRegions(5, 4, 1, 2),
                    List.of(), null, null);
        } catch (IllegalArgumentException expected) {
            rejected = true;
        }
        require(rejected, "invalid regions rejected");

        System.out.println("PASS: frozen plan and time mapping round-trip, boundaries and lanes");
    }
}
