package dev.amautomix.diagnostics;
import java.util.*;
public final class PolicySelectorCheck {
    static TahoePolicySelector.Attempt<String> eligible(TahoePolicySelector.Algorithm a,int style,double score) {
        return new TahoePolicySelector.Attempt<>(TahoePolicySelector.Admission.ELIGIBLE,
                List.of(new TahoePolicySelector.Candidate<>(a,style,score,"plan")));
    }
    public static void main(String[] args) {
        var seen=new ArrayList<TahoePolicySelector.Algorithm>();
        var result=TahoePolicySelector.select(a->{seen.add(a);return eligible(a,3,1);});
        if(result.algorithm()!=TahoePolicySelector.Algorithm.BEAT_MATCHED || seen.size()!=1)throw new AssertionError("priority");
        seen.clear();
        result=TahoePolicySelector.select(a->{seen.add(a);return new TahoePolicySelector.Attempt<String>(TahoePolicySelector.Admission.UNKNOWN,List.of());});
        if(result.status()!=TahoePolicySelector.Status.PENDING || seen.size()!=4
                || result.algorithm()!=TahoePolicySelector.Algorithm.BEAT_MATCHED)
            throw new AssertionError("unknown deferral must not short-circuit later providers");
        seen.clear();
        result=TahoePolicySelector.select(a->{
            seen.add(a);
            return a==TahoePolicySelector.Algorithm.SMART
                    ? eligible(a,44,3) : new TahoePolicySelector.Attempt<String>(
                            TahoePolicySelector.Admission.UNKNOWN,List.of());
        });
        if(result.status()!=TahoePolicySelector.Status.SELECTED
                || result.algorithm()!=TahoePolicySelector.Algorithm.SMART
                || seen.size()!=2)
            throw new AssertionError("unknown Beat must not block a selected Smart plan");
        result=TahoePolicySelector.select(a->eligible(a,1,a==TahoePolicySelector.Algorithm.FALLBACK?1:0));
        if(result.algorithm()!=TahoePolicySelector.Algorithm.FALLBACK)throw new AssertionError("empty upper layers");
        result=TahoePolicySelector.select(a->new TahoePolicySelector.Attempt<>(TahoePolicySelector.Admission.ELIGIBLE,
          List.of(new TahoePolicySelector.Candidate<>(a,8,2.,"first"),new TahoePolicySelector.Candidate<>(a,9,2.,"second"))));
        if(!result.candidate().payload().equals("first"))throw new AssertionError("tie order");
        result=TahoePolicySelector.select(a->eligible(a,3,Double.NaN));
        if(result.status()!=TahoePolicySelector.Status.NONE)throw new AssertionError("nonfinite input");
        // Core 27 Preferred tier arbitration: Beat > (Smart + DeadAir combined DJB2) > Fallback.
        var c27Beat = TahoePolicySelector.selectCore27(a -> eligible(a, a == TahoePolicySelector.Algorithm.BEAT_MATCHED ? 18 : 44, 50), 0L);
        if (c27Beat.algorithm() != TahoePolicySelector.Algorithm.BEAT_MATCHED) throw new AssertionError("core27 beat tier");
        // When Beat is empty, Smart (score=10) + DeadAir (score=100) are pooled together for DJB2 draw
        // (millipoints: DeadAir [0..100000), Smart [100000..110000)).
        TahoePolicySelector.Provider<String> midPool = a -> {
            if (a == TahoePolicySelector.Algorithm.BEAT_MATCHED) return new TahoePolicySelector.Attempt<>(TahoePolicySelector.Admission.ELIGIBLE, List.of());
            if (a == TahoePolicySelector.Algorithm.SMART) return eligible(a, 44, 10.0);
            if (a == TahoePolicySelector.Algorithm.DEAD_AIR) return eligible(a, 0, 100.0);
            return eligible(a, 1, 1.0);
        };
        if (TahoePolicySelector.selectCore27(midPool, 0L).algorithm() != TahoePolicySelector.Algorithm.DEAD_AIR) {
            throw new AssertionError("core27 mid tier seed=0 must pick DeadAir [0..100000)");
        }
        if (TahoePolicySelector.selectCore27(midPool, 105_000L).algorithm() != TahoePolicySelector.Algorithm.SMART) {
            throw new AssertionError("core27 mid tier seed=105000 must pick Smart [100000..110000)");
        }
        // Core 26 vs Core 27 absent-genre isolation (C26-01):
        if (TahoeGenreRule.allowsAbsent(TahoePolicySelector.Algorithm.FALLBACK, false)) {
            throw new AssertionError("Core 26 (25G83) must reject absent genres on Fallback");
        }
        if (!TahoeGenreRule.allowsAbsent(TahoePolicySelector.Algorithm.FALLBACK, true)) {
            throw new AssertionError("Core 27 (26B131) must allow absent genres on Fallback");
        }
        if (TahoeGenreRule.allowsAbsent(TahoePolicySelector.Algorithm.BEAT_MATCHED, true)
                || TahoeGenreRule.allowsAbsent(TahoePolicySelector.Algorithm.SMART, true)
                || TahoeGenreRule.allowsAbsent(TahoePolicySelector.Algorithm.DEAD_AIR, true)) {
            throw new AssertionError("Core 27 must reject absent genres on non-Fallback strategies");
        }
        System.out.println("PASS: strategy priority, Core 27 tier draw, absent-genre isolation, unknown deferral, fallback, stable ties and invalid scores");
    }
}
