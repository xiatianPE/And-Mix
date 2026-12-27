package dev.amautomix.diagnostics;
import java.util.List;
import java.util.Objects;

/** Resolved recipe consumed consistently by rate, filter, gain and output bindings. */
record TahoeBeatMatchedPlan(int style, int lead, int follow, long leadStartUs,
                            long followStartUs, long followEndUs,
                            TahoeDuration.ScheduleLane outgoing,
                            TahoeDuration.ScheduleLane incoming,
                            List<TahoeDuration.StyleEightGain> gains,
                            List<TahoeDuration.StyleEightEffect> effects,
                            List<TahoeDuration.RateRamp> outgoingRates,
                            List<TahoeDuration.RateRamp> incomingRates) {
    TahoeBeatMatchedPlan {
        if (!TahoeStyleCatalog.containsAny(TahoePolicySelector.Algorithm.BEAT_MATCHED,style) && style != 0)
            throw new IllegalArgumentException("Unknown beat recipe");
        Objects.requireNonNull(outgoing); Objects.requireNonNull(incoming);
        if(outgoing.steps()==0 || incoming.steps()==0) throw new IllegalArgumentException("Empty resolved schedule");
        gains=List.copyOf(gains); effects=List.copyOf(effects);
        outgoingRates=outgoingRates==null?List.of():List.copyOf(outgoingRates);
        incomingRates=incomingRates==null?List.of():List.copyOf(incomingRates);
        if(leadStartUs<0 || followStartUs<0 || followEndUs<followStartUs)
            throw new IllegalArgumentException("Invalid recipe endpoints");
    }
    TahoeBeatMatchedPlan(int style, int lead, int follow, long leadStartUs,
                         long followStartUs, long followEndUs,
                         TahoeDuration.ScheduleLane outgoing,
                         TahoeDuration.ScheduleLane incoming,
                         List<TahoeDuration.StyleEightGain> gains,
                         List<TahoeDuration.StyleEightEffect> effects) {
        this(style, lead, follow, leadStartUs, followStartUs, followEndUs, outgoing, incoming,
                gains, effects, List.of(), List.of());
    }

    boolean sameTiming(TahoeBeatMatchedPlan other) {
        return other!=null && style==other.style && lead==other.lead && follow==other.follow
            && leadStartUs==other.leadStartUs && followStartUs==other.followStartUs
            && followEndUs==other.followEndUs
            && outgoing.stepValues().equals(other.outgoing.stepValues())
            && incoming.stepValues().equals(other.incoming.stepValues())
            && gains.equals(other.gains) && effects.equals(other.effects)
            && outgoingRates.equals(other.outgoingRates)
            && incomingRates.equals(other.incomingRates);
    }

    TahoeBeatMatchedPlan withSpatialAlignment(TahoeSpatialTiming.MappedRegions mapped) {
        if (mapped == null) return null;
        if (Math.abs(mapped.outgoingStart() - outgoing.songStart()) < 1e-6
                && Math.abs(mapped.incomingStart() - incoming.songStart()) < 1e-6
                && Math.abs(mapped.outgoingEnd() - outgoing.songEnd()) < 1e-6
                && Math.abs(mapped.incomingEnd() - incoming.songEnd()) < 1e-6) {
            return this;
        }
        double outDelta = (mapped.outgoingStart() - mapped.leadingTruncation()) - outgoing.songStart();
        double inDelta = (mapped.incomingStart() - mapped.leadingTruncation()) - incoming.songStart();
        var newOutLane = (mapped.leadingTruncation() > 0.0 || mapped.trailingTruncation() > 0.0)
                ? outgoing.shiftedAndClamped(outDelta, mapped.outgoingStart(), mapped.outgoingEnd())
                : outgoing.shiftedBy(outDelta);
        var newInLane = (mapped.leadingTruncation() > 0.0 || mapped.trailingTruncation() > 0.0)
                ? incoming.shiftedAndClamped(inDelta, mapped.incomingStart(), mapped.incomingEnd())
                : incoming.shiftedBy(inDelta);
        var newOutRates = TahoeTransitionPlan.shiftAndClampRateRamps(
                outgoingRates, outDelta, mapped.outgoingStart(), mapped.outgoingEnd());
        var newInRates = TahoeTransitionPlan.shiftAndClampRateRamps(
                incomingRates, inDelta, mapped.incomingStart(), mapped.incomingEnd());
        var newEffects = new java.util.ArrayList<TahoeDuration.StyleEightEffect>(effects.size());
        for (var ef : effects) {
            double d = ef.lane() == 0 ? outDelta : inDelta;
            double lo = ef.lane() == 0 ? mapped.outgoingStart() : mapped.incomingStart();
            double hi = ef.lane() == 0 ? mapped.outgoingEnd() : mapped.incomingEnd();
            double s = Math.max(lo, Math.min(hi, ef.start() + d));
            double e = Math.max(s, Math.min(hi, ef.end() + d));
            newEffects.add(new TahoeDuration.StyleEightEffect(ef.lane(), ef.kind(), ef.curve(),
                    s, e, ef.first(), ef.last()));
        }
        var newGains = TahoeTransitionPlan.clampGains(gains,
                mapped.outgoingEnd() - mapped.outgoingStart(),
                mapped.incomingEnd() - mapped.incomingStart(),
                mapped.leadingTruncation());
        return new TahoeBeatMatchedPlan(style, lead, follow,
                Math.round(mapped.outgoingStart() * 1_000_000.0),
                Math.round(mapped.incomingStart() * 1_000_000.0),
                Math.round(mapped.incomingEnd() * 1_000_000.0),
                newOutLane, newInLane, newGains, newEffects, newOutRates, newInRates);
    }
}
