package dev.amautomix.diagnostics;

/** Host checks for the post-resample lane stage: biquad response and gain ramp. */
public final class LaneDspCheck {
    private static final int RATE = 48_000;
    private static final int CHANNELS = 2;

    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static float[] sine(int frames, double hz, double amplitude) {
        float[] pcm = new float[frames * CHANNELS];
        for (int frame = 0; frame < frames; frame++) {
            float value = (float) (amplitude * Math.sin(2 * Math.PI * hz * frame / RATE));
            for (int channel = 0; channel < CHANNELS; channel++)
                pcm[frame * CHANNELS + channel] = value;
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

    public static void main(String[] args) {
        // Low-pass: 2 kHz tone at a 1 kHz cutoff is attenuated, DC passes.
        var lowPass = new TahoeBiquad(TahoeBiquad.LOW_PASS, CHANNELS, RATE);
        lowPass.setCutoff(1_000);
        float[] tone = sine(RATE, 2_000, 0.5);
        double before = rms(tone, RATE / 2, RATE / 4);
        lowPass.process(tone, RATE);
        double after = rms(tone, RATE / 2, RATE / 4);
        require(after < before * 0.4, "low-pass attenuation " + after / before);

        var dc = new TahoeBiquad(TahoeBiquad.LOW_PASS, CHANNELS, RATE);
        dc.setCutoff(1_000);
        float[] flat = new float[RATE * CHANNELS];
        java.util.Arrays.fill(flat, 0.5f);
        dc.process(flat, RATE);
        double dcTail = rms(flat, RATE / 2, RATE / 4);
        require(Math.abs(dcTail - 0.5) < 0.01, "low-pass dc " + dcTail);

        // High-pass: 100 Hz tone at a 1 kHz cutoff is attenuated, 10 kHz passes.
        var highPass = new TahoeBiquad(TahoeBiquad.HIGH_PASS, CHANNELS, RATE);
        highPass.setCutoff(1_000);
        float[] low = sine(RATE, 100, 0.5);
        highPass.process(low, RATE);
        double lowTail = rms(low, RATE / 2, RATE / 4);
        require(lowTail < 0.25 * 0.5 / Math.sqrt(2), "high-pass low tone " + lowTail);

        var highPass2 = new TahoeBiquad(TahoeBiquad.HIGH_PASS, CHANNELS, RATE);
        highPass2.setCutoff(1_000);
        float[] high = sine(RATE, 10_000, 0.5);
        double highBefore = rms(high, RATE / 2, RATE / 4);
        highPass2.process(high, RATE);
        double highTail = rms(high, RATE / 2, RATE / 4);
        require(highTail > highBefore * 0.8, "high-pass high tone " + highTail / highBefore);

        // Disabled cutoff is an exact bypass.
        var disabled = new TahoeBiquad(TahoeBiquad.LOW_PASS, CHANNELS, RATE);
        disabled.setCutoff(0);
        float[] untouched = sine(2_048, 5_000, 0.25);
        float[] copy = untouched.clone();
        disabled.process(untouched, 2_048);
        require(java.util.Arrays.equals(untouched, copy), "disabled cutoff must bypass");

        // Gain ramp: unity -> zero over the block, monotonic and ends near zero.
        var ramp = new TahoeLaneDsp(CHANNELS, RATE);
        float[] constant = new float[100 * CHANNELS];
        java.util.Arrays.fill(constant, 1f);
        ramp.setGain(0);
        ramp.process(constant, 100);
        require(Math.abs(constant[0] - 1f) < 0.02f, "ramp start " + constant[0]);
        require(constant[99 * CHANNELS] < 0.02f, "ramp end " + constant[99 * CHANNELS]);
        for (int frame = 1; frame < 100; frame++) {
            require(constant[frame * CHANNELS] <= constant[(frame - 1) * CHANNELS] + 1e-6f,
                    "ramp monotonic at " + frame);
        }

        // Second block holds the reached target, then ramps back to unity.
        ramp.process(constant, 100);
        require(Math.abs(constant[50 * CHANNELS]) < 1e-4f, "ramp hold");
        ramp.setGain(1);
        java.util.Arrays.fill(constant, 1f);
        ramp.process(constant, 100);
        require(Math.abs(constant[99 * CHANNELS] - 1f) < 0.02f, "ramp back " + constant[99 * CHANNELS]);

        // Reset returns to neutral and clears filter history.
        ramp.reset();
        require(ramp.neutral(), "reset neutral");

        // Neutral stage is a no-op.
        float[] neutral = sine(4_096, 1_000, 0.3);
        float[] neutralCopy = neutral.clone();
        new TahoeLaneDsp(CHANNELS, RATE).process(neutral, 4_096);
        require(java.util.Arrays.equals(neutral, neutralCopy), "neutral stage must not touch pcm");

        // ExoPlayer flush is normal lifecycle: resetStream must discard filter
        // state but keep the active transition timeline. Full reset() unbinds.
        var kept = new TahoeLaneDsp(CHANNELS, RATE);
        kept.setTimeline(TahoeLaneTimeline.gainOnly(0, 1_000, 1.0, 0.0));
        float[] first = new float[100 * CHANNELS];
        java.util.Arrays.fill(first, 1f);
        kept.process(first, 100);
        require(kept.activeFrames() == 100, "active frames counted " + kept.activeFrames());
        kept.resetStream();
        kept.setTimelinePosition(900);
        float[] second = new float[100 * CHANNELS];
        java.util.Arrays.fill(second, 1f);
        kept.process(second, 100);
        require(second[99 * CHANNELS] < 0.05f, "resetStream keeps timeline " + second[99 * CHANNELS]);
        kept.reset();
        float[] afterReset = new float[100 * CHANNELS];
        java.util.Arrays.fill(afterReset, 1f);
        kept.process(afterReset, 100);
        require(Math.abs(afterReset[99 * CHANNELS] - 1f) < 1e-6f, "reset unbinds timeline");

        // Coefficients are the 25G83 AudioToolboxCore port (resonance 0 => Q=1).
        var coefficientFilter = new TahoeBiquad(TahoeBiquad.LOW_PASS, CHANNELS, RATE);
        coefficientFilter.setCutoff(1_000);
        double[] c = coefficientFilter.coefficients();
        double normalized = 2.0 * 1_000.0 / RATE;
        double angle = Math.min(normalized, 0.99) * Math.PI;
        double omega = Math.min(angle, 3.1101767270538954);
        double cosine = Math.cos(omega);
        double alpha = Math.sin(omega) / 2.0;
        double numerator = (1.0 - cosine) * 0.5;
        double denominator = 1.0 / (1.0 + alpha);
        require(Math.abs(c[0] - denominator * numerator) < 1e-12, "b0 25G83 port");
        require(Math.abs(c[1] - denominator * numerator * 2.0) < 1e-12, "b1 25G83 port");
        require(Math.abs(c[2] - denominator * numerator) < 1e-12, "b2 25G83 port");
        require(Math.abs(c[3] - (-2.0 * cosine) * denominator) < 1e-12, "a1 25G83 port");
        require(Math.abs(c[4] - denominator * (1.0 - alpha)) < 1e-12, "a2 25G83 port");

        // Runtime cutoff proof is throttled: first activation plus at most one
        // line per second, never one line per 10 ms sub-block.
        var liveLogs = new java.util.ArrayList<String>();
        var logged = new TahoeLaneDsp(CHANNELS, RATE, 77, liveLogs::add);
        logged.setTimeline(TahoeLaneTimeline.of(java.util.List.of(
                new TahoeLaneTimeline.Key(0, 1, 1_000, 0),
                new TahoeLaneTimeline.Key(RATE, 1, 2_000, 0))));
        float[] sweep = new float[RATE * CHANNELS];
        logged.process(sweep, RATE);
        require(liveLogs.size() >= 1 && liveLogs.size() <= 2,
                "lane dsp live log count " + liveLogs.size());
        require(liveLogs.get(0).startsWith("tahoe-lane-dsp-live serial=77 lp="),
                "lane dsp live log " + liveLogs.get(0));

        // Reset and clearTimeline must permanently drop held HP/LP requests.
        // Regression for the .258 second-track permanent high-pass.
        var resetLogs = new java.util.ArrayList<String>();
        var resetDsp = new TahoeLaneDsp(CHANNELS, RATE, 88, resetLogs::add);
        resetDsp.setTimeline(TahoeLaneTimeline.of(java.util.List.of(
                new TahoeLaneTimeline.Key(0, 1, 13_700, 200),
                new TahoeLaneTimeline.Key(RATE, 1, 13_700, 200))));
        float[] resetActive = sine(4_096, 100, 0.5);
        resetDsp.process(resetActive, 4_096);
        require(!resetDsp.neutral(), "held filters must be active before reset");
        int resetLogsBefore = resetLogs.size();
        resetDsp.reset();
        require(resetDsp.neutral(), "reset must disable held HP/LP");
        float[] resetAfter = sine(4_096, 100, 0.5);
        float[] resetCopy = resetAfter.clone();
        resetDsp.process(resetAfter, 4_096);
        require(java.util.Arrays.equals(resetAfter, resetCopy),
                "reset must pass 100 Hz PCM sample-for-sample");
        require(resetLogs.size() == resetLogsBefore,
                "reset must not emit a new live cutoff log");

        var clearLogs = new java.util.ArrayList<String>();
        var clearDsp = new TahoeLaneDsp(CHANNELS, RATE, 89, clearLogs::add);
        clearDsp.setTimeline(TahoeLaneTimeline.of(java.util.List.of(
                new TahoeLaneTimeline.Key(0, 1, 13_700, 200),
                new TahoeLaneTimeline.Key(RATE, 1, 13_700, 200))));
        clearDsp.process(sine(4_096, 100, 0.5), 4_096);
        require(!clearDsp.neutral(), "clearTimeline precondition active");
        clearDsp.clearTimeline();
        float[] clearAfter = sine(4_096, 100, 0.5);
        float[] clearCopy = clearAfter.clone();
        clearDsp.process(clearAfter, 4_096);
        require(clearDsp.neutral(), "clearTimeline must disable held HP/LP");
        require(java.util.Arrays.equals(clearAfter, clearCopy),
                "clearTimeline must pass 100 Hz PCM sample-for-sample");

        System.out.println("PASS: lane dsp biquad response, 25G83 coefficients, reset/clear filter, flush keeps timeline, gain ramp, neutral bypass and live cutoff log");
    }
}
