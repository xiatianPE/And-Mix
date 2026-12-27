package dev.amautomix.diagnostics;

/** Host regression for the _SonicKit_MusicKit complexity downgrade. */
public final class TahoeAssetComplexityCheck {
    public static void main(String[] args) {
        if (TahoeAssetComplexity.allowedMask(true, true, false, false, false, false)
                != TahoeTransitionComplexity.ALL_ALGORITHMS)
            throw new AssertionError("stereo double-subscription must keep full");
        if (TahoeAssetComplexity.allowedMask(false, true, false, false, false, false)
                != TahoeTransitionComplexity.FALLBACK_ONLY)
            throw new AssertionError("non-subscription must downgrade to fallback");
        if (TahoeAssetComplexity.allowedMask(true, true, true, false, true, false)
                != TahoeAssetComplexity.SMART_OR_FALLBACK)
            throw new AssertionError("outgoing spatial + outgoing missing edit list must downgrade to smart");
        if (TahoeAssetComplexity.allowedMask(true, true, false, true, false, true)
                != TahoeAssetComplexity.SMART_OR_FALLBACK)
            throw new AssertionError("incoming spatial + incoming missing edit list must downgrade to smart");
        if (TahoeAssetComplexity.allowedMask(true, true, true, false, false, true)
                != TahoeTransitionComplexity.ALL_ALGORITHMS)
            throw new AssertionError("cross-track spatial/missing edit list must not downgrade");
        if (TahoeAssetComplexity.allowedMask(null, true, false, false, false, false)
                != TahoeTransitionComplexity.ALL_ALGORITHMS)
            throw new AssertionError("unknown subscription must not downgrade");
        if (!TahoeAssetComplexity.smartTransitionsBlocked(false, true)
                || !TahoeAssetComplexity.smartTransitionsBlocked(true, false)
                || !TahoeAssetComplexity.smartTransitionsBlocked(false, null))
            throw new AssertionError("explicit supportsSmartTransitions=false must block");
        if (TahoeAssetComplexity.smartTransitionsBlocked(true, true)
                || TahoeAssetComplexity.smartTransitionsBlocked(null, true)
                || TahoeAssetComplexity.smartTransitionsBlocked(null, null))
            throw new AssertionError("true or unknown supportsSmartTransitions must not block");
        if (TahoeAssetComplexity.applySmartTransitionsGate(TahoeTransitionComplexity.ALL_ALGORITHMS, false, true) != 0)
            throw new AssertionError("blocked gate must zero allowed mask");
        if (TahoeAssetComplexity.applySmartTransitionsGate(TahoeTransitionComplexity.ALL_ALGORITHMS, null, true)
                != TahoeTransitionComplexity.ALL_ALGORITHMS)
            throw new AssertionError("unblocked gate must preserve allowed mask");
        System.out.println("PASS: asset complexity downgrade matches 25G83 loadTransitionData");
    }
}
