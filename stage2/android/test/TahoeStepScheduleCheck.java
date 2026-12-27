package dev.amautomix.diagnostics;

import java.util.ArrayList;
import java.util.List;

/** Host regression for 25G83 stepped boundaries, per-step rates and downbeat
 *  anchors. */
public final class TahoeStepScheduleCheck {
    public static void main(String[] args) {
        boundaryCases();
        steppedRates();
        downbeatAnchors();
        sharedBeatGrid();
        System.out.println("PASS: stepped boundaries, rates, downbeats and shared beat grid");
    }

    private static void boundaryCases() {
        expect(List.of(0.0, 0.2, 0.5),
                TahoeStepSchedule.boundaries(List.of(0.0, 0.5), 0.2), "0.5s gap");
        expect(List.of(0.0, 0.35),
                TahoeStepSchedule.boundaries(List.of(0.0, 0.35), 0.2), "0.35s gap");
        expect(List.of(0.0, 0.2, 0.4),
                TahoeStepSchedule.boundaries(List.of(0.0, 0.4), 0.2), "0.4s gap");
        // Exact binary64 accumulation matches 0x27ecf437c: the fourth grid
        // point is 0.6000000000000001, so the final 0.4 remainder is compared
        // as 0.3999999999999999 and the loop closes on the anchor.
        expect(List.of(0.0, 0.2, 0.4, 0.6000000000000001, 1.0),
                TahoeStepSchedule.boundaries(List.of(0.0, 1.0), 0.2), "1.0s gap");
        expect(List.of(0.0, 0.2, 0.4, 0.6000000000000001, 0.9),
                TahoeStepSchedule.boundaries(List.of(0.0, 0.9), 0.2), "0.9s gap");
        expect(List.of(),
                TahoeStepSchedule.boundaries(List.of(0.0, 0.1), 0.2), "sub-step gap");
    }

    private static void sharedBeatGrid() {
        // 128 BPM vs 120 BPM, eight 4/4 bars (the .255 30->39 case).
        var out = downbeats(128.0, 8);
        var in = downbeats(120.0, 8);
        verifyAligned("30->39", out, in, 8);
        // 107 BPM vs 131 BPM, sixteen 4/4 bars (the .255 69->79 case).
        verifyAligned("69->79", downbeats(107.0, 16), downbeats(131.0, 16), 16);
        // D6-05: previousEndState offset is preserved in stretchedStart/stretchedEnd.
        var prevOut = new TahoeSmartClockPlan.PlaybackEndState(50.0, 52.5);
        var prevIn = new TahoeSmartClockPlan.PlaybackEndState(10.0, 11.25);
        var outCand = new TahoeDuration.Candidate(0, out.get(0), 0, 8, out.get(8), 8);
        var inCand = new TahoeDuration.Candidate(0, in.get(0), 0, 8, in.get(8), 8);
        var chained = TahoeStepSchedule.alignedBeatSchedule(outCand, out, inCand, in, 0.2, prevOut, prevIn);
        require(chained != null, "chained aligned schedule");
        double expectedOutStart = out.get(0) + 2.5;
        double expectedInStart = in.get(0) + 1.25;
        require(Math.abs(chained.outgoing().stepValues().get(0).stretchedStart() - expectedOutStart) < 1e-9,
                "D6-05 outgoing stretchedStart must preserve previousEndState delta");
        require(Math.abs(chained.incoming().stepValues().get(0).stretchedStart() - expectedInStart) < 1e-9,
                "D6-05 incoming stretchedStart must preserve previousEndState delta");
    }

    private static List<Double> downbeats(double bpm, int bars) {
        double bar = 240.0 / bpm;
        var values = new ArrayList<Double>(bars + 1);
        for (int i = 0; i <= bars; i++) values.add(100.0 + i * bar);
        return values;
    }

    private static void verifyAligned(String label, List<Double> outgoingSong,
                                      List<Double> incomingSong, int bars) {
        var outgoing = new TahoeDuration.Candidate(0, outgoingSong.get(0), 0, bars,
                outgoingSong.get(bars), bars);
        var incoming = new TahoeDuration.Candidate(0, incomingSong.get(0), 0, bars,
                incomingSong.get(bars), bars);
        var aligned = TahoeStepSchedule.alignedBeatSchedule(outgoing, outgoingSong,
                incoming, incomingSong, 0.2);
        require(aligned != null, label + " aligned schedule");
        require(aligned.transitionAnchors().size() == bars + 1, label + " anchor count");
        double maxDriftMs = 0;
        for (int k = 0; k <= bars; k++) {
            double shared = aligned.transitionAnchors().get(k);
            double outAt = aligned.outgoing().transitionTimeAtSongTime(outgoingSong.get(k));
            double inAt = aligned.incoming().transitionTimeAtSongTime(incomingSong.get(k));
            require(Math.abs(outAt - shared) < 0.0001,
                    label + " outgoing beat " + k + " out=" + outAt + " shared=" + shared);
            require(Math.abs(inAt - shared) < 0.0001,
                    label + " incoming beat " + k + " in=" + inAt + " shared=" + shared);
            require(Math.abs(outAt - inAt) < 0.0001,
                    label + " beat " + k + " drift " + Math.abs(outAt - inAt));
            maxDriftMs = Math.max(maxDriftMs, Math.abs(outAt - inAt) * 1000.0);
        }
        System.out.println("INFO: " + label + " shared beat max drift=" + maxDriftMs + " ms");
        double outEntry = aligned.outgoing().firstRate();
        double inExit = aligned.incoming().lastRate();
        require(Math.abs(outEntry - 1.0) < 0.015, label + " outgoing entry rate " + outEntry);
        require(Math.abs(inExit - 1.0) < 0.015, label + " incoming exit rate " + inExit);
        // Total duration must match macOS 25G83's analytic linear-rate ramp (logarithmic mean).
        double outTotal = outgoing.end() - outgoing.start();
        double inTotal = incoming.end() - incoming.start();
        double expectedDuration = Math.abs(outTotal - inTotal) < 1e-9 ? outTotal
                : (outTotal * inTotal / (outTotal - inTotal)) * Math.log(outTotal / inTotal);
        double actualDuration = aligned.transitionAnchors().get(bars);
        require(Math.abs(actualDuration - expectedDuration) < 0.005,
                label + " duration mismatch actual=" + actualDuration + " expected=" + expectedDuration);
        // PCHIP smoothness: no coarse per-bar staircase jumps between consecutive 0.2s steps.
        double maxStepJump = 0.0;
        var inSteps = aligned.incoming().stepValues();
        for (int i = 1; i < inSteps.size(); i++) {
            maxStepJump = Math.max(maxStepJump, Math.abs(inSteps.get(i).rate() - inSteps.get(i - 1).rate()));
        }
        require(maxStepJump < 0.01, label + " max step rate jump too large: " + maxStepJump);
        System.out.println("INFO: " + label + " duration=" + String.format("%.3f", actualDuration)
                + "s (macOS=" + String.format("%.3f", expectedDuration)
                + "s) maxStepJump=" + String.format("%.5f", maxStepJump));
    }

    private static void steppedRates() {
        var lane = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(0.0, 2.0, 0.0, 1.0, 0.0, 1.0),
                new TahoeDuration.ScheduleStep(2.0, 4.0, 1.0, 1.5, 1.0, 1.5)));
        var ramps = TahoeStepSchedule.steppedRamps(lane);
        require(ramps.size() == 2, "two steps must become two constant ramps");
        var rates = TahoeBeatRatePlan.of(ramps);
        require(Math.abs(rates.rateAtSong(1.0) - 2.0) < 1e-12, "first step rate");
        require(Math.abs(rates.rateAtSong(3.0) - 4.0) < 1e-12, "second step rate");
        require(Math.abs(rates.durationFor(0.0, 4.0) - 1.5) < 1e-9,
                "stepped duration is the sum of per-step source/rate");
    }

    private static void downbeatAnchors() {
        var events = List.of(
                new TahoeFlexEvent(0.0, 1, 0.0),
                new TahoeFlexEvent(2.0, 1, 0.0),
                new TahoeFlexEvent(4.0, 1, 0.0),
                new TahoeFlexEvent(6.0, 1, 0.0),
                new TahoeFlexEvent(8.0, 1, 0.0));
        var candidate = new TahoeDuration.Candidate(0, 0.0, 0, 4, 8.0, 4);
        var continuous = List.of(new TahoeDuration.RateRamp(0.0, 8.0, 1.0, 1.0));
        var anchors = TahoeStepSchedule.downbeatAnchors(candidate, events, continuous);
        expect(List.of(0.0, 2.0, 4.0, 6.0, 8.0), anchors, "downbeat anchors");

        var stretched = List.of(new TahoeDuration.RateRamp(0.0, 8.0, 1.0, 1.5));
        var mapped = TahoeStepSchedule.downbeatAnchors(candidate, events, stretched);
        require(mapped.size() == 5, "rate-mapped downbeat count");
        var rates = TahoeBeatRatePlan.of(stretched);
        for (int i = 1; i < mapped.size(); i++) {
            double song = rates.songAtOutput(0.0, mapped.get(i));
            require(Math.abs(song - (i * 2.0)) < 1e-6,
                    "anchor must map back to downbeat " + i + " got " + song
                            + " anchor " + mapped.get(i));
        }
    }

    private static void expect(List<Double> expected, List<Double> actual, String label) {
        require(expected.size() == actual.size(), label + " count");
        for (int i = 0; i < expected.size(); i++) {
            require(Math.abs(expected.get(i) - actual.get(i)) < 1e-9,
                    label + " value " + i);
        }
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
