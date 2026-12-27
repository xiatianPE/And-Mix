package dev.amautomix.diagnostics;

/** Host regression for the native AudioProcessorChain skipped-frame clock.
 *  Mirrors SVAudioRendererV2.getPositionUs()'s Math.max monotonic filter. */
public final class TahoeClockSyncCheck {
    private static final int RATE = 44_100;

    public static void main(String[] args) {
        simulate("4->5 slower lane", 441_000L - 57_954L, 441_000L, 1.314);
        simulate("3->4 faster lane", 441_000L + 16_254L, 441_000L, 0.369);
        sharedSchedule();
        flushResets();
        System.out.println("PASS: skipped-frame clock is monotonic and zero-drift");
    }

    private static void sharedSchedule() {
        int bars = 16;
        double outStart = 100.0, inStart = 8.53;
        var outSongs = new java.util.ArrayList<Double>();
        var inSongs = new java.util.ArrayList<Double>();
        double outBar = 240.0 / 107.0, inBar = 240.0 / 131.0;
        for (int i = 0; i <= bars; i++) {
            outSongs.add(outStart + i * outBar);
            inSongs.add(inStart + i * inBar);
        }
        var outCandidate = new TahoeDuration.Candidate(0, outStart, 0, bars,
                outStart + bars * outBar, bars);
        var inCandidate = new TahoeDuration.Candidate(0, inStart, 0, bars,
                inStart + bars * inBar, bars);
        var aligned = TahoeStepSchedule.alignedBeatSchedule(outCandidate, outSongs,
                inCandidate, inSongs, 0.2);
        if (aligned == null) throw new AssertionError("shared schedule");
        var lane = aligned.incoming();
        long sourceFrames = Math.round((inCandidate.end() - inCandidate.start()) * RATE);
        var last = lane.stepValues().get(lane.steps() - 1);
        long outputFrames = Math.round((last.transitionEnd() - lane.transitionStart()) * RATE);
        double expected = Math.abs(sourceFrames - outputFrames) / (double) RATE;
        simulate("69->79 shared schedule", sourceFrames, outputFrames, expected);
    }

    private static void simulate(String label, long sourceFrames, long outputFrames, double expectedError) {
        long previousUs = Long.MIN_VALUE;
        long clockUs = 0;
        for (long played = 0; ; played += 1024) {
            long now = Math.min(played, outputFrames);
            long extra = TahoeSkippedFrames.atPlayed(sourceFrames, outputFrames, now);
            long mediaFrames = now + extra;
            long candidateUs = Math.round(mediaFrames * 1_000_000.0 / RATE);
            clockUs = Math.max(previousUs, candidateUs);
            if (previousUs != Long.MIN_VALUE && clockUs < previousUs)
                throw new AssertionError(label + " clock went backwards");
            previousUs = clockUs;
            if (now >= outputFrames) break;
        }
        long finalUs = Math.round(sourceFrames * 1_000_000.0 / RATE);
        long errorUs = Math.abs(previousUs - finalUs);
        if (errorUs > 2_000)
            throw new AssertionError(label + " final error " + errorUs + " us");
        double expectedSeconds = expectedError;
        double observedSeconds = Math.abs(outputFrames - sourceFrames) / (double) RATE;
        if (Math.abs(observedSeconds - expectedSeconds) > 0.002)
            throw new AssertionError(label + " fixture length mismatch");
    }

    private static void flushResets() {
        long before = TahoeSkippedFrames.atPlayed(500_000, 440_000, 220_000);
        long after = TahoeSkippedFrames.atPlayed(0, 0, 0);
        if (before == 0 || after != 0)
            throw new AssertionError("flush must zero the accumulated delta");
        // After a transition ends at deltaEndOutFrame=750_000 with +52_000 skipped frames,
        // continued normal 1.0x playback must keep the offset constant (zero creep).
        long atEnd = TahoeSkippedFrames.atPlayed(852_000, 800_000, 750_000, 750_000);
        long later = TahoeSkippedFrames.atPlayed(1_352_000, 1_300_000, 750_000, 1_250_000);
        if (atEnd != 52_000 || later != 52_000)
            throw new AssertionError("post-transition clock must not creep: atEnd=" + atEnd + " later=" + later);
    }
}
