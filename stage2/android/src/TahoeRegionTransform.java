package dev.amautomix.diagnostics;

import java.util.List;

/**
 * 25G83 region-transform classification.
 *
 * <p>{@code 0x27eccb9e0} is the Scaled orchestrator: comparison result 0
 * selects Doubled, 1 selects Copy, anything else selects Halved. The selector
 * value is the same byte written at {@code +0xa9} (our multiplier field).
 * In 25G83 {@code 0x27ecca9ec}, {@code 0x27eccc0c0} Truncated is stacked on top
 * of the Scaled incoming region when preparing style spans; this helper models
 * each step's result distinctly for unit testing.
 */
final class TahoeRegionTransform {
    enum Kind { DOUBLED, COPY, HALVED, TRUNCATED }

    record Result(Kind kind, int multiplier, TahoeDuration.Candidate candidate) {
        Result {
            if (kind == null || candidate == null) throw new IllegalArgumentException("incomplete transform");
        }
    }

    static Kind kindFor(int multiplier) {
        return switch (multiplier) {
            case 0 -> Kind.DOUBLED;
            case 1 -> Kind.COPY;
            case 2 -> Kind.HALVED;
            default -> null;
        };
    }

    static Result scaled(TahoeDuration.BoundaryTable boundaries, int multiplier,
                         TahoeDuration.Candidate incoming, List<TahoeFlexEvent> events) {
        Kind kind = kindFor(multiplier);
        if (kind == null || boundaries == null || incoming == null || events == null) return null;
        var candidate = boundaries.scaledCandidate(multiplier, incoming, events);
        return candidate == null ? null : new Result(kind, multiplier, candidate);
    }

    /** Independent Truncated path. It never carries a Scaled kind. */
    static Result truncated(TahoeDuration.PreparedBeatPair prepared, int multiplier) {
        if (prepared == null || kindFor(multiplier) == null) return null;
        return new Result(Kind.TRUNCATED, multiplier, prepared.incoming());
    }

    private TahoeRegionTransform() {}
}
