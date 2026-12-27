package dev.amautomix.diagnostics;

import java.util.List;

/** The ledger SELECTED result must pass one occurrence-bound publication gate. */
public final class PolicyPublicationCheck {
    private static TahoePolicySelector.Candidate<String> candidate(String name) {
        return new TahoePolicySelector.Candidate<>(TahoePolicySelector.Algorithm.BEAT_MATCHED,
                8, 10, name);
    }
    private static void expect(TahoePolicyPublication.State state,
                               TahoePolicyPublication.Decision<String> decision, String label) {
        if (decision.state() != state)
            throw new AssertionError(label + " expected=" + state + " actual=" + decision.state());
    }
    public static void main(String[] args) {
        Object occurrence = new Object();
        var gate = new TahoePolicyPublication<String>(occurrence);
        var ledger = new TahoePolicyLedger<String>(occurrence);
        // Incomplete eligible provider: pending, never publishes.
        expect(TahoePolicyPublication.State.WAIT, gate.evaluate(occurrence, ledger.snapshot()), "pending");
        // A known ineligible higher provider cannot hold a completed lower provider.
        ledger.admit(occurrence, TahoePolicySelector.Algorithm.BEAT_MATCHED,
                TahoePolicySelector.Admission.INELIGIBLE);
        var lower = new TahoePolicySelector.Candidate<>(TahoePolicySelector.Algorithm.SMART,
                44, 3.0, "smart");
        ledger.admit(occurrence, TahoePolicySelector.Algorithm.SMART,
                TahoePolicySelector.Admission.ELIGIBLE);
        ledger.candidates(occurrence, TahoePolicySelector.Algorithm.SMART, true, List.of(lower));
        var selected = gate.evaluate(occurrence, ledger.snapshot());
        expect(TahoePolicyPublication.State.PUBLISH, selected, "selected");
        if (selected.algorithm() != TahoePolicySelector.Algorithm.SMART
                || !selected.candidate().payload().equals("smart"))
            throw new AssertionError("wrong selected candidate");
        // Same selection after an unrelated ledger revision must not double-publish.
        ledger.admit(occurrence, TahoePolicySelector.Algorithm.BEAT_MATCHED,
                TahoePolicySelector.Admission.INELIGIBLE);
        expect(TahoePolicyPublication.State.DUPLICATE,
                gate.evaluate(occurrence, ledger.snapshot()), "duplicate");
        // Replacing the selected candidate is a new plan and publishes once.
        var changed = new TahoePolicySelector.Candidate<>(TahoePolicySelector.Algorithm.SMART,
                44, 3.0, "smart-changed");
        ledger.candidates(occurrence, TahoePolicySelector.Algorithm.SMART, true, List.of(changed));
        expect(TahoePolicyPublication.State.PUBLISH,
                gate.evaluate(occurrence, ledger.snapshot()), "changed");
        // A new placement occurrence invalidates the old gate.
        expect(TahoePolicyPublication.State.STALE,
                gate.evaluate(new Object(), ledger.snapshot()), "stale occurrence");
        ledger.invalidate();
        expect(TahoePolicyPublication.State.STALE,
                gate.evaluate(occurrence, ledger.snapshot()), "invalidated");
        // Completed empty ledger is rejection, not pending and not publication.
        var emptyOccurrence = new Object();
        var empty = new TahoePolicyLedger<String>(emptyOccurrence);
        for (var algorithm : TahoePolicySelector.Algorithm.values()) {
            empty.admit(emptyOccurrence, algorithm, TahoePolicySelector.Admission.ELIGIBLE);
            empty.candidates(emptyOccurrence, algorithm, true, List.of());
        }
        var emptyGate = new TahoePolicyPublication<String>(emptyOccurrence);
        expect(TahoePolicyPublication.State.EMPTY,
                emptyGate.evaluate(emptyOccurrence, empty.snapshot()), "completed empty");
        System.out.println("PASS: one occurrence-bound publication gate; pending/empty/stale separated");
    }
}
