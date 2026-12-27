package dev.amautomix.diagnostics;

/** 25A354 dead-air/fallback use an empty factor list and the common reducer.
 * endpointDifference must come from the actual styling pair, not song durations. */
final class TahoeLowerPolicyScore {
    static double score(TahoePolicySelector.Algorithm algorithm, double endpointDifference,
                        boolean lateToEarly) {
        return score(algorithm, endpointDifference, lateToEarly, false);
    }

    /** 25G83: Dead-Air=2.0, Fallback=1.0; 26B131: Dead-Air=1.0, Fallback=1.0. */
    static double score(TahoePolicySelector.Algorithm algorithm, double endpointDifference,
                        boolean lateToEarly, boolean core27) {
        double base = switch (algorithm) {
            case DEAD_AIR -> core27 ? 1.0 : 2.0;
            case FALLBACK -> 1.0;
            default -> throw new IllegalArgumentException("Not a lower policy");
        };
        double term = lateToEarly ? endpointDifference : 0.0;
        return term * 0.001 + base;
    }
    private TahoeLowerPolicyScore() {}
}
