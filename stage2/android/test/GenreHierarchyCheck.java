package dev.amautomix.diagnostics;

import java.util.*;

/** Observed parent edges from the real .20 device run plus forest validation. */
public final class GenreHierarchyCheck {
    private static void eq(Object actual, Object expected, String label) {
        if (!Objects.equals(actual, expected))
            throw new AssertionError(label + " actual=" + actual + " expected=" + expected);
    }
    public static void main(String[] args) {
        // Real outgoing pair: ids order [17,34], edge 17 -> 34.
        var outgoing = TahoeGenreHierarchy.build(List.of("17", "34"), Map.of("17", "34"));
        eq(outgoing.reason(), "resolved", "outgoing reason");
        eq(outgoing.tree().rootId(), "34", "outgoing root");
        eq(outgoing.tree().mainId(), "17", "outgoing main");
        eq(outgoing.tree().ancestorIds(), Set.of("34"), "outgoing ancestors");
        eq(outgoing.tree().descendantIds(), Set.of(), "outgoing descendants");
        eq(outgoing.tree().significantIds(), Set.of("17"), "outgoing significant");
        // Real incoming pair: ids order [7,34], edge 7 -> 34.
        var incoming = TahoeGenreHierarchy.build(List.of("7", "34"), Map.of("7", "34"));
        eq(incoming.tree().rootId(), "34", "incoming root");
        eq(incoming.tree().mainId(), "7", "incoming main");
        eq(incoming.tree().significantIds(), Set.of("7"), "incoming significant");
        // New .30 observations: [20,34] and [21,34] are real main genres but
        // neither passes the Beat additional allowed table.
        for (var main : List.of("20", "21")) {
            var observed = TahoeGenreHierarchy.build(List.of(main, "34"), Map.of(main, "34"));
            eq(observed.tree().rootId(), "34", main + " root");
            eq(observed.tree().mainId(), main, main + " main");
            eq(observed.tree().significantIds(), Set.of(main), main + " significant");
            if (TahoeGenreRule.allowsBeatAdditional(rule(observed.tree()), rule(incoming.tree())))
                throw new AssertionError(main + " is not in ALLOWED and must not pass Beat additional");
            if (!TahoeGenreRule.allows(TahoePolicySelector.Algorithm.SMART,
                    rule(observed.tree()), rule(incoming.tree())))
                throw new AssertionError(main + " should still pass the mode-2 genre table");
        }
        // Single observed genre with no parent: it is its own root and main.
        var single = TahoeGenreHierarchy.build(List.of("6797345821"), Map.of());
        eq(single.tree().rootId(), "6797345821", "single root");
        eq(single.tree().mainId(), "6797345821", "single main");
        eq(single.tree().ancestorIds(), Set.of(), "single ancestors");
        eq(single.tree().significantIds(), Set.of("6797345821"), "single significant");
        // Multiple roots cannot be identified as one hierarchy.
        eq(TahoeGenreHierarchy.build(List.of("17", "7"), Map.of()).reason(),
                "multiple-root-genres", "multiple roots");
        // A parent outside the observed set is a missing layer, not an orphan guess.
        eq(TahoeGenreHierarchy.build(List.of("17"), Map.of("17", "99")).reason(),
                "missing-parent-node", "missing parent");
        // A cycle must not become a tree.
        eq(TahoeGenreHierarchy.build(List.of("17", "34"), Map.of("17", "34", "34", "17")).reason(),
                "genre-cycle", "cycle");
        // Sibling genres: first-specific is main, the other remains significant.
        var siblings = TahoeGenreHierarchy.build(List.of("17", "7", "34"),
                Map.of("17", "34", "7", "34"));
        eq(siblings.tree().mainId(), "17", "sibling main order");
        eq(siblings.tree().significantIds(), Set.of("17", "7"), "sibling significant");
        eq(siblings.tree().descendantIds(), Set.of(), "sibling descendants");
        // Real pair 17/7 under root34 passes both original genre modes.
        if (!TahoeGenreRule.allows(TahoePolicySelector.Algorithm.BEAT_MATCHED,
                rule(outgoing.tree()), rule(incoming.tree())))
            throw new AssertionError("observed 17/7 pair must pass Beat genre rules");
        // A song with only the root id 34 has no significant allowed genre.
        if (TahoeGenreRule.allows(TahoePolicySelector.Algorithm.BEAT_MATCHED,
                rule(single.tree()), rule(single.tree())))
            throw new AssertionError("root-only 34 must not pass Beat mode0");
        // 25G83/26B131 52/89 genre table check (D2-01).
        for (String id : List.of("1116", "1117", "1119")) {
            var g = new TahoeGenreRule.GenreTree(id, Set.of(), Set.of(id));
            if (!TahoeGenreRule.allows(TahoePolicySelector.Algorithm.BEAT_MATCHED, g, g))
                throw new AssertionError("25G83/26B131 ALLOWED must include " + id);
        }
        var oldAllowed12 = new TahoeGenreRule.GenreTree("12", Set.of(), Set.of("12"));
        if (TahoeGenreRule.allows(TahoePolicySelector.Algorithm.BEAT_MATCHED, oldAllowed12, oldAllowed12))
            throw new AssertionError("25G83/26B131 ALLOWED must exclude stale 25A354 id 12");
        var denied11 = new TahoeGenreRule.GenreTree("11", Set.of(), Set.of("11"));
        if (TahoeGenreRule.allows(TahoePolicySelector.Algorithm.SMART, denied11, denied11))
            throw new AssertionError("25G83/26B131 DENIED must include 11");
        for (String id : List.of("1002", "1115", "1118", "1122", "1123", "1124", "1194")) {
            var g = new TahoeGenreRule.GenreTree(id, Set.of(), Set.of(id));
            if (!TahoeGenreRule.allows(TahoePolicySelector.Algorithm.SMART, g, g))
                throw new AssertionError("25G83/26B131 DENIED must exclude stale 25A354 id " + id);
        }
        System.out.println("PASS: observed parent-edge GenreTree, unique root, main order and missing layers");
    }

    private static TahoeGenreRule.GenreTree rule(TahoeGenreHierarchy.Tree tree) {
        return new TahoeGenreRule.GenreTree(tree.mainId(), tree.descendantIds(), tree.significantIds());
    }
}
