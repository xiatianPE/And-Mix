package dev.amautomix.diagnostics;

/** Host regression for the DSPGraph bypa lifecycle. */
public final class TahoeGraphBypassCheck {
    public static void main(String[] args) {
        var graph = new TahoeGraphBypass();
        if (!graph.bypassed()) throw new AssertionError("graph must load bypassed");
        graph.enable();
        if (graph.bypassed()) throw new AssertionError("arm must enable effects");
        graph.reset();
        if (!graph.bypassed()) throw new AssertionError("reset must restore bypa=1");
        System.out.println("PASS: bypa lifecycle load=1 arm=0 reset=1");
    }
}
