package dev.amautomix.diagnostics;

import java.util.List;

/** Host checks for the transition plan -> lane timeline conversion. */
public final class LanePlanBuilderCheck {
    private static final int RATE = 48_000;

    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static void close(double actual, double expected, double tolerance, String label) {
        require(Math.abs(actual - expected) <= tolerance,
                label + " actual=" + actual + " expected=" + expected);
    }

    private static TahoeBeatMatchedPlan plan(TahoeDuration.StyleEightGain outgoing,
                                             TahoeDuration.StyleEightGain incoming) {
        return plan(List.of(outgoing, incoming));
    }

    private static TahoeBeatMatchedPlan plan(List<TahoeDuration.StyleEightGain> gains) {
        var outgoingLane = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(0, 1, 0, 1, 0, 1)));
        var incomingLane = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(0, 1, 0, 1, 0, 1)));
        return new TahoeBeatMatchedPlan(8, 1, 2, 0, 0, 1_000_000,
                outgoingLane, incomingLane,
                gains, List.of());
    }

    public static void main(String[] args) {
        if (args.length > 0) System.load(args[0]);

        var outgoingGain = new TahoeDuration.StyleEightGain(0,
                List.of(new TahoeDuration.GainRamp(0, 2, 1f, 0f)));
        var incomingGain = new TahoeDuration.StyleEightGain(1,
                List.of(new TahoeDuration.GainRamp(0, 2, 0f, 1f)));
        var plan = plan(outgoingGain, incomingGain);

        // Outgoing lane mid-song: anchor is 1 s in, fade spans 2 s from there.
        long anchor = RATE;
        var outgoing = TahoeLanePlanBuilder.build(plan, 0, anchor, RATE, 100.0);
        require(outgoing != null, "outgoing timeline");
        require(outgoing.startFrame() == anchor, "outgoing start frame " + outgoing.startFrame());
        long outgoingTransitionEnd = anchor + 2L * RATE;
        require(outgoing.endFrame() == outgoingTransitionEnd + RATE / 10,
                "outgoing release frame " + outgoing.endFrame());
        close(outgoing.at(anchor).gain(), 1.0, 1e-6, "outgoing gain start");
        close(outgoing.at(anchor + RATE).gain(), 0.5, 1e-6, "outgoing gain mid");
        close(outgoing.at(outgoingTransitionEnd).gain(), 0.0, 1e-6, "outgoing gain end");
        close(outgoing.at(anchor + RATE / 2).gain(), 0.75, 1e-6, "outgoing gain quarter");
        close(outgoing.at(anchor + 10_000).lowPass(), 0, 1e-9, "outgoing low-pass off");
        close(outgoing.at(anchor + 10_000).highPass(), 0, 1e-9, "outgoing high-pass off");

        // Incoming lane starts at the transition: anchor 0, its own song base.
        var incoming = TahoeLanePlanBuilder.build(plan, 1, 0, RATE, 5.0);
        require(incoming != null, "incoming timeline");
        require(incoming.startFrame() == 0, "incoming start frame");
        require(incoming.endFrame() == 2L * RATE + RATE / 10,
                "incoming release frame " + incoming.endFrame());
        close(incoming.at(0).gain(), 0.0, 1e-6, "incoming gain start");
        close(incoming.at(RATE).gain(), 0.5, 1e-6, "incoming gain mid");
        close(incoming.at(2L * RATE).gain(), 1.0, 1e-6, "incoming gain end");

        // A lane without gain or effects produces nothing to arm.
        var outgoingOnly = plan(List.of(outgoingGain));
        require(TahoeLanePlanBuilder.build(outgoingOnly, 1, 0, RATE, 0) == null,
                "empty lane must not arm");

        // A reconfigure at a new sink rate must preserve the song-time window.
        // This is the builder half of the configure() re-projection: the same
        // transition second lands on a frame scaled by the new output rate.
        int rate44 = 44_100;
        int rate48 = 48_000;
        var at44 = TahoeLanePlanBuilder.build(plan, 0, 0, rate44, 0.0);
        var at48 = TahoeLanePlanBuilder.build(plan, 0, 0, rate48, 0.0);
        require(at44 != null && at48 != null, "reconfigure timelines");
        close(at44.at(rate44).gain(), at48.at(rate48).gain(), 1e-9, "reconfigure gain 1s");
        close(at44.at(rate44 / 2).gain(), at48.at(rate48 / 2).gain(), 1e-9, "reconfigure gain 0.5s");
        require(at44.endFrame() == 2L * rate44 + rate44 / 10, "reconfigure 44.1k end");
        require(at48.endFrame() == 2L * rate48 + rate48 / 10, "reconfigure 48k end");

        // Invalid inputs are rejected rather than guessed.
        require(TahoeLanePlanBuilder.build(plan, 0, -1, RATE, 0) == null, "negative anchor");
        require(TahoeLanePlanBuilder.build(plan, 0, 0, 0, 0) == null, "zero rate");
        require(TahoeLanePlanBuilder.build(null, 0, 0, RATE, 0) == null, "null plan");
        require(TahoeLanePlanBuilder.build(plan, 2, 0, RATE, 0) == null, "invalid lane");

        // Phase 2 DSP keys are song frames. A slower incoming rate must not
        // stretch the filter window into output time; the final key has to
        // reach the authored song end (HP 10 Hz, LP 20 kHz).
        double songStart = 15.858;
        double songEnd = 30.628;
        var dspPlan = new TahoeTransitionPlan(TahoePolicySelector.Algorithm.BEAT_MATCHED, 8,
                1, 2,
                new TahoeTransitionPlan.Regions(0.0, 1.0, songStart, songEnd),
                new TahoeTransitionPlan.Endpoints(0, 0, 0),
                List.of(), List.of(), List.of(),
                List.of(
                        new TahoeDuration.StyleEightEffect(1, 1, 0, songStart, songEnd, 1_200, 20_000),
                        new TahoeDuration.StyleEightEffect(1, 2, 0, songStart, songEnd, 20_000, 10)),
                List.of(), null, null, songStart, 0);
        long dspAnchor = Math.round(songStart * RATE);
        var dsp = TahoeLanePlanBuilder.buildDsp(dspPlan, 1, dspAnchor, RATE, songStart);
        require(dsp != null, "dsp timeline");
        long expectedDspEnd = dspAnchor
                + (long) Math.ceil((songEnd - songStart) * RATE);
        require(dsp.endFrame() == expectedDspEnd,
                "dsp end must use song frames: " + dsp.endFrame() + " != " + expectedDspEnd);
        var dspEnd = dsp.at(Math.round(songEnd * RATE));
        close(dspEnd.highPass(), 10.0, 0.1, "dsp final high-pass");
        close(dspEnd.lowPass(), 20_000.0, 1.0, "dsp final low-pass");

        // D6-07: duplicate automation schedules on the same parameter window must be rejected.
        var dupPlan = new TahoeTransitionPlan(TahoePolicySelector.Algorithm.BEAT_MATCHED, 8,
                1, 2,
                new TahoeTransitionPlan.Regions(0.0, 1.0, songStart, songEnd),
                new TahoeTransitionPlan.Endpoints(0, 0, 0),
                List.of(), List.of(), List.of(),
                List.of(
                        new TahoeDuration.StyleEightEffect(1, 1, 0, songStart, songEnd, 1_200, 20_000),
                        new TahoeDuration.StyleEightEffect(1, 1, 0, songStart, songEnd, 500, 10_000)),
                List.of(), null, null, songStart, 0);
        require(TahoeLanePlanBuilder.buildDsp(dupPlan, 1, dspAnchor, RATE, songStart) == null,
                "D6-07 duplicate parameter window must return null");

        System.out.println("PASS: lane plan builder anchors, gain ramps, song-frame DSP, rate re-projection and empty lanes");
    }
}
