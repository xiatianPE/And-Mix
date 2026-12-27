package dev.amautomix.diagnostics;

import java.util.List;

/** Pins the documented first-time-signature approximation: count scale-0
 *  beat events strictly between the first two bar events (scale >= 1). This is
 *  not the original track field; the test exists so the approximation cannot
 *  drift silently after the bar grid moved from 4-bar segments to bars. */
public final class FirstTimeSignatureCheck {
    private static TahoeFlexEvent event(double time, int scale) {
        return new TahoeFlexEvent(time, scale, 0.5);
    }
    private static void eq(Object actual, Object expected, String label) {
        if (!java.util.Objects.equals(actual, expected))
            throw new AssertionError(label + " actual=" + actual + " expected=" + expected);
    }
    public static void main(String[] args) {
        // bar, 3 beats, bar -> 3
        eq(TahoeFlexEvent.firstTimeSignature(List.of(
                event(0.0, 1), event(0.5, 0), event(1.0, 0), event(1.5, 0), event(2.0, 1))),
                3L, "three beats");
        // section/segment boundaries are still bars; beats between them count
        eq(TahoeFlexEvent.firstTimeSignature(List.of(
                event(0.0, 3), event(0.5, 0), event(1.0, 0),
                event(2.0, 2), event(2.5, 0), event(3.0, 1))),
                2L, "first bar pair counts beats");
        // fewer than two bars -> unavailable
        eq(TahoeFlexEvent.firstTimeSignature(List.of(event(0.0, 1), event(0.5, 0))),
                null, "one bar");
        // no beat between the first two bars -> unavailable
        eq(TahoeFlexEvent.firstTimeSignature(List.of(event(0.0, 1), event(1.0, 1))),
                null, "no beats between bars");
        System.out.println("PASS: first-time-signature approximation is pinned (bar grid, three/two beats, null cases)");
    }
}
