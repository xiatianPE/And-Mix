package dev.amautomix.diagnostics;

import java.util.List;

public final class TahoeTransitionStrategyCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        require(TahoeTransitionStrategy.strategyId(TahoePolicySelector.Algorithm.SMART) == 0,
                "Smart id");
        require(TahoeTransitionStrategy.strategyId(TahoePolicySelector.Algorithm.DEAD_AIR) == 1,
                "DeadAir id");
        require(TahoeTransitionStrategy.strategyId(TahoePolicySelector.Algorithm.FALLBACK) == 2,
                "Fallback id");
        require(TahoeTransitionStrategy.strategyId(TahoePolicySelector.Algorithm.BEAT_MATCHED) == 3,
                "Beat id");
        require(TahoeTransitionStrategy.OUTER_ORDER.equals(List.of(
                        TahoePolicySelector.Algorithm.BEAT_MATCHED,
                        TahoePolicySelector.Algorithm.SMART,
                        TahoePolicySelector.Algorithm.DEAD_AIR,
                        TahoePolicySelector.Algorithm.FALLBACK)),
                "outer order Beat -> Smart -> DeadAir -> Fallback (25G83 0x27ece4e10)");

        require(TahoeTransitionStrategy.mayUpgradeToBeat(
                        TahoePolicySelector.Algorithm.SMART, false),
                "late Beat may upgrade Smart before crossfade");
        require(!TahoeTransitionStrategy.mayUpgradeToBeat(
                        TahoePolicySelector.Algorithm.SMART, true),
                "late Beat must not change an in-progress crossfade");
        require(!TahoeTransitionStrategy.mayUpgradeToBeat(
                        TahoePolicySelector.Algorithm.BEAT_MATCHED, false),
                "Beat cannot upgrade to itself");
        require(TahoePolicyReplacement.mayReplaceFrozen(
                        TahoePolicySelector.Algorithm.SMART,
                        TahoePolicySelector.Algorithm.BEAT_MATCHED, false, false),
                "replacement before crossfade");
        require(!TahoePolicyReplacement.mayReplaceFrozen(
                        TahoePolicySelector.Algorithm.SMART,
                        TahoePolicySelector.Algorithm.BEAT_MATCHED, false, true),
                "replacement rejected after crossfade starts");
        require(!TahoePolicyReplacement.mayReplaceFrozen(
                        TahoePolicySelector.Algorithm.SMART,
                        TahoePolicySelector.Algorithm.BEAT_MATCHED, true, false),
                "replacement rejected after admission");
        require(!TahoeTransitionStrategy.UNVERIFIED_OUTER_ARBITRATION.isEmpty(),
                "outer arbitration must be explicitly marked unverified");
        System.out.println("PASS: Transition.Algorithm ids, deterministic outer order, pre-crossfade upgrade");
    }
}
