package dev.amautomix.diagnostics;

/** The Fallback executor accepts only the shared duration-complexity mask 1;
 * the experiment fixture is the sole exception. This pins the remaining
 * duration-gate assumption separately from the policy decision. */
public final class FallbackGateCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
    public static void main(String[] args) {
        require(TahoeDuration.fallbackExecutable(1, false), "mask 1 must execute");
        require(TahoeDuration.fallbackExecutable(1, true), "mask 1 with fixture must execute");
        require(!TahoeDuration.fallbackExecutable(0, false), "mask 0 must reject");
        require(!TahoeDuration.fallbackExecutable(3, false), "mask 3 must reject");
        require(!TahoeDuration.fallbackExecutable(15, false), "mask 15 must reject");
        require(TahoeDuration.fallbackExecutable(15, true), "fixture may exercise a non-1 mask");
        System.out.println("PASS: fallback duration gate requires mask 1 except the experiment fixture");
    }
}
