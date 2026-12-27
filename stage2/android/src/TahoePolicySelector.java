package dev.amautomix.diagnostics;

import java.util.List;
import java.util.Objects;

/** Ordered strategy dispatch. Unknown is adapter uncertainty, not Tahoe rejection. */
final class TahoePolicySelector {
    enum Algorithm { BEAT_MATCHED, SMART, DEAD_AIR, FALLBACK }
    enum Admission { ELIGIBLE, INELIGIBLE, UNKNOWN }
    enum Status { SELECTED, PENDING, NONE }
    record Candidate<T>(Algorithm algorithm, int styleId, double score, T payload) {
        Candidate { Objects.requireNonNull(algorithm); Objects.requireNonNull(payload); }
    }
    record Attempt<T>(Admission admission, List<Candidate<T>> candidates) {
        Attempt { Objects.requireNonNull(admission); candidates=List.copyOf(candidates); }
    }
    record Result<T>(Status status, Algorithm algorithm, Candidate<T> candidate) {}
    @FunctionalInterface interface Provider<T> { Attempt<T> evaluate(Algorithm algorithm); }

    static <T> Result<T> select(Provider<T> provider) {
        Algorithm waiting = null;
        // Deterministic outer adapter order: Beat -> Smart -> DeadAir -> Fallback
        // (matching TahoeTransitionStrategy.OUTER_ORDER).
        // Music.app is outside the extracted tree, so this order is explicitly
        // TahoeTransitionStrategy.UNVERIFIED_OUTER_ARBITRATION, never a claim
        // about the original app's private policy.
        for (var algorithm : TahoeTransitionStrategy.OUTER_ORDER) {
            var attempt=Objects.requireNonNull(provider.evaluate(algorithm));
            // An unknown provider is only a deferral candidate. Keep looking:
            // a lower-priority strategy may still have a resolved plan. The old
            // early return let one missing Beat field hold Smart/DeadAir forever.
            if (attempt.admission()==Admission.UNKNOWN) {
                if (waiting == null) waiting = algorithm;
                continue;
            }
            if (attempt.admission()==Admission.INELIGIBLE) continue;
            Candidate<T> best=null;
            for(var candidate:attempt.candidates()) {
                if(candidate.algorithm()!=algorithm) throw new IllegalArgumentException("Cross-strategy candidate");
                // Proven finite positive ordering; reject nonfinite adapter inputs explicitly.
                if(!Double.isFinite(candidate.score()) || candidate.score()<=0) continue;
                if(best==null || candidate.score()>best.score()) best=candidate;
            }
            if(best!=null) return new Result<>(Status.SELECTED,algorithm,best);
        }
        if (waiting != null) return new Result<>(Status.PENDING, waiting, null);
        return new Result<>(Status.NONE,null,null);
    }

    /** 26B131 Preferred tier arbitration (0x2b5ec6c78 / 0x2b5ec765c):
     *  Tier 1 = BEAT_MATCHED, Tier 2 = SMART + DEAD_AIR combined, Tier 3 = FALLBACK.
     *  Within the highest non-empty tier, candidates are ordered by (score desc, styleId asc)
     *  and drawn using truncated integer millipoints (long)(score * 1000.0) with DJB2 seed. */
    static <T> Result<T> selectCore27(Provider<T> provider, long djb2Seed) {
        Algorithm waiting = null;
        var beatAttempt = Objects.requireNonNull(provider.evaluate(Algorithm.BEAT_MATCHED));
        if (beatAttempt.admission() == Admission.UNKNOWN) {
            waiting = Algorithm.BEAT_MATCHED;
        } else if (beatAttempt.admission() == Admission.ELIGIBLE) {
            var chosen = drawWeighted27(djb2Seed, validCandidates(Algorithm.BEAT_MATCHED, beatAttempt.candidates()));
            if (chosen != null) return new Result<>(Status.SELECTED, chosen.algorithm(), chosen);
        }
        var smartAttempt = Objects.requireNonNull(provider.evaluate(Algorithm.SMART));
        var deadAirAttempt = Objects.requireNonNull(provider.evaluate(Algorithm.DEAD_AIR));
        if (smartAttempt.admission() == Admission.UNKNOWN && waiting == null) {
            waiting = Algorithm.SMART;
        }
        if (deadAirAttempt.admission() == Admission.UNKNOWN && waiting == null) {
            waiting = Algorithm.DEAD_AIR;
        }
        var tier2 = new java.util.ArrayList<Candidate<T>>();
        if (smartAttempt.admission() == Admission.ELIGIBLE) {
            tier2.addAll(validCandidates(Algorithm.SMART, smartAttempt.candidates()));
        }
        if (deadAirAttempt.admission() == Admission.ELIGIBLE) {
            tier2.addAll(validCandidates(Algorithm.DEAD_AIR, deadAirAttempt.candidates()));
        }
        if (!tier2.isEmpty()) {
            var chosen = drawWeighted27(djb2Seed, tier2);
            if (chosen != null) return new Result<>(Status.SELECTED, chosen.algorithm(), chosen);
        }
        var fallbackAttempt = Objects.requireNonNull(provider.evaluate(Algorithm.FALLBACK));
        if (fallbackAttempt.admission() == Admission.UNKNOWN && waiting == null) {
            waiting = Algorithm.FALLBACK;
        } else if (fallbackAttempt.admission() == Admission.ELIGIBLE) {
            var chosen = drawWeighted27(djb2Seed, validCandidates(Algorithm.FALLBACK, fallbackAttempt.candidates()));
            if (chosen != null) return new Result<>(Status.SELECTED, chosen.algorithm(), chosen);
        }
        if (waiting != null) return new Result<>(Status.PENDING, waiting, null);
        return new Result<>(Status.NONE, null, null);
    }

    private static <T> List<Candidate<T>> validCandidates(Algorithm expected, List<Candidate<T>> candidates) {
        var out = new java.util.ArrayList<Candidate<T>>(candidates.size());
        for (var candidate : candidates) {
            if (candidate.algorithm() != expected) throw new IllegalArgumentException("Cross-strategy candidate");
            if (!Double.isFinite(candidate.score()) || candidate.score() <= 0) continue;
            out.add(candidate);
        }
        return out;
    }

    private static <T> Candidate<T> drawWeighted27(long seed, List<Candidate<T>> candidates) {
        if (candidates.isEmpty()) return null;
        var ordered = new java.util.ArrayList<>(candidates);
        ordered.sort(java.util.Comparator.<Candidate<T>>comparingDouble(Candidate::score).reversed()
                .thenComparingInt(Candidate::styleId));
        long total = 0;
        for (var candidate : ordered) total += (long) (candidate.score() * 1000.0);
        if (total == 0) return ordered.get(0);
        long draw = Long.remainderUnsigned(seed, total);
        for (var candidate : ordered) {
            draw -= (long) (candidate.score() * 1000.0);
            if (draw < 0) return candidate;
        }
        return ordered.get(0);
    }
    private TahoePolicySelector() {}
}
