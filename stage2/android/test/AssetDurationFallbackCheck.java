package dev.amautomix.diagnostics;

/** Pins the policy-bound duration fallback: observed asset duration wins,
 *  a missing asset duration uses the catalog/planning duration, and recreated
 *  PlayerMediaItem wrappers retain observed VOD durations via storeId. */
public final class AssetDurationFallbackCheck {
    public static final class FakeMediaItem {
        private final String storeId;
        public FakeMediaItem(String storeId) {
            this.storeId = storeId;
        }
        public String getSubscriptionStoreId() {
            return storeId;
        }
    }

    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        if (!Long.valueOf(123L).equals(TahoeDuration.policyDurationUs(123L, 456L)))
            throw new AssertionError("observed asset duration must win");
        if (!Long.valueOf(456L).equals(TahoeDuration.policyDurationUs(null, 456L)))
            throw new AssertionError("null asset duration must fall back to catalog");
        if (TahoeDuration.policyDurationUs(null, null) != null)
            throw new AssertionError("both unknown must stay unknown");

        TahoeDuration durations = new TahoeDuration();
        FakeMediaItem itemA = new FakeMediaItem("1440818584");
        FakeMediaItem itemB = new FakeMediaItem("1440818584");
        FakeMediaItem itemC = new FakeMediaItem("1440818584");
        FakeMediaItem itemDyn = new FakeMediaItem("1440818584");

        durations.observe(itemA, 246_000L, 246_583_673L, false);
        require(Long.valueOf(246_583_673L).equals(durations.observedAssetDurationUs(itemB)),
                "distinct wrapper with same storeId must reuse observed asset duration");
        require(Long.valueOf(246_000_000L).equals(durations.catalogDurationUs(itemB)),
                "distinct wrapper with same storeId must reuse catalog duration");

        durations.forget(itemA);
        require(Long.valueOf(246_583_673L).equals(durations.observedAssetDurationUs(itemB)),
                "forgetting old wrapper must preserve storeId fallback");
        require(Long.valueOf(246_000_000L).equals(durations.catalogDurationUs(itemB)),
                "forgetting old wrapper must preserve storeId catalog duration");

        durations.observe(itemB, 246_000L, 246_600_000L, false);
        require(Long.valueOf(246_600_000L).equals(durations.observedAssetDurationUs(itemC)),
                "fresh observe must update storeId fallback");

        durations.observe(itemDyn, 246_000L, 246_600_000L, true);
        require(durations.observedAssetDurationUs(itemDyn) == null,
                "dynamic item entry must win over storeId fallback");
        require(Long.valueOf(246_600_000L).equals(durations.observedAssetDurationUs(itemC)),
                "dynamic observation must not clobber cached VOD storeId duration");

        FakeMediaItem emptyA = new FakeMediaItem("");
        FakeMediaItem emptyB = new FakeMediaItem("");
        FakeMediaItem nullA = new FakeMediaItem(null);
        FakeMediaItem nullB = new FakeMediaItem(null);
        Object plainA = new Object();
        Object plainB = new Object();
        durations.observe(emptyA, 180_000L, 180_500_000L, false);
        durations.observe(nullA, 180_000L, 180_500_000L, false);
        durations.observe(plainA, 180_000L, 180_500_000L, false);
        require(durations.observedAssetDurationUs(emptyB) == null,
                "empty storeId must not share duration");
        require(durations.observedAssetDurationUs(nullB) == null,
                "null storeId must not share duration");
        require(durations.observedAssetDurationUs(plainB) == null,
                "items without storeId accessor must not share duration");

        System.out.println("PASS: policy duration keeps observed asset duration, falls back to catalog, and preserves storeId duration across wrappers");
    }
}
