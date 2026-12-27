package dev.amautomix.diagnostics;

import java.util.List;
import java.util.Objects;

/** One immutable transition plan: the only contract between the decision layer
 *  (policy/recipe selection) and the execution layer (rates, filters, gains,
 *  mixing). A pair occurrence freezes exactly one plan; a later publication can
 *  only replace it before the executor arms.
 *
 * <p>Field correspondence to macOS {@code SmartTransitionSongData}:
 * <ul>
 *   <li>{@code regions}/{@code endpoints} — transition start/end and pivot;</li>
 *   <li>{@code outgoingRates}/{@code incomingRates} — {@code speedRampMappings};</li>
 *   <li>{@code gains}/{@code effects}/{@code automations} — {@code AudioMix};</li>
 *   <li>{@code offset} — {@code advanceTimeForOverlappedPlayback}.</li>
 * </ul>
 */
record TahoeTransitionPlan(
        TahoePolicySelector.Algorithm algorithm,
        int style,
        int lead,
        int follow,
        Regions regions,
        Endpoints endpoints,
        List<TahoeDuration.RateRamp> outgoingRates,
        List<TahoeDuration.RateRamp> incomingRates,
        List<TahoeDuration.StyleEightGain> gains,
        List<TahoeDuration.StyleEightEffect> effects,
        List<TahoeDuration.SmartAutomation> automations,
        TahoeSmartClockPlan.PlaybackEndState outgoingEndState,
        TahoeSmartClockPlan.PlaybackEndState incomingEndState,
        double pivot,
        double offset,
        DspRecipe27 dspRecipe27) {

    record DspRecipe27(List<TahoeStyleCatalog27.ResolvedRamp> outgoingRamps,
                       List<TahoeStyleCatalog27.ResolvedRamp> incomingRamps) {
        DspRecipe27 {
            outgoingRamps = List.copyOf(outgoingRamps);
            incomingRamps = List.copyOf(incomingRamps);
        }

        List<TahoeStyleCatalog27.ResolvedRamp> ramps(int lane) {
            return lane == 0 ? outgoingRamps : incomingRamps;
        }
    }

    /** Song-time windows for both lanes. */
    record Regions(double outgoingStart, double outgoingEnd,
                   double incomingStart, double incomingEnd) {
        Regions {
            if (!Double.isFinite(outgoingStart) || !Double.isFinite(outgoingEnd)
                    || !Double.isFinite(incomingStart) || !Double.isFinite(incomingEnd)
                    || outgoingEnd < outgoingStart || incomingEnd < incomingStart)
                throw new IllegalArgumentException("Invalid transition regions");
        }
    }

    /** Renderer offsets of the resolved recipe; zero for Smart (staged later). */
    record Endpoints(long leadStartUs, long followStartUs, long followEndUs) {
        Endpoints {
            if (leadStartUs < 0 || followStartUs < 0 || followEndUs < followStartUs)
                throw new IllegalArgumentException("Invalid transition endpoints");
        }
    }

    TahoeTransitionPlan {
        Objects.requireNonNull(algorithm);
        Objects.requireNonNull(regions);
        Objects.requireNonNull(endpoints);
        if (!Double.isFinite(pivot) || !Double.isFinite(offset))
            throw new IllegalArgumentException("Invalid pivot/offset");
        outgoingRates = outgoingRates == null ? List.of() : List.copyOf(outgoingRates);
        incomingRates = incomingRates == null ? List.of() : List.copyOf(incomingRates);
        gains = gains == null ? List.of() : List.copyOf(gains);
        effects = effects == null ? List.of() : List.copyOf(effects);
        automations = automations == null ? List.of() : List.copyOf(automations);
    }

    TahoeTransitionPlan(TahoePolicySelector.Algorithm algorithm, int style, int lead, int follow,
                        Regions regions, Endpoints endpoints,
                        List<TahoeDuration.RateRamp> outgoingRates,
                        List<TahoeDuration.RateRamp> incomingRates,
                        List<TahoeDuration.StyleEightGain> gains,
                        List<TahoeDuration.StyleEightEffect> effects,
                        List<TahoeDuration.SmartAutomation> automations,
                        TahoeSmartClockPlan.PlaybackEndState outgoingEndState,
                        TahoeSmartClockPlan.PlaybackEndState incomingEndState,
                        double pivot, double offset) {
        this(algorithm, style, lead, follow, regions, endpoints, outgoingRates, incomingRates,
                gains, effects, automations, outgoingEndState, incomingEndState, pivot, offset, null);
    }

    static TahoeTransitionPlan beat(TahoeBeatMatchedPlan plan,
                                    TahoeSmartClockPlan.PlaybackEndState outgoingEnd,
                                    TahoeSmartClockPlan.PlaybackEndState incomingEnd) {
        return beat(plan, outgoingEnd, incomingEnd, null);
    }

    static TahoeTransitionPlan beat(TahoeBeatMatchedPlan plan,
                                    TahoeSmartClockPlan.PlaybackEndState outgoingEnd,
                                    TahoeSmartClockPlan.PlaybackEndState incomingEnd,
                                    DspRecipe27 dspRecipe27) {
        Objects.requireNonNull(plan);
        var regions = new Regions(plan.outgoing().songStart(), plan.outgoing().songEnd(),
                plan.incoming().songStart(), plan.incoming().songEnd());
        if (dspRecipe27 != null) {
            outgoingEnd = plan.outgoing().playbackEndState();
            incomingEnd = plan.incoming().playbackEndState();
        }
        return new TahoeTransitionPlan(TahoePolicySelector.Algorithm.BEAT_MATCHED, plan.style(),
                plan.lead(), plan.follow(), regions,
                new Endpoints(plan.leadStartUs(), plan.followStartUs(), plan.followEndUs()),
                plan.outgoingRates(), plan.incomingRates(), plan.gains(), plan.effects(), List.of(),
                outgoingEnd, incomingEnd,
                regions.incomingStart(),
                plan.incoming().transitionStart() - plan.outgoing().transitionStart(), dspRecipe27);
    }

    static TahoeTransitionPlan smart(int lead, int follow, int style,
                                     TahoeSmartCrossFade.StylingRegions regions,
                                     List<TahoeDuration.SmartAutomation> automations,
                                     TahoeSmartClockPlan.PlaybackEndState outgoingEnd,
                                     TahoeSmartClockPlan.PlaybackEndState incomingEnd) {
        Objects.requireNonNull(regions);
        var windows = new Regions(regions.outgoingStart(), regions.outgoingEnd(),
                regions.incomingStart(), regions.incomingEnd());
        return new TahoeTransitionPlan(TahoePolicySelector.Algorithm.SMART, style, lead, follow,
                windows, new Endpoints(0, 0, 0), List.of(), List.of(), List.of(), List.of(),
                automations, outgoingEnd, incomingEnd,
                windows.incomingStart(), windows.incomingStart() - windows.outgoingStart());
    }

    static TahoeTransitionPlan deadAir(TahoeBeatMatchedPlan plan,
                                       TahoeSmartClockPlan.PlaybackEndState outgoingEndState,
                                       TahoeSmartClockPlan.PlaybackEndState incomingEndState) {
        Objects.requireNonNull(plan);
        var windows = new Regions(plan.outgoing().songStart(), plan.outgoing().songEnd(),
                plan.incoming().songStart(), plan.incoming().songEnd());
        return new TahoeTransitionPlan(TahoePolicySelector.Algorithm.DEAD_AIR, plan.style(),
                plan.lead(), plan.follow(), windows,
                new Endpoints(plan.leadStartUs(), plan.followStartUs(), plan.followEndUs()),
                List.of(), List.of(), plan.gains(), List.of(), List.of(),
                outgoingEndState, incomingEndState,
                windows.incomingStart(), windows.incomingStart() - windows.outgoingStart());
    }

    static TahoeTransitionPlan regionsOnly(TahoePolicySelector.Algorithm algorithm, int style,
                                           int lead, int follow,
                                           double outgoingStart, double outgoingEnd,
                                           double incomingStart, double incomingEnd) {
        return regionsOnly(algorithm, style, lead, follow, outgoingStart, outgoingEnd,
                incomingStart, incomingEnd, null, null);
    }

    static TahoeTransitionPlan regionsOnly(TahoePolicySelector.Algorithm algorithm, int style,
                                           int lead, int follow,
                                           double outgoingStart, double outgoingEnd,
                                           double incomingStart, double incomingEnd,
                                           TahoeSmartClockPlan.PlaybackEndState outgoingEndState,
                                           TahoeSmartClockPlan.PlaybackEndState incomingEndState) {
        var windows = new Regions(outgoingStart, outgoingEnd, incomingStart, incomingEnd);
        return new TahoeTransitionPlan(algorithm, style, lead, follow, windows,
                new Endpoints(0, 0, 0), List.of(), List.of(), List.of(), List.of(), List.of(),
                outgoingEndState, incomingEndState,
                windows.incomingStart(), windows.incomingStart() - windows.outgoingStart());
    }

    /** Shifts song-time coordinates of a stereo-planned transition into spatial
     *  song time (25G83/26B131 SpatialStylingResultCalculator).
     *  Handles pure spatial offset, symmetric leading/trailing truncation, and
     *  endpoint drift across DspRecipe27, rates, effects, automations, gains,
     *  and PlaybackEndState. */
    TahoeTransitionPlan withSpatialAlignment(TahoeSpatialTiming.MappedRegions mapped) {
        if (mapped == null) return null;
        double outBaseDelta = (mapped.outgoingStart() - mapped.leadingTruncation()) - regions.outgoingStart();
        double inBaseDelta = (mapped.incomingStart() - mapped.leadingTruncation()) - regions.incomingStart();
        double outEndDelta = mapped.outgoingEnd() - regions.outgoingEnd();
        double inEndDelta = mapped.incomingEnd() - regions.incomingEnd();
        if (Math.abs(mapped.outgoingStart() - regions.outgoingStart()) < 1e-6
                && Math.abs(mapped.incomingStart() - regions.incomingStart()) < 1e-6
                && Math.abs(outEndDelta) < 1e-6
                && Math.abs(inEndDelta) < 1e-6) {
            return this;
        }
        var newRegions = new Regions(mapped.outgoingStart(), mapped.outgoingEnd(),
                mapped.incomingStart(), mapped.incomingEnd());
        var newEndpoints = (endpoints.leadStartUs() == 0 && endpoints.followStartUs() == 0 && endpoints.followEndUs() == 0)
                ? endpoints
                : new Endpoints(
                        Math.max(0L, Math.round(mapped.outgoingStart() * 1_000_000.0)),
                        Math.max(0L, Math.round(mapped.incomingStart() * 1_000_000.0)),
                        Math.max(0L, Math.round(mapped.incomingEnd() * 1_000_000.0)));
        var newOutRates = shiftAndClampRateRamps(outgoingRates, outBaseDelta,
                mapped.outgoingStart(), mapped.outgoingEnd());
        var newInRates = shiftAndClampRateRamps(incomingRates, inBaseDelta,
                mapped.incomingStart(), mapped.incomingEnd());
        var newEffects = new java.util.ArrayList<TahoeDuration.StyleEightEffect>(effects.size());
        for (var ef : effects) {
            double d = ef.lane() == 0 ? outBaseDelta : inBaseDelta;
            double lo = ef.lane() == 0 ? mapped.outgoingStart() : mapped.incomingStart();
            double hi = ef.lane() == 0 ? mapped.outgoingEnd() : mapped.incomingEnd();
            double s = Math.max(lo, Math.min(hi, ef.start() + d));
            double e = Math.max(s, Math.min(hi, ef.end() + d));
            newEffects.add(new TahoeDuration.StyleEightEffect(ef.lane(), ef.kind(), ef.curve(),
                    s, e, ef.first(), ef.last()));
        }
        List<TahoeDuration.SmartAutomation> newAutos = null;
        if (algorithm == TahoePolicySelector.Algorithm.SMART
                && (mapped.leadingTruncation() > 1e-6 || mapped.trailingTruncation() > 1e-6)) {
            try {
                newAutos = TahoeDuration.smartAutomations(style,
                        new TahoeSmartCrossFade.StylingRegions(
                                mapped.outgoingStart(), mapped.outgoingEnd(),
                                mapped.incomingStart(), mapped.incomingEnd()));
            } catch (RuntimeException | LinkageError ignored) {
                newAutos = null;
            }
        }
        if (newAutos == null) {
            var shiftedAutos = new java.util.ArrayList<TahoeDuration.SmartAutomation>(automations.size());
            for (var a : automations) {
                double d = a.lane() == 0 ? outBaseDelta : inBaseDelta;
                double lo = a.lane() == 0 ? mapped.outgoingStart() : mapped.incomingStart();
                double hi = a.lane() == 0 ? mapped.outgoingEnd() : mapped.incomingEnd();
                double s = Math.max(lo, Math.min(hi, a.start() + d));
                double e = Math.max(s, Math.min(hi, a.end() + d));
                shiftedAutos.add(new TahoeDuration.SmartAutomation(a.lane(), a.parameter(), a.curveTag(),
                        s, e, a.first(), a.last()));
            }
            newAutos = shiftedAutos;
        }
        var newGains = clampGains(gains,
                mapped.outgoingEnd() - mapped.outgoingStart(),
                mapped.incomingEnd() - mapped.incomingStart(),
                mapped.leadingTruncation(),
                algorithm == TahoePolicySelector.Algorithm.DEAD_AIR);
        DspRecipe27 newDsp27 = dspRecipe27 == null ? null : new DspRecipe27(
                remapRamps27(dspRecipe27.outgoingRamps(),
                        regions.outgoingStart(), regions.outgoingEnd(),
                        mapped.outgoingStart(), mapped.outgoingEnd()),
                remapRamps27(dspRecipe27.incomingRamps(),
                        regions.incomingStart(), regions.incomingEnd(),
                        mapped.incomingStart(), mapped.incomingEnd()));
        var newOutEnd = outgoingEndState == null ? null : new TahoeSmartClockPlan.PlaybackEndState(
                outgoingEndState.song() + outEndDelta, outgoingEndState.stretchedSong() + outEndDelta);
        var newInEnd = incomingEndState == null ? null : new TahoeSmartClockPlan.PlaybackEndState(
                incomingEndState.song() + inEndDelta, incomingEndState.stretchedSong() + inEndDelta);
        double newPivot = pivot + (mapped.incomingStart() - regions.incomingStart());
        double newOffset = algorithm == TahoePolicySelector.Algorithm.BEAT_MATCHED
                ? offset : (newRegions.incomingStart() - newRegions.outgoingStart());
        return new TahoeTransitionPlan(algorithm, style, lead, follow, newRegions, newEndpoints,
                newOutRates, newInRates, newGains, newEffects, newAutos,
                newOutEnd, newInEnd, newPivot, newOffset, newDsp27);
    }

    static List<TahoeDuration.RateRamp> shiftAndClampRateRamps(
            List<TahoeDuration.RateRamp> ramps, double delta, double lo, double hi) {
        if (ramps.isEmpty()) return ramps;
        var out = new java.util.ArrayList<TahoeDuration.RateRamp>(ramps.size());
        for (var r : ramps) {
            double s = Math.max(lo, Math.min(hi, r.start() + delta));
            double e = Math.max(s, Math.min(hi, r.end() + delta));
            out.add(new TahoeDuration.RateRamp(s, e, r.startRate(), r.endRate()));
        }
        return out;
    }

    static List<TahoeDuration.StyleEightGain> clampGains(
            List<TahoeDuration.StyleEightGain> gains, double outDur, double inDur, double leadingTrunc) {
        return clampGains(gains, outDur, inDur, leadingTrunc, false);
    }

    static List<TahoeDuration.StyleEightGain> clampGains(
            List<TahoeDuration.StyleEightGain> gains, double outDur, double inDur,
            double leadingTrunc, boolean lane1UsesInDur) {
        if (gains.isEmpty()) return gains;
        var out = new java.util.ArrayList<TahoeDuration.StyleEightGain>(gains.size());
        for (var g : gains) {
            double hi = (g.lane() == 1 && lane1UsesInDur) ? inDur : outDur;
            var ramps = new java.util.ArrayList<TahoeDuration.GainRamp>(g.ramps().size());
            for (var r : g.ramps()) {
                double s = Math.max(0.0, Math.min(hi, r.start() - leadingTrunc));
                double e = Math.max(s, Math.min(hi, r.end() - leadingTrunc));
                ramps.add(new TahoeDuration.GainRamp(s, e, r.first(), r.last(), r.curveTag()));
            }
            out.add(new TahoeDuration.StyleEightGain(g.lane(), ramps));
        }
        return out;
    }

    private static List<TahoeStyleCatalog27.ResolvedRamp> remapRamps27(
            List<TahoeStyleCatalog27.ResolvedRamp> ramps,
            double oldStart, double oldEnd, double newStart, double newEnd) {
        if (ramps.isEmpty()) return ramps;
        double oldSpan = oldEnd - oldStart;
        double newSpan = newEnd - newStart;
        double scale = (oldSpan > 1e-6 && newSpan > 1e-6) ? (newSpan / oldSpan) : 1.0;
        var out = new java.util.ArrayList<TahoeStyleCatalog27.ResolvedRamp>(ramps.size());
        for (var r : ramps) {
            double s = newStart + (r.startSec() - oldStart) * scale;
            double e = newStart + (r.endSec() - oldStart) * scale;
            out.add(new TahoeStyleCatalog27.ResolvedRamp(r.instructionName(), r.parameterId(),
                    s, e, r.startValue(), r.endValue(), r.curve()));
        }
        return out;
    }

    TahoeTimeMapping outgoingMapping() { return TahoeTimeMapping.ofLane(this, 0); }
    TahoeTimeMapping incomingMapping() { return TahoeTimeMapping.ofLane(this, 1); }

    /** Output seconds the outgoing lane's planned song window occupies. */
    double outgoingOutputEnd(double outputOrigin) {
        return outputOrigin + TahoeBeatRatePlan.of(outgoingRates)
                .durationFor(regions.outgoingStart(), regions.outgoingEnd());
    }

    /** Output seconds the incoming lane's planned song window occupies. */
    double incomingOutputEnd(double outputOrigin) {
        return outputOrigin + TahoeBeatRatePlan.of(incomingRates)
                .durationFor(regions.incomingStart(), regions.incomingEnd());
    }

    String describe() {
        return "algorithm=" + algorithm + " style=" + style + " lead=" + lead + " follow=" + follow
                + " outgoing=" + fmt(regions.outgoingStart()) + "-" + fmt(regions.outgoingEnd())
                + " incoming=" + fmt(regions.incomingStart()) + "-" + fmt(regions.incomingEnd())
                + " outgoingRates=" + outgoingRates.size() + " incomingRates=" + incomingRates.size()
                + " gains=" + gains.size() + " effects=" + effects.size()
                + " automations=" + automations.size()
                + " pivot=" + fmt(pivot) + " offset=" + fmt(offset)
                + " outgoingEndState=" + describe(outgoingEndState)
                + " incomingEndState=" + describe(incomingEndState);
    }

    private static String describe(TahoeSmartClockPlan.PlaybackEndState state) {
        return state == null ? "absent" : fmt(state.song()) + "/" + fmt(state.stretchedSong());
    }

    private static String fmt(double value) {
        return Double.isFinite(value) ? String.format(java.util.Locale.ROOT, "%.3f", value) : "?";
    }
}
