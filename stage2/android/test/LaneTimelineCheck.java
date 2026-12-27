package dev.amautomix.diagnostics;

import java.util.List;

/** Host checks for the absolute-frame lane automation and its DSP application. */
public final class LaneTimelineCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static void close(double actual, double expected, double tolerance, String label) {
        require(Math.abs(actual - expected) <= tolerance,
                label + " actual=" + actual + " expected=" + expected);
    }

    public static void main(String[] args) {
        // Unordered keys are sorted; ends are held.
        var timeline = TahoeLaneTimeline.of(List.of(
                new TahoeLaneTimeline.Key(4_800, 0.5, 2_000, 0),
                new TahoeLaneTimeline.Key(0, 1.0, 0, 500)));
        require(timeline.startFrame() == 0 && timeline.endFrame() == 4_800, "frame range");
        close(timeline.at(-10).gain(), 1.0, 1e-9, "hold before start");
        close(timeline.at(0).highPass(), 500, 1e-9, "hold high-pass start");
        close(timeline.at(4_800).gain(), 0.5, 1e-9, "hold after end");
        close(timeline.at(2_400).gain(), 0.75, 1e-9, "gain midpoint");
        close(timeline.at(2_400).lowPass(), 1_000, 1e-9, "low-pass midpoint");
        close(timeline.at(2_400).highPass(), 250, 1e-9, "high-pass midpoint");
        require(!timeline.done(4_800) && timeline.done(4_801), "done boundary");

        var gain = TahoeLaneTimeline.gainOnly(100, 300, 1.0, 0.0);
        close(gain.at(100).gain(), 1.0, 1e-9, "gain start");
        close(gain.at(200).gain(), 0.5, 1e-9, "gain mid");
        close(gain.at(300).gain(), 0.0, 1e-9, "gain end");
        close(gain.at(50).gain(), 1.0, 1e-9, "gain before");
        close(gain.at(400).gain(), 0.0, 1e-9, "gain after");

        var neutral = TahoeLaneTimeline.neutral();
        close(neutral.at(12_345).gain(), 1.0, 1e-9, "neutral gain");
        close(neutral.at(12_345).lowPass(), 0, 1e-9, "neutral low-pass");
        close(neutral.at(12_345).highPass(), 0, 1e-9, "neutral high-pass");
        require(neutral.done(1), "neutral is finished at any positive frame");

        // DSP applies the automation on its own frame clock and clears it at the end.
        int channels = 2;
        var dsp = new TahoeLaneDsp(channels, 48_000);
        dsp.setTimeline(TahoeLaneTimeline.gainOnly(100, 200, 1.0, 0.0));
        float[] block = new float[100 * channels];
        for (int i = 0; i < block.length; i++) block[i] = 1f;
        dsp.process(block, 100);
        close(block[99 * channels], 1.0, 1e-6, "before automation");
        for (int i = 0; i < block.length; i++) block[i] = 1f;
        dsp.process(block, 100);
        close(block[0], 1.0, 1e-3, "automation start");
        close(block[99 * channels], 0.01, 0.02, "automation end");
        for (int i = 0; i < block.length; i++) block[i] = 1f;
        dsp.process(block, 100);
        close(block[0], 0.0, 1e-6, "automation held at end");
        require(dsp.position() == 300, "dsp position " + dsp.position());

        dsp.reset();
        require(dsp.position() == 0 && dsp.neutral(), "dsp reset");

        System.out.println("PASS: lane timeline interpolation, hold and dsp automation");
    }
}
