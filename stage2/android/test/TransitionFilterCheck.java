package dev.amautomix.diagnostics;

import java.util.List;

/** Filter state selects effects strictly by lane and kind. */
public final class TransitionFilterCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static TahoeDuration.StyleEightEffect effect(int lane, int kind) {
        return new TahoeDuration.StyleEightEffect(lane, kind, 0, 0, 1, 1, 0);
    }

    public static void main(String[] args) {
        var effects = List.of(
                effect(0, 1),  // outgoing low-pass
                effect(1, 2),  // incoming high-pass
                effect(1, 1),  // incoming low-pass
                effect(0, 2)); // outgoing high-pass (ignored by active())

        var outgoing = new TransitionFilter(null, effects, false);
        require(outgoing.lowPass != null, "outgoing low-pass");
        require(outgoing.highPass != null, "outgoing high-pass parsed");
        require(outgoing.active(), "outgoing active via low-pass");

        var incoming = new TransitionFilter(null, effects, true);
        require(incoming.lowPass != null && incoming.highPass != null, "incoming both filters");
        require(incoming.active(), "incoming active");

        var none = new TransitionFilter(null, List.of(effect(0, 1)), true);
        require(none.lowPass == null && none.highPass == null, "incoming ignores outgoing lane");
        require(!none.active(), "inactive without lane effects");

        var empty = new TransitionFilter(null, null, false);
        require(!empty.active(), "null effects safe");

        System.out.println("PASS: transition filter lane/kind selection and activity");
    }
}
