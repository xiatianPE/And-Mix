package dev.amautomix.diagnostics;

/** .240 regression: Beat may replace an un-admitted Smart plan/predecode. */
public final class TahoePolicyReplacementCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        var beat = TahoePolicySelector.Algorithm.BEAT_MATCHED;
        var smart = TahoePolicySelector.Algorithm.SMART;

        require(TahoePolicyReplacement.mayReplaceFrozen(smart, beat, false),
                "Beat must replace an un-admitted Smart plan");
        require(!TahoePolicyReplacement.mayReplaceFrozen(smart, beat, true),
                "admitted Smart plan must stay immutable");
        require(!TahoePolicyReplacement.mayReplaceFrozen(beat, smart, false),
                "Smart must not replace Beat through the late path");
        require(!TahoePolicyReplacement.mayReplaceFrozen(smart, smart, false),
                "same algorithm is not a replacement");

        require(TahoePolicyReplacement.maySuspendSmartPreparation("BEAT_MATCHED", false),
                "un-admitted Smart predecode must yield to Beat");
        require(!TahoePolicyReplacement.maySuspendSmartPreparation("BEAT_MATCHED", true),
                "admitted Smart predecode must not be suspended");
        require(!TahoePolicyReplacement.maySuspendSmartPreparation("SMART", false),
                "current Smart plan must keep its predecode");

        System.out.println("PASS: Beat replaces only an un-admitted Smart plan and predecode");
    }
}
