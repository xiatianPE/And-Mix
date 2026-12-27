package dev.amautomix.diagnostics;
import java.util.*;
import java.util.concurrent.*;
import static dev.amautomix.diagnostics.TahoePolicySelector.*;

public final class PolicyLedgerCheck {
    static void require(boolean value, String message) { if (!value) throw new AssertionError(message); }
    public static void main(String[] args) throws Exception {
        for (var algorithm : Algorithm.values()) {
            int required = TahoePolicyQualification.complexity(algorithm);
            require(TahoePolicyQualification.evaluate(algorithm, 1, 3, 15, true) == Admission.ELIGIBLE,
                    "fully observed prerequisites");
            require(TahoePolicyQualification.evaluate(algorithm, 1, 3, 15, null) == Admission.UNKNOWN,
                    "unqueried genre/analysis is not permission");
            require(TahoePolicyQualification.evaluate(algorithm, null, null, 0, null) == Admission.INELIGIBLE,
                    "known duration rejection survives other unknown inputs");
            require(TahoePolicyQualification.evaluate(algorithm, 0, null, null, null) == Admission.INELIGIBLE,
                    "wrong placement rejection");
            if (required > 0) require(TahoePolicyQualification.evaluate(algorithm, null, required-1, null, null)
                    == Admission.INELIGIBLE, "maximum complexity rejection");
        }
        require(TahoePolicyQualification.analysisPrerequisites(Algorithm.FALLBACK,
                null, null, null, null, null) == Boolean.TRUE, "fallback has no analysis gate");
        require(TahoePolicyQualification.analysisPrerequisites(Algorithm.DEAD_AIR,
                null, null, true, null, null) == Boolean.TRUE, "dead-air only requires lead loudness");
        require(TahoePolicyQualification.analysisPrerequisites(Algorithm.SMART,
                true, true, true, null, null) == null, "smart missing follow loudness remains unknown");
        require(TahoePolicyQualification.analysisPrerequisites(Algorithm.SMART,
                true, true, true, false, null) == Boolean.FALSE, "resolved absent follow loudness rejects smart");
        require(TahoePolicyQualification.analysisPrerequisites(Algorithm.BEAT_MATCHED,
                true, true, null, null, null) == null, "beat-specific gates not replaced by structure presence");
        require(TahoePolicyQualification.analysisPrerequisites(Algorithm.BEAT_MATCHED,
                false, null, null, null, null) == Boolean.FALSE, "known absent structure rejects beat");
        var unknownGenre = new TahoeGenreRule.GenreTree(null, Set.of(), Set.of("999999"));
        var allowedGenre = new TahoeGenreRule.GenreTree("4", Set.of(), Set.of("4"));
        require(TahoeGenreRule.allows(Algorithm.SMART, unknownGenre, allowedGenre), "mode2 disjoint-denied case");
        require(!TahoeGenreRule.allows(Algorithm.BEAT_MATCHED, unknownGenre, allowedGenre),
                "default beat requires additional allowed significant IDs on both lanes");
        require(TahoeGenreRule.allows(Algorithm.BEAT_MATCHED, allowedGenre, allowedGenre), "beat allowed IDs");
        require(!TahoeGenreRule.allows(Algorithm.FALLBACK, null, allowedGenre), "missing tree is not empty genre set");
        require(!TahoeGenreRule.allowsAbsent(Algorithm.BEAT_MATCHED), "absent genre rejects beat");
        require(!TahoeGenreRule.allowsAbsent(Algorithm.SMART), "absent genre rejects smart");
        require(!TahoeGenreRule.allowsAbsent(Algorithm.DEAD_AIR), "absent genre rejects dead-air");
        require(!TahoeGenreRule.allowsAbsent(Algorithm.FALLBACK), "Core 26 absent genre rejects fallback");
        require(TahoeGenreRule.allowsAbsent(Algorithm.FALLBACK, true), "Core 27 absent genre allows fallback");
        var emptyGenre = new TahoeGenreRule.GenreTree(null, Set.of(), Set.of());
        require(!TahoeGenreRule.allows(Algorithm.SMART, emptyGenre, allowedGenre), "empty significantIds rejects smart");
        require(!TahoeGenreRule.allows(Algorithm.BEAT_MATCHED, emptyGenre, allowedGenre), "empty significantIds rejects beat");
        var request = TahoePolicyRequest.naturalFullComplexity(40_000_000L, 60_000_000L);
        require(request.placementTag() == 1 && request.maximumComplexity() == 3, "explicit natural full request");
        require(request.outgoingAfter(40.0, 60.0) == Admission.ELIGIBLE, "inclusive after boundary");
        require(request.outgoingAfter(39.999, 60.0) == Admission.INELIGIBLE, "candidate begins before request");
        require(request.outgoingAfter(41.0, 39.999) == Admission.INELIGIBLE, "candidate ends before request");
        require(request.outgoingAfter(Double.NaN, 60.0) == Admission.INELIGIBLE, "NaN region rejected");
        require(TahoePolicyRequest.naturalFullComplexity(40_000_000L, null).outgoingAfter(50, 60)
                == Admission.UNKNOWN, "catalog duration must not replace unavailable asset duration");
        require(TahoePolicyRequest.naturalFullComplexity(-1L, 60_000_000L).validAfterRequest() == Boolean.FALSE,
                "negative native sentinel is not a valid request");
        require(TahoePolicyRequest.naturalFullComplexity(60_000_001L, 60_000_000L).validAfterRequest() == Boolean.FALSE,
                "request past asset end");
        var bothBounds = TahoePolicyRequest.naturalFullComplexity(40_000_000L, 60_000_000L, 20_000_000L);
        require(bothBounds.candidateBounds(40, 60, 20) == Admission.ELIGIBLE, "inclusive incoming song endpoint");
        require(bothBounds.candidateBounds(40, 60, 20.000001) == Admission.INELIGIBLE, "incoming region exceeds asset");
        require(request.candidateBounds(40, 60, 20) == Admission.UNKNOWN, "unknown incoming duration not catalog fallback");
        require(request.candidateBounds(39, 60, 20) == Admission.INELIGIBLE, "known outgoing failure dominates unknown incoming");
        require(TahoePolicyRequest.naturalFullComplexity(40_000_000L, null, 20_000_000L)
                .candidateBounds(40, 60, 21) == Admission.INELIGIBLE, "known incoming failure dominates unknown outgoing");
        var marginReq = TahoePolicyRequest.naturalFullComplexity(
                40_000_000L, 60_000_000L, 20_000_000L, TahoePolicyRequest.DEFAULT_SAFETY_MARGIN_SECONDS);
        require(marginReq.outgoingAfter(50.49, 60.0) == Admission.INELIGIBLE, "safetyMargin rejects before cur+10.5");
        require(marginReq.outgoingAfter(50.5, 60.0) == Admission.ELIGIBLE, "safetyMargin accepts inclusive cur+10.5");
        require(TahoePolicyRequest.naturalFullComplexity(50_000_000L, 60_000_000L, 20_000_000L, 10.5)
                .validAfterRequest() == Boolean.FALSE, "safetyMargin past asset end is invalid");
        require(TahoePolicyRequest.naturalFullComplexity(-1L, 60_000_000L, 20_000_000L, 10.5)
                .validAfterRequest() == Boolean.FALSE, "negative sentinel not hidden by safetyMargin");
        var songBounds = TahoeSongTimingBounds.fromPlanningDuration(190.0);
        require(songBounds.minimumOutgoingStart() == 110.0 && songBounds.minimumOutgoingEnd() == 130.0
                && songBounds.maximumIncomingEnd() == 60.0, "independent original song timing fields");
        var shortBounds = TahoeSongTimingBounds.fromPlanningDuration(45.0);
        require(shortBounds.minimumOutgoingStart() == 43.0 && shortBounds.minimumOutgoingEnd() == 0.0
                && shortBounds.maximumIncomingEnd() == 2.0, "short song timing fields");
        var occurrence = new Object(); var ledger = new TahoePolicyLedger<String>(occurrence);
        ledger.candidates(occurrence, Algorithm.SMART, true,
                List.of(new Candidate<>(Algorithm.SMART, 44, 500, "smart")));
        ledger.admit(occurrence, Algorithm.SMART, Admission.ELIGIBLE);
        ledger.admit(occurrence, Algorithm.BEAT_MATCHED, Admission.ELIGIBLE);
        require(ledger.snapshot().result().status() == Status.SELECTED
                && ledger.snapshot().result().algorithm() == Algorithm.SMART,
                "unfinished beat must not hide a complete smart selection");
        var candidates = new ArrayList<Candidate<String>>();
        candidates.add(new Candidate<>(Algorithm.BEAT_MATCHED, 9, 2, "first"));
        candidates.add(new Candidate<>(Algorithm.BEAT_MATCHED, 12, 2, "tie"));
        ledger.candidates(occurrence, Algorithm.BEAT_MATCHED, true, candidates);
        candidates.clear();
        var saved = ledger.snapshot();
        require(saved.result().candidate().payload().equals("first"), "priority, stable tie and detached input");
        ledger.admit(occurrence, Algorithm.BEAT_MATCHED, Admission.INELIGIBLE);
        require(ledger.snapshot().result().algorithm() == Algorithm.SMART, "ineligible upper strategy");
        require(saved.result().algorithm() == Algorithm.BEAT_MATCHED, "snapshot changed after update");
        ledger.admit(occurrence, Algorithm.BEAT_MATCHED, Admission.ELIGIBLE);
        ledger.candidates(occurrence, Algorithm.BEAT_MATCHED, true, List.of());
        require(ledger.snapshot().result().algorithm() == Algorithm.SMART, "completed empty upper strategy");
        require(!ledger.candidates(new Object(), Algorithm.SMART, true, List.of()), "wrong occurrence accepted");
        try {
            ledger.candidates(occurrence, Algorithm.SMART, true,
                    List.of(new Candidate<>(Algorithm.BEAT_MATCHED, 8, 1, "wrong")));
            throw new AssertionError("cross algorithm candidate accepted");
        } catch (IllegalArgumentException expected) {}
        try {
            ledger.candidates(occurrence, Algorithm.SMART, true,
                    List.of(new Candidate<>(Algorithm.SMART, 8, 1, "wrong")));
            throw new AssertionError("wrong style accepted");
        } catch (IllegalArgumentException expected) {}
        var start = new CountDownLatch(1);
        var late = new java.util.concurrent.atomic.AtomicBoolean(true);
        var worker = new Thread(() -> {
            try { start.await(); } catch (InterruptedException e) { throw new AssertionError(e); }
            late.set(ledger.candidates(occurrence, Algorithm.SMART, true,
                    List.of(new Candidate<>(Algorithm.SMART, 44, 100, "stale"))));
        });
        worker.start(); ledger.invalidate(); start.countDown(); worker.join();
        require(!late.get() && !ledger.snapshot().active() && ledger.snapshot().result().status() == Status.PENDING,
                "late asynchronous update resurrected invalid occurrence");
        require(!ledger.admit(occurrence, Algorithm.BEAT_MATCHED, Admission.ELIGIBLE), "late admission accepted");
        System.out.println("PASS: occurrence policy snapshots, incomplete-provider deferral, priority, stable ties and late-result invalidation");
    }
}
