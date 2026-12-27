package dev.amautomix.diagnostics;

import java.util.List;

/** Host checks for the beat lane rate mapping (song seconds ↔ output seconds). */
public final class BeatRatePlanCheck {
    public static void main(String[] args) {
        constant();
        linear();
        realFirstGroup();
        reversedAndOutside();
        System.out.println("PASS: beat rate mapping (rate/duration/inverse) matches analytic and logged values");
    }

    private static void constant() {
        var plan = TahoeBeatRatePlan.of(List.of());
        if (!plan.constant()) throw new AssertionError("empty plan must be constant");
        if (plan.rateAtSong(12.3) != 1) throw new AssertionError("constant rate");
        if (Math.abs(plan.durationFor(2, 7) - 5) > 1e-12) throw new AssertionError("constant duration");
        if (Math.abs(plan.songAtOutput(2, 5) - 7) > 1e-12) throw new AssertionError("constant inverse");
    }

    private static void linear() {
        var plan = TahoeBeatRatePlan.of(List.of(new TahoeDuration.RateRamp(0, 10, 1, 2)));
        near(plan.rateAtSong(0), 1, "rate start");
        near(plan.rateAtSong(5), 1.5, "rate mid");
        near(plan.rateAtSong(10), 2, "rate end");
        double analytic = Math.log(2.0) / 0.1; // ∫ ds / r(s), r linear 1→2 over 10 s
        near(plan.durationFor(0, 10), analytic, "linear duration");
        near(plan.durationFor(0, 10), numeric(1, 2, 10, 400000), "numeric duration");
        near(plan.songAtOutput(0, analytic), 10, "inverse end");
        double half = plan.durationFor(0, 4.5);
        near(plan.songAtOutput(0, half), 4.5, "inverse mid");
        // A span that starts and ends inside the ramp must use the same integral.
        near(plan.durationFor(3, 7), numeric(1.3, 1.7, 4, 200000), "inner span");
    }

    private static void realFirstGroup() {
        // Logged by .207/.208 for Shape of You → First Class, style 8.
        var lead = TahoeBeatRatePlan.of(List.of(
                new TahoeDuration.RateRamp(181.55, 205.86, 1.0006, 1.139)));
        var follow = TahoeBeatRatePlan.of(List.of(
                new TahoeDuration.RateRamp(16.34, 37.67, 0.939, 0.9997)));
        double leadSeconds = lead.durationFor(181.55, 205.86);
        double followSeconds = follow.durationFor(16.34, 37.67);
        // Logged values were rounded to four decimals; compare at that scale.
        near(leadSeconds, 22.7556, 2e-4, "lead real seconds");
        near(followSeconds, 22.0116, 2e-4, "follow real seconds");
        // The ramps exist to make the two lanes share the same real window; the
        // residual is Apple's own beat-alignment slack, recorded as evidence.
        double difference = leadSeconds - followSeconds;
        if (Math.abs(difference - 0.7440) > 0.002)
            throw new AssertionError("lead/follow real duration residual=" + difference);
        near(lead.songAtOutput(181.55, leadSeconds), 205.86, "lead inverse");
        near(follow.songAtOutput(16.34, followSeconds), 37.67, "follow inverse");
    }

    private static void reversedAndOutside() {
        var plan = TahoeBeatRatePlan.of(List.of(new TahoeDuration.RateRamp(5, 3, 1.1, 1.2)));
        double rate = plan.rateAtSong(4.5);
        if (!Double.isFinite(rate) || rate <= 0) throw new AssertionError("reversed ramp");
        if (plan.rateAtSong(1) != 1) throw new AssertionError("outside ramp must be unit rate");
        near(plan.durationFor(0, 1), 1, "unit gap");
        // Zero-length windows must not divide by zero.
        var degenerate = TahoeBeatRatePlan.of(List.of(new TahoeDuration.RateRamp(2, 2, 1.3, 1.3)));
        double d = degenerate.durationFor(1, 3);
        if (!Double.isFinite(d) || d <= 0) throw new AssertionError("degenerate window");
        // Live audio rendering must hold endRate past end (outgoing tail drain)
        // while staying at 1.0 before start, and holding 1.0 for incoming lanes.
        var outgoingFaster = TahoeBeatRatePlan.of(List.of(new TahoeDuration.RateRamp(10, 20, 1.0, 1.18)));
        near(outgoingFaster.rateAtSongHoldingTail(9.5), 1.0, "before start stays 1.0");
        near(outgoingFaster.rateAtSongHoldingTail(20.5), 1.18, "tail holds faster endRate");
        var outgoingSlower = TahoeBeatRatePlan.of(List.of(new TahoeDuration.RateRamp(10, 20, 1.0, 0.938)));
        near(outgoingSlower.rateAtSongHoldingTail(20.8), 0.938, "tail holds slower endRate");
        var incoming = TahoeBeatRatePlan.of(List.of(new TahoeDuration.RateRamp(2.5, 18.5, 1.066, 1.0)));
        near(incoming.rateAtSongHoldingTail(19.0), 1.0, "incoming tail holds 1.0");
    }

    private static double numeric(double r0, double r1, double span, int steps) {
        double total = 0, h = span / steps;
        for (int i = 0; i < steps; i++) {
            double s = (i + 0.5) * h;
            total += h / (r0 + (r1 - r0) * s / span);
        }
        return total;
    }

    private static void near(double actual, double expected, String what) {
        near(actual, expected, 1e-6, what);
    }

    private static void near(double actual, double expected, double tolerance, String what) {
        if (Math.abs(actual - expected) > tolerance)
            throw new AssertionError(what + " actual=" + actual + " expected=" + expected);
    }
}
