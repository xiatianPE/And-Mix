package dev.amautomix.diagnostics;

import java.util.List;

/** Pre-release replay gate for the Phase 2 DSP/lifecycle failures seen in
 *  .246/.247. Pure Java: real renderer offsets, real windows, a 15 kHz tone,
 *  a flush mid-transition and the 25G83 hold-after-placement semantics.
 *
 *  <p>It intentionally does not call the native NewTimePitch stream; the pitch
 *  output is covered by TahoePcmStreamSmoke / on-device logs. This gate
 *  catches the filter rebound, the coordinate miss and the frame-counter loss.
 */
public final class TahoeReplayCheck {
    private static final int CHANNELS = 2;
    private static final int BLOCK = 1024;

    public static void main(String[] args) {
        replayOutgoing("13>17", 96_000, 198.26, 210.42, 0L);
        replayOutgoing("52>58", 48_000, 173.43, 188.44, 363_964_189L);
        replayIncoming("13>17", 44_100, 16.34, 27.00, 182_294_189L);
        replayIncoming("52>58", 48_000, 2.50, 14.60, 534_894_189L);
        smartWindow();
        negativeControl();
        subBlockSweep();
        System.out.println("PASS: replay holds filter, hits non-zero offsets and keeps DSP frames");
    }

    /** .253: a 4096-frame host block must update the cutoffs on the sub-block
     *  grid (<=512 frames / <=10 ms), not once at the block head. A fast HP
     *  sweep over one block must change the attenuation inside the block. */
    private static void subBlockSweep() {
        int rate = 44_100;
        long start = TahoeDspClock.frame(10.0, rate);
        long end = TahoeDspClock.frame(10.2, rate);
        var timeline = TahoeLaneTimeline.of(List.of(
                new TahoeLaneTimeline.Key(start, 1, 0, 20000),
                new TahoeLaneTimeline.Key(end, 1, 0, 10)));
        var dsp = new TahoeLaneDsp(CHANNELS, rate);
        dsp.setTimeline(timeline);
        int sub = dsp.subBlockFrames();
        require(sub >= 1 && sub <= 512, "sub-block frames " + sub);
        require(sub * 100 <= rate + 1, "sub-block must be <=10 ms: " + sub + "@" + rate);

        float[] pcm = sine(4096, 5000, 0.5, rate);
        dsp.setTimelinePosition(TahoeDspClock.frame(10.02, rate));
        dsp.process(pcm, 4096);
        require(dsp.subBlockCount() == (4096 + sub - 1) / sub,
                "sub-block count " + dsp.subBlockCount() + " expected " + ((4096 + sub - 1) / sub));
        for (float value : pcm) {
            require(Float.isFinite(value), "sub-block sweep produced NaN/Inf");
        }
        double first = rms(pcm, 0, 2048);
        double second = rms(pcm, 2048, 2048);
        require(second > first * 2.0,
                "cutoff must advance inside a 4096-frame block: first=" + first + " second=" + second);
    }

    /** Outgoing filter closes to its final low cutoff and must hold it through
     *  the transition end and a flush, never rebound to the 20 kHz bypass. */
    private static void replayOutgoing(String pair, int rate, double start, double end, long offsetUs) {
        long anchor = TahoeDspClock.songFrame(Math.round(start * 1_000_000), 0, rate);
        long endFrame = TahoeDspClock.songFrame(Math.round(end * 1_000_000), 0, rate);
        var timeline = TahoeLaneTimeline.of(List.of(
                new TahoeLaneTimeline.Key(anchor, 1, 20000, 0),
                new TahoeLaneTimeline.Key(endFrame, 1, 200, 0)));
        var dsp = new TahoeLaneDsp(CHANNELS, rate);
        dsp.setTimeline(timeline);

        double sourceHf = Math.max(1e-12, rms(sine(BLOCK, 15000, 0.5, rate), 0, BLOCK));
        double step = BLOCK / (double) rate;
        double before = Double.NaN, maxTail = 0.0;
        // Play the whole sweep so the biquad state follows the real 10 ms keys.
        for (double song = start; song <= end + 0.2; song += step) {
            double ratio = play(dsp, rate, song, sourceHf);
            if (song >= end - 0.02 && song < end - 0.02 + step) before = ratio;
            if (song >= end && song <= end + 0.2) maxTail = Math.max(maxTail, ratio);
        }
        require(Double.isFinite(before) && before < 0.2,
                pair + " outgoing tail must be low-passed: " + before);
        require(maxTail <= before + 0.05,
                pair + " outgoing must hold final cutoff: maxTail=" + maxTail + " before=" + before);
        require(dsp.activeFrames() > 0, pair + " outgoing activeFrames " + dsp.activeFrames());

        // ExoPlayer flush inside the transition: keep the held cutoff.
        dsp.resetStream();
        double afterFlush = play(dsp, rate, end + 0.10, sourceHf);
        require(afterFlush < 0.2, pair + " flush must not bypass: " + afterFlush);
        require(dsp.activeFrames() > 0, pair + " flush must keep activeFrames " + dsp.activeFrames());

        // Song coordinate with the real offset still lands in the window.
        long hit = TahoeDspClock.songFrame(offsetUs + Math.round(start * 1_000_000), offsetUs, rate);
        require(hit >= anchor && hit <= endFrame, pair + " coordinate miss " + hit);
    }

    /** Incoming filter opens from a heavy band-limit to full range; it must
     *  start attenuated and end open, with the real non-zero offset. */
    private static void replayIncoming(String pair, int rate, double start, double end, long offsetUs) {
        long anchor = TahoeDspClock.songFrame(Math.round(start * 1_000_000), 0, rate);
        long endFrame = TahoeDspClock.songFrame(Math.round(end * 1_000_000), 0, rate);
        var timeline = TahoeLaneTimeline.of(List.of(
                new TahoeLaneTimeline.Key(anchor, 1, 1200, 20000),
                new TahoeLaneTimeline.Key(endFrame, 1, 20000, 10)));
        var dsp = new TahoeLaneDsp(CHANNELS, rate);
        dsp.setTimeline(timeline);

        double sourceHf = Math.max(1e-12, rms(sine(BLOCK, 15000, 0.5, rate), 0, BLOCK));
        double step = BLOCK / (double) rate;
        double head = Double.NaN, tail = Double.NaN;
        for (double song = start; song <= end; song += step) {
            double ratio = play(dsp, rate, song, sourceHf);
            if (song >= start + 0.1 && song < start + 0.1 + step) head = ratio;
            if (song >= end - 0.1 && song < end - 0.1 + step) tail = ratio;
        }
        require(Double.isFinite(head) && head < 0.25,
                pair + " incoming start must be band-limited: " + head);
        require(Double.isFinite(tail) && tail > 0.6,
                pair + " incoming end must open: " + tail);

        long hit = TahoeDspClock.songFrame(offsetUs + Math.round(start * 1_000_000), offsetUs, rate);
        require(hit >= anchor && hit <= endFrame, pair + " incoming coordinate miss " + hit);
    }

    private static void smartWindow() {
        var plan = new TahoeTransitionPlan(TahoePolicySelector.Algorithm.SMART, 33, 17, 25,
                new TahoeTransitionPlan.Regions(181.670, 192.330, 0.0, 10.660),
                new TahoeTransitionPlan.Endpoints(0, 0, 0),
                List.of(), List.of(), List.of(), List.of(),
                List.of(new TahoeDuration.SmartAutomation(1, 0, 64, 0.0, 2.0, 0.0, 1.0)),
                null, null, 0.0, 0.0);
        var window = TahoeNativeWindowBridge.windowFor(plan);
        require(window != null, "smart window");
        require(window.outStartUs() == 181_670_000L, "smart out start " + window.outStartUs());
        require(window.outDurationUs() == 10_660_000L, "smart out duration " + window.outDurationUs());
    }

    /** Negative control: the .247 release-to-bypass must be visible to this gate. */
    private static void negativeControl() {
        int rate = 48_000;
        long endFrame = TahoeDspClock.songFrame(188_440_000, 0, rate);
        var buggy = TahoeLaneTimeline.of(List.of(
                new TahoeLaneTimeline.Key(endFrame, 1, 200, 0),
                new TahoeLaneTimeline.Key(endFrame + rate / 10, 1, 0, 0)));
        var dsp = new TahoeLaneDsp(CHANNELS, rate);
        dsp.setTimeline(buggy);
        double sourceHf = Math.max(1e-12, rms(sine(BLOCK, 15000, 0.5, rate), 0, BLOCK));
        double held = play(dsp, rate, 188.44, sourceHf);
        double rebound = play(dsp, rate, 188.44 + 0.11, sourceHf);
        require(rebound > held * 3.0, "negative control must show rebound held=" + held
                + " rebound=" + rebound);
    }

    private static double play(TahoeLaneDsp dsp, int rate, double songSeconds, double sourceHf) {
        float[] pcm = sine(BLOCK, 15000, 0.5, rate);
        dsp.setTimelinePosition(TahoeDspClock.frame(songSeconds, rate));
        dsp.process(pcm, BLOCK);
        return rms(pcm, 0, BLOCK) / sourceHf;
    }

    private static float[] sine(int frames, double hz, double amplitude, int rate) {
        float[] pcm = new float[frames * CHANNELS];
        for (int frame = 0; frame < frames; frame++) {
            float value = (float) (amplitude * Math.sin(2 * Math.PI * hz * frame / rate));
            for (int channel = 0; channel < CHANNELS; channel++) {
                pcm[frame * CHANNELS + channel] = value;
            }
        }
        return pcm;
    }

    private static double rms(float[] pcm, int fromFrame, int frames) {
        double sum = 0;
        int count = 0;
        for (int frame = fromFrame; frame < fromFrame + frames; frame++) {
            for (int channel = 0; channel < CHANNELS; channel++) {
                float value = pcm[frame * CHANNELS + channel];
                sum += value * value;
                count++;
            }
        }
        return Math.sqrt(sum / count);
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
