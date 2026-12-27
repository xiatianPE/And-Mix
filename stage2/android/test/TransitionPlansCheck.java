package dev.amautomix.diagnostics;

/** DeadAir adapter to the single shared PCM plan. */
public final class TransitionPlansCheck {
    private static void check(boolean value, String label) {
        if (!value) throw new AssertionError(label);
    }
    public static void main(String[] args) {
        var lead = new TahoeDuration.GaplessGain(190.013, 190.313, 1.0, 0.0, 0);
        var follow = new TahoeDuration.GaplessGain(0.0, 0.3, 1.0, 1.0, 64);
        var regions = new TahoeDuration.DeadAirRegions(187.0, 190.313, 0.0, 3.313, lead, follow);
        var plan = TahoeTransitionPlans.deadAir(10, 12, regions);
        check(plan != null, "dead air plan must build");
        check(plan.style() == 0, "dead air style identity");
        check(plan.leadStartUs() == 187_000_000L, "lead start");
        check(plan.followStartUs() == 0L, "follow start");
        check(plan.followEndUs() == 3_313_000L, "follow end");
        check(Math.abs(plan.outgoing().firstRate() - 1.0) < 1e-12, "outgoing unit rate");
        check(Math.abs(plan.incoming().firstRate() - 1.0) < 1e-12, "incoming unit rate");
        var gains = plan.gains();
        check(gains.size() == 2 && gains.get(0).lane() == 0 && gains.get(1).lane() == 1, "two lanes");
        check(Math.abs(gains.get(0).start() - 3.013) < 1e-9, "lead gain transition offset");
        check(Math.abs(gains.get(0).end() - 3.313) < 1e-9, "lead gain end");
        check(Math.abs(gains.get(0).atTransitionTime(3.163) - Math.sqrt(0.5)) < 1e-6, "lead gain ease-in-0.5 mid");
        check(Math.abs(gains.get(0).atTransitionTime(3.313) - 0.0) < 1e-6, "lead gain final");
        check(Math.abs(gains.get(1).atTransitionTime(0.0) - 1.0) < 1e-6, "follow constant gain");
        // Supported 25G83/26B131 curve tags (64 = ease-out-0.5) bind accurately; unknown tags stay unbound.
        var curved = new TahoeDuration.GaplessGain(190.0, 190.3, 1.0, 0.0, 64);
        var bound = TahoeTransitionPlans.deadAir(10, 12,
                new TahoeDuration.DeadAirRegions(187.0, 190.313, 0.0, 3.313, curved, follow));
        check(bound != null && Math.abs(bound.gains().get(0).atTransitionTime(3.075) - 0.5) < 1e-6,
                "ease-out-0.5 gain binds with exact sqrt curve");
        var unknown = new TahoeDuration.GaplessGain(190.0, 190.3, 1.0, 0.0, 99);
        var rejected = new TahoeDuration.DeadAirRegions(187.0, 190.313, 0.0, 3.313, unknown, follow);
        check(TahoeTransitionPlans.deadAir(10, 12, rejected) == null, "unknown curve tag must stay unbound");
        System.out.println("PASS: DeadAir payload converts to unit-rate shared plan with exact gain windows");
    }
}
