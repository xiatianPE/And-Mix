package dev.amautomix.diagnostics;

import java.util.List;

/** Phase 2 host check: 25G83 window and gain mapping without Android. */
public final class TahoeNativeWindowBridgeCheck {
    public static void main(String[] args) {
        smartOverlap();
        smartEaseIn();
        smartNonZeroIncomingStart();
        smartTailHold();
        beatEight();
        beatNineIncomingWindow();
        beatEightShiftedIncomingWindow();
        beatEightSongTimeProjection();
        beatTwelveDelayedEntrance();
        beatTwelveFullWindowReset();
        deadAir();
        fallback();
        core27Style18NoFakeOutGain();
        System.out.println("PASS: native window bridge windows, unity lanes and Beat/Smart/DeadAir/Fallback gain curves");
    }

    private static void smartOverlap() {
        var plan = plan(TahoePolicySelector.Algorithm.SMART, 3, 10.0, 20.0,
                List.of(), List.of());
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w != null, "smart window");
        require(w.outStartUs() == 10_000_000, "smart out start");
        require(w.outDurationUs() == 10_000_000, "smart out duration");
        require(w.inStartUs() == 10_000_000, "smart in start");
        require(w.inDurationUs() == 10_000_000, "smart in duration");
        require(w.secondTrackOffsetUs() == 10_000_000, "smart offset");
        require(TahoeNativeWindowBridge.gain(plan, 0, 1.0) == 1f, "smart outgoing unity");
        require(TahoeNativeWindowBridge.gain(plan, 1, 1.0) == 1f, "smart 3 incoming unity");
        require(Float.isNaN(TahoeNativeWindowBridge.gain(plan, 1, 11.0)), "smart 3 outside");
    }

    private static void smartEaseIn() {
        var gain = new TahoeDuration.SmartAutomation(1, 0, 64, 10.0, 12.0, 0.0, 1.0);
        var plan = plan(TahoePolicySelector.Algorithm.SMART, 44, 10.0, 20.0,
                List.of(), List.of(gain));
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w.inStartUs() == 10_000_000, "smart 44 in start");
        require(w.inDurationUs() == 2_000_000, "smart 44 in duration");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.0) - 0f) < 1e-6, "smart 44 start");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.5) - 0.5f) < 1e-6, "smart 44 quarter sqrt(0.25)");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 1.0) - (float) Math.sqrt(0.5)) < 1e-6, "smart 44 mid sqrt(0.5)");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 2.0) - 1f) < 1e-6, "smart 44 end");
        require(TahoeNativeWindowBridge.gain(plan, 0, 5.0) == 1f, "smart 44 outgoing unity");
    }

    private static void smartNonZeroIncomingStart() {
        var gain = new TahoeDuration.SmartAutomation(1, 0, 64, 49.0, 51.0, 0.0, 1.0);
        var plan = planRanges(TahoePolicySelector.Algorithm.SMART, 44,
                228.37, 235.70, 49.0, 56.33, List.of(), List.of(gain));
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w != null, "smart non-zero incoming window");
        require(w.inStartUs() == 228_370_000L, "smart non-zero in start " + w.inStartUs());
        require(w.inDurationUs() == 2_000_000L, "smart non-zero in duration " + w.inDurationUs());
        require(w.secondTrackOffsetUs() == 228_370_000L,
                "smart non-zero offset " + w.secondTrackOffsetUs());
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.0) - 0f) < 1e-6,
                "smart non-zero gain start");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.5) - 0.5f) < 1e-6,
                "smart non-zero gain quarter sqrt(0.25)");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 1.0) - (float) Math.sqrt(0.5)) < 1e-6,
                "smart non-zero gain mid sqrt(0.5)");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 2.0) - 1f) < 1e-6,
                "smart non-zero gain end");
    }

    private static void smartTailHold() {
        var plan = plan(TahoePolicySelector.Algorithm.SMART, 33, 10.0, 20.0,
                List.of(), List.of());
        // The active window already returns unity for lane 0.
        require(TahoeNativeWindowBridge.gain(plan, 0, 10.0, true) == 1f,
                "smart tail outgoing unity in window");
        // Past window + 0.005 s the tail hold keeps lane 0 at unity.
        require(TahoeNativeWindowBridge.gain(plan, 0, 10.006, true) == 1f,
                "smart tail outgoing unity after window");
        require(Float.isNaN(TahoeNativeWindowBridge.gain(plan, 0, 10.006, false)),
                "smart without tail hold must expire");
        // The hold never changes lane 1 or a Beat outgoing lane.
        require(Float.isNaN(TahoeNativeWindowBridge.gain(plan, 1, 10.006, true)),
                "smart tail hold must not touch lane 1");
        var beat = new TahoeDuration.StyleEightGain(0,
                List.of(new TahoeDuration.GainRamp(0.0, 1.0, 1f, 0f)));
        var beatPlan = plan(TahoePolicySelector.Algorithm.BEAT_MATCHED, 8, 10.0, 20.0,
                List.of(beat), List.of());
        require(Float.isNaN(TahoeNativeWindowBridge.gain(beatPlan, 0, 1.006, true)),
                "tail hold must not affect Beat");
    }

    private static void beatEight() {
        var out = new TahoeDuration.StyleEightGain(0,
                List.of(new TahoeDuration.GainRamp(11.86, 12.16, 1f, 0f)));
        var in = new TahoeDuration.StyleEightGain(1,
                List.of(new TahoeDuration.GainRamp(0.0, 0.3, 0f, 1f)));
        var plan = plan(TahoePolicySelector.Algorithm.BEAT_MATCHED, 8, 100.0, 110.0,
                List.of(out, in), List.of());
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w.outStartUs() == 111_860_000, "beat out start");
        require(w.outDurationUs() == 300_000, "beat out duration");
        require(w.inStartUs() == 100_000_000, "beat in start");
        require(w.inDurationUs() == 300_000, "beat in duration");
        require(w.secondTrackOffsetUs() == 100_000_000, "beat offset");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 0, 11.86) - 1f) < 1e-6, "beat out start");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 0, 12.01) - 0.5f) < 1e-6, "beat out mid");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 0, 12.16) - 0f) < 1e-6, "beat out end");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.0) - 0f) < 1e-6, "beat in start");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.15) - 0.5f) < 1e-6, "beat in mid");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.30) - 1f) < 1e-6, "beat in end");
        require(Float.isNaN(TahoeNativeWindowBridge.gain(plan, 0, 1.0)), "beat out outside");
    }

    private static void beatNineIncomingWindow() {
        var out = new TahoeDuration.StyleEightGain(0,
                List.of(new TahoeDuration.GainRamp(14.71, 15.01, 1f, 0f)));
        var in = new TahoeDuration.StyleEightGain(1,
                List.of(new TahoeDuration.GainRamp(0.0, 0.3, 0f, 1f)));
        var plan = planRanges(TahoePolicySelector.Algorithm.BEAT_MATCHED, 9,
                173.43, 188.44, 2.5, 18.5, List.of(out, in));
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w.outStartUs() == 188_140_000, "beat9 out start " + w.outStartUs());
        require(w.outDurationUs() == 300_000, "beat9 out duration");
        require(w.inStartUs() == 173_430_000, "beat9 in start " + w.inStartUs());
        require(w.inDurationUs() == 300_000, "beat9 in duration");
        require(w.secondTrackOffsetUs() == 173_430_000, "beat9 offset");
    }

    private static void beatEightShiftedIncomingWindow() {
        var out = new TahoeDuration.StyleEightGain(0,
                List.of(new TahoeDuration.GainRamp(11.86, 12.16, 1f, 0f)));
        var in = new TahoeDuration.StyleEightGain(1,
                List.of(new TahoeDuration.GainRamp(0.0, 0.3, 0f, 1f)));
        var plan = planRanges(TahoePolicySelector.Algorithm.BEAT_MATCHED, 8,
                198.26, 210.42, 16.34, 27.0, List.of(out, in));
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w.outStartUs() == 210_120_000, "beat8 out start " + w.outStartUs());
        require(w.inStartUs() == 198_260_000, "beat8 in start " + w.inStartUs());
        require(w.inDurationUs() == 300_000, "beat8 in duration");
    }

    /** End-to-end: the beat clock compresses 1→2 to rate 1.14/0.938, but the
     *  native window must stay at the 25G83 song positions (210.120+0.300,
     *  198.632+0.300). */
    private static void beatEightSongTimeProjection() {
        var outgoing = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(198.26, 210.42, 0, 10.67, 0.0, 10.67)));
        var incoming = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(5.67, 16.34, 0, 11.74, 0.372, 12.112)));
        var probe = new TahoeDuration.ScheduleProbe(0, outgoing, incoming);
        var effects = List.of(
                new TahoeDuration.StyleEightEffect(0, 0, 0, 210.12, 210.42, 1.0, 0.0),
                new TahoeDuration.StyleEightEffect(1, 0, 0, 5.67, 5.97, 0.0, 1.0));
        var gains = TahoeDuration.projectStyleEightGain(effects, probe);
        require(gains.size() == 2, "song-time gains");
        require(Math.abs(gains.get(0).start() - 11.86) < 1e-9,
                "outgoing song delta " + gains.get(0).start());
        require(Math.abs(gains.get(0).end() - 12.16) < 1e-9,
                "outgoing song end " + gains.get(0).end());
        double expectedInStart = 0.372 * (12.16 / 10.67);
        double expectedInEnd = (0.372 + 0.3 * (11.74 / 10.67)) * (12.16 / 10.67);
        require(Math.abs(gains.get(1).start() - expectedInStart) < 1e-9,
                "incoming song delta " + gains.get(1).start());
        require(Math.abs(gains.get(1).end() - expectedInEnd) < 1e-9,
                "incoming song end " + gains.get(1).end());
        var plan = planRanges(TahoePolicySelector.Algorithm.BEAT_MATCHED, 8,
                198.26, 210.42, 5.67, 16.34, gains);
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w.outStartUs() == 210_120_000, "song-time out start " + w.outStartUs());
        require(w.outDurationUs() == 300_000, "song-time out duration " + w.outDurationUs());
        require(w.inStartUs() == Math.round((198.26 + expectedInStart) * 1_000_000),
                "song-time in start " + w.inStartUs());
        require(w.inDurationUs() == Math.round((expectedInEnd - expectedInStart) * 1_000_000),
                "song-time in duration " + w.inDurationUs());
    }

    private static void beatTwelveDelayedEntrance() {
        var outgoing = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(136.99, 146.664, 0, 10, 0, 10),
                new TahoeDuration.ScheduleStep(146.664, 155.664, 10, 20, 10, 20),
                new TahoeDuration.ScheduleStep(155.664, 170.97, 20, 39.046611, 20, 39.046611)));
        var incoming = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(11.53, 34.12, 0, 21.43, 17.616611, 39.046611)));
        var beat = new TahoeBeatMatchedPlan(12, 1, 2, 136_990_000, 11_530_000, 34_120_000,
                outgoing, incoming, List.of(), List.of(), TahoeStepSchedule.steppedRamps(outgoing), List.of());
        var plan = TahoeTransitionPlan.beat(beat, null, null);
        var w = TahoeNativeWindowBridge.windowFor(plan);

        require(w.outStartUs() == beat.leadStartUs(), "style 12 outgoing still pre-arms at the start");
        require(w.secondTrackOffsetUs() == 153_518_950, "style 12 delayed offset " + w.secondTrackOffsetUs());
        require(w.secondTrackOffsetUs() == Math.round(
                outgoing.songTimeAtTransitionTime(incoming.transitionStart()) * 1_000_000),
                "native offset agrees with the entrance hook");
        require(outgoing.songTimeAtTransitionTime(-1) == outgoing.songStart(), "inverse lower clamp");
        require(outgoing.songTimeAtTransitionTime(10) == 146.664, "inverse at the step boundary");
        require(outgoing.songTimeAtTransitionTime(40) == outgoing.songEnd(), "inverse upper clamp");
        require(incoming.songTimeAtTransitionTime(10) == incoming.songStart(), "inverse delayed lower clamp");
        for (double song : new double[]{136.99, 140, 146.664, 149, 160, 170.97}) {
            require(Math.abs(outgoing.songTimeAtTransitionTime(outgoing.transitionTimeAtSongTime(song)) - song)
                    < 1e-9, "schedule round trip at " + song);
        }

        var probe = new TahoeDuration.ScheduleProbe(0, outgoing, incoming);
        double inGainStart = 11.53 + (34.12 - 11.53) * 0.25;
        var gains = TahoeDuration.projectStyleEightGain(List.of(
                new TahoeDuration.StyleEightEffect(1, 0, 0, inGainStart, inGainStart + 0.3, 0.0, 1.0)), probe);
        require(gains.size() == 1, "style 12 incoming gain");
        double expectedSong = outgoing.songTimeAtTransitionTime(incoming.transitionTimeAtSongTime(inGainStart));
        var gainBeat = new TahoeBeatMatchedPlan(12, 1, 2, 136_990_000, 11_530_000, 34_120_000,
                outgoing, incoming, gains, List.of(), TahoeStepSchedule.steppedRamps(outgoing), List.of());
        var gainWindow = TahoeNativeWindowBridge.windowFor(TahoeTransitionPlan.beat(gainBeat, null, null));
        require(gainWindow.inStartUs() == Math.round(expectedSong * 1_000_000),
                "style 12 incoming gain start " + gainWindow.inStartUs());
    }

    private static void beatTwelveFullWindowReset() {
        var outGain = new TahoeDuration.StyleEightGain(0,
                List.of(new TahoeDuration.GainRamp(26.6325, 26.9325, 1f, 0f)));
        var inGain = new TahoeDuration.StyleEightGain(1,
                List.of(new TahoeDuration.GainRamp(8.9775, 9.3451, 0f, 1f)));
        var inEffect = new TahoeDuration.StyleEightEffect(1, 0, 0, 15.8575, 16.1575, 0.0, 1.0);
        var plan26 = new TahoeTransitionPlan(TahoePolicySelector.Algorithm.BEAT_MATCHED, 12, 1, 2,
                new TahoeTransitionPlan.Regions(130.42, 166.33, 8.53, 37.84),
                new TahoeTransitionPlan.Endpoints(0, 0, 0),
                List.of(), List.of(), List.of(outGain, inGain), List.of(inEffect),
                List.of(), null, null, 130.42, 0);
        var w26 = TahoeNativeWindowBridge.windowFor(plan26);
        require(w26.outStartUs() == 157_052_500L, "s12 out start " + w26.outStartUs());
        require(w26.outDurationUs() == 300_000L, "s12 out duration " + w26.outDurationUs());
        require(w26.inStartUs() == 130_420_000L, "s12 full in start " + w26.inStartUs());
        require(w26.inDurationUs() == 35_910_000L, "s12 full in end=166.33s, got dur " + w26.inDurationUs());
        require(TahoeNativeWindowBridge.gain(plan26, 1, 1.0, false, false, false) == 0f,
                "s12 pre-ramp host fallback clamps to 0");
        require(TahoeNativeWindowBridge.gain(plan26, 1, 12.0, false, false, false) == 1f,
                "s12 post-ramp host fallback clamps to 1");
        require(TahoeNativeWindowBridge.gain(plan26, 1, 1.0, false, false, true) == 1f,
                "s12 DSP gain armed stays unity");

        var plan27 = new TahoeTransitionPlan(TahoePolicySelector.Algorithm.BEAT_MATCHED, 12, 1, 2,
                new TahoeTransitionPlan.Regions(130.42, 166.33, 8.53, 37.84),
                new TahoeTransitionPlan.Endpoints(0, 0, 0),
                List.of(), List.of(), List.of(outGain, inGain), List.of(),
                List.of(), null, null, 130.42, 0,
                new TahoeTransitionPlan.DspRecipe27(List.of(), List.of()));
        var w27 = TahoeNativeWindowBridge.windowFor(plan27);
        require(w27.inStartUs() == 130_420_000L && w27.inDurationUs() == 35_910_000L,
                "s12 Core 27 full window must not truncate to 0.75: " + w27.inDurationUs());
        require(TahoeNativeWindowBridge.gain(plan27, 1, 1.0, false, false, false) == 0f,
                "s12 Core 27 unarmed fallback clamps to 0");
        require(TahoeNativeWindowBridge.gain(plan27, 1, 1.0, false, true, false) == 1f,
                "s12 Core 27 armed stays unity");
    }

    private static void deadAir() {
        var out = new TahoeDuration.StyleEightGain(0,
                List.of(new TahoeDuration.GainRamp(1.2, 1.5, 1f, 0f, 0)));
        var in = new TahoeDuration.StyleEightGain(1,
                List.of(new TahoeDuration.GainRamp(0.0, 0.3, 1f, 1f, 128)));
        var plan = planRanges(TahoePolicySelector.Algorithm.DEAD_AIR, 0,
                184.0, 185.5, 0.0, 1.5, List.of(out, in));
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w != null, "deadAir window");
        require(w.outStartUs() == 185_200_000, "deadAir out start " + w.outStartUs());
        require(w.outDurationUs() == 300_000, "deadAir out duration " + w.outDurationUs());
        require(w.inStartUs() == 184_000_000, "deadAir in start " + w.inStartUs());
        require(w.inDurationUs() == 300_000, "deadAir in duration " + w.inDurationUs());
        require(w.secondTrackOffsetUs() == 184_000_000, "deadAir offset " + w.secondTrackOffsetUs());
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 0, 1.35) - (float) Math.sqrt(0.5)) < 1e-6, "deadAir out mid ease-in-0.5");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 0, 1.425) - 0.5f) < 1e-6, "deadAir out 3/4 ease-in-0.5");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.15) - 1.0f) < 1e-6, "deadAir in unity");
    }

    private static void fallback() {
        var plan = planRanges(TahoePolicySelector.Algorithm.FALLBACK, 1,
                183.5, 185.5, 0.0, 2.0, List.of());
        var w = TahoeNativeWindowBridge.windowFor(plan);
        require(w != null, "fallback window");
        require(w.outStartUs() == 183_500_000, "fallback out start " + w.outStartUs());
        require(w.outDurationUs() == 2_000_000, "fallback out duration " + w.outDurationUs());
        require(w.inStartUs() == 183_500_000, "fallback in start " + w.inStartUs());
        require(w.inDurationUs() == 2_000_000, "fallback in duration " + w.inDurationUs());
        require(w.secondTrackOffsetUs() == 183_500_000, "fallback offset " + w.secondTrackOffsetUs());
        float expectedMid = (float) Math.sqrt(0.5);
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 0, 1.0) - expectedMid) < 1e-5, "fallback out mid sqrt(0.5)");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 1.0) - expectedMid) < 1e-5, "fallback in mid sqrt(0.5)");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 0, 0.5) - (float) Math.sqrt(0.75)) < 1e-5, "fallback out 1/4 sqrt(0.75)");
        require(Math.abs(TahoeNativeWindowBridge.gain(plan, 1, 0.5) - 0.5f) < 1e-5, "fallback in 1/4 sqrt(0.25)");
    }

    private static void core27Style18NoFakeOutGain() {
        var style18 = TahoeStyleCatalog27.byId(18);
        var outRamps = TahoeStyleCatalog27.resolveLaneRamps(style18, true, 100.0, 108.0, 120.0, 0.5);
        var inRamps = TahoeStyleCatalog27.resolveLaneRamps(style18, false, 10.0, 18.0, 120.0, 0.5);
        var outLane = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(100.0, 108.0, 0.0, 8.0, 0.0, 8.0)));
        var inLane = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(10.0, 18.0, 0.0, 8.0, 0.0, 8.0)));
        var outCand = new TahoeDuration.Candidate(0, 100.0, 0, 16, 108.0, 4);
        var inCand = new TahoeDuration.Candidate(0, 10.0, 0, 16, 18.0, 4);
        var res = new TahoePlanner27.Result(TahoePlanner27.StrategyFamily.BEAT_MATCHED_HIPHOP, 18, 80.0,
                new TahoeBeatCandidate(0, 0, 1, outCand, inCand, inCand),
                outRamps, inRamps, new TahoeDuration.ScheduleProbe(0, outLane, inLane));
        var beat = TahoeDuration.preparedBeatPlan27(res, 1, 2);
        require(beat != null, "preparedBeatPlan27 style 18");
        boolean hasOutGain = beat.gains().stream().anyMatch(g -> g.lane() == 0);
        require(!hasOutGain, "Style 18 has no out_gain ramp; must not synthesize fake Core 26 300ms fade");
    }

    private static TahoeTransitionPlan planRanges(TahoePolicySelector.Algorithm algorithm, int style,
                                                  double outStart, double outEnd,
                                                  double inStart, double inEnd,
                                                  List<TahoeDuration.StyleEightGain> gains) {
        return planRanges(algorithm, style, outStart, outEnd, inStart, inEnd, gains, List.of());
    }

    private static TahoeTransitionPlan planRanges(TahoePolicySelector.Algorithm algorithm, int style,
                                                  double outStart, double outEnd,
                                                  double inStart, double inEnd,
                                                  List<TahoeDuration.StyleEightGain> gains,
                                                  List<TahoeDuration.SmartAutomation> automations) {
        return new TahoeTransitionPlan(algorithm, style, 1, 2,
                new TahoeTransitionPlan.Regions(outStart, outEnd, inStart, inEnd),
                new TahoeTransitionPlan.Endpoints(0, 0, 0),
                List.of(), List.of(), gains, List.of(), automations, null, null,
                outStart, 0);
    }

    private static TahoeTransitionPlan plan(TahoePolicySelector.Algorithm algorithm, int style,
                                            double start, double end,
                                            List<TahoeDuration.StyleEightGain> gains,
                                            List<TahoeDuration.SmartAutomation> automations) {
        return new TahoeTransitionPlan(algorithm, style, 1, 2,
                new TahoeTransitionPlan.Regions(start, end, start, end),
                new TahoeTransitionPlan.Endpoints(0, 0, 0),
                List.of(), List.of(), gains, List.of(), automations, null, null,
                start, 0);
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
