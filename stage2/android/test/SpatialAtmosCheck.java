package dev.amautomix.diagnostics;

import java.util.List;

/**
 * Host verification for Phase 1B Dolby Atmos / Spatial Audio support:
 * <ul>
 *   <li>{@link TahoeSpatialTiming}: piecewise-linear stereo->spatial alignment,
 *       expected duration mapping, complexity downgrade matrix, symmetric truncation,
 *       and 7.1.4 channel pairing.</li>
 *   <li>{@link TahoeTransitionPlan#withSpatialAlignment}: end-to-end plan shifting.</li>
 *   <li>12-channel (7.1.4) {@link TahoeBiquad}, {@link TahoeLaneDsp},
 *       {@link TahoeDsp27.MultiChannel}, and native {@link TahoePcmProcessor}.</li>
 * </ul>
 */
public final class SpatialAtmosCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static void requireClose(double actual, double expected, double tol, String label) {
        if (!Double.isFinite(actual) || Math.abs(actual - expected) > tol) {
            throw new AssertionError(label + ": expected=" + expected + " actual=" + actual);
        }
    }

    private static TahoeSpatialTiming.SpatialOffsets cruelSummerOffsets() {
        return new TahoeSpatialTiming.SpatialOffsets(
                true, 0.006,
                0.0, 0.25,
                0.793, 0.28,
                0.793, 0.789,
                List.of(
                        new TahoeSpatialTiming.AlignmentPoint(0.0, 0.793),
                        new TahoeSpatialTiming.AlignmentPoint(100.0, 0.791),
                        new TahoeSpatialTiming.AlignmentPoint(178.0, 0.789)));
    }

    private static TahoeSpatialTiming.SpatialOffsets shapeOfYouOffsets() {
        return new TahoeSpatialTiming.SpatialOffsets(
                true, 0.0,
                0.0, 0.10,
                0.046, 0.10,
                0.046, 0.046,
                List.of(
                        new TahoeSpatialTiming.AlignmentPoint(0.0, 0.046),
                        new TahoeSpatialTiming.AlignmentPoint(233.0, 0.046)));
    }

    private static void verifyAlignmentAndDuration() {
        var cruel = cruelSummerOffsets();
        var shape = shapeOfYouOffsets();

        // Piecewise linear interpolation + endpoint clamping
        requireClose(cruel.mapStereoToSpatial(-1.0), -1.0 + 0.793, 1e-9, "clamp before first point");
        requireClose(cruel.mapStereoToSpatial(0.0), 0.793, 1e-9, "at first point");
        requireClose(cruel.mapStereoToSpatial(50.0), 50.792, 1e-9, "midpoint interpolation");
        requireClose(cruel.mapStereoToSpatial(178.0), 178.789, 1e-9, "at last point");
        requireClose(cruel.mapStereoToSpatial(190.0), 190.789, 1e-9, "clamp after last point");

        // SpatialDurationMap: map(stereoDur - stereoTrail) + spatialTrail
        // Cruel Summer: stereoDur=178.426, stereoTrail=0.25 -> stereoExcl=178.176 -> +0.789 + 0.28 = 179.245
        requireClose(cruel.expectedSpatialDuration(178.426), 178.176 + 0.789 + 0.28, 1e-9, "cruel duration");
        requireClose(shape.expectedSpatialDuration(233.713), 233.713 + 0.046, 1e-9, "shape duration");
        var noAlign = new TahoeSpatialTiming.SpatialOffsets(
                true, 0.0, 0.0, 0.25, 0.0, 0.28, null, null, List.of());
        requireClose(noAlign.expectedSpatialDuration(180.0), 180.0, 1e-9, "no alignment map returns stereoDur");

        System.out.println("PASS: SpatialTimeAlignmentMap & SpatialDurationMap");
    }

    private static void verifyComplexityDowngradeMatrix() {
        var good = cruelSummerOffsets();
        var shape = shapeOfYouOffsets();
        var highDrift = new TahoeSpatialTiming.SpatialOffsets(
                true, 0.045, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, List.of());
        var notCloseLowDrift = new TahoeSpatialTiming.SpatialOffsets(
                false, 0.02, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, List.of());
        var boundaryDrift = new TahoeSpatialTiming.SpatialOffsets(
                true, 0.04, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, List.of());

        // Stereo -> Stereo: ALL
        require(TahoeSpatialTiming.pairAllowedMask(false, null, false, null)
                == TahoeTransitionComplexity.ALL_ALGORITHMS, "stereo->stereo");
        // Atmos (good) -> Atmos (good): ALL
        require(TahoeSpatialTiming.pairAllowedMask(true, good, true, shape)
                == TahoeTransitionComplexity.ALL_ALGORITHMS, "atmos(good)->atmos(good)");
        // Boundary timeDrift == 0.04s -> High -> ALL
        require(TahoeSpatialTiming.pairAllowedMask(true, boundaryDrift, false, null)
                == TahoeTransitionComplexity.ALL_ALGORITHMS, "drift==0.04s is high");
        // timeDrift > 0.04s -> Low -> FALLBACK_ONLY
        require(TahoeSpatialTiming.pairAllowedMask(true, highDrift, false, null)
                == TahoeTransitionComplexity.FALLBACK_ONLY, "drift>0.04s -> fallback only");
        // isCloseMatch=false & drift<=0.04s -> BEAT_OR_FALLBACK (Smart disallowed)
        require(TahoeSpatialTiming.pairAllowedMask(false, null, true, notCloseLowDrift)
                == TahoeTransitionComplexity.BEAT_OR_FALLBACK, "notClose+lowDrift -> beat/fallback");
        // Missing offsets on spatial lane -> ALL_ALGORITHMS (matches macOS 25G83 0x27ecbdf64 / 26B131 0x2b5e9a178)
        require(TahoeSpatialTiming.pairAllowedMask(true, null, false, null)
                == TahoeTransitionComplexity.ALL_ALGORITHMS, "missing outgoing spatialOffsets -> all");
        require(TahoeSpatialTiming.pairAllowedMask(false, null, true, null)
                == TahoeTransitionComplexity.ALL_ALGORITHMS, "missing incoming spatialOffsets -> all");

        System.out.println("PASS: SpatialTransitionComplexities downgrade matrix");
    }

    private static void verifyMapAndValidateAndPlanShift() throws Exception {
        var cruel = cruelSummerOffsets();
        var shape = shapeOfYouOffsets();

        // Standard Atmos -> Atmos mapping
        var mapped = TahoeSpatialTiming.mapAndValidate(
                165.0, 175.0, 2.0, 12.0,
                true, cruel, 180.0,
                true, shape, 234.0);
        require(mapped != null, "valid atmos->atmos mapping");
        requireClose(mapped.outgoingStart(), cruel.mapStereoToSpatial(165.0), 1e-9, "outStart mapped");
        requireClose(mapped.outgoingEnd(), cruel.mapStereoToSpatial(175.0), 1e-9, "outEnd mapped");
        requireClose(mapped.incomingStart(), 2.046, 1e-9, "inStart mapped");
        requireClose(mapped.incomingEnd(), 12.046, 1e-9, "inEnd mapped");
        requireClose(mapped.leadingTruncation(), 0.0, 1e-9, "no leading trunc");
        requireClose(mapped.trailingTruncation(), 0.0, 1e-9, "no trailing trunc");

        // Symmetric leading truncation when negative spatial offset pushes start < 0
        var negOffset = new TahoeSpatialTiming.SpatialOffsets(
                true, 0.0, 0.0, 0.0, 0.0, 0.0, -0.4, -0.4,
                List.of(new TahoeSpatialTiming.AlignmentPoint(0.0, -0.4)));
        var trunc = TahoeSpatialTiming.mapAndValidate(
                160.0, 170.0, 0.1, 10.1,
                false, null, 180.0,
                true, negOffset, 200.0);
        require(trunc != null, "symmetric leading truncation accepted (delta=0.3 <= 1.0)");
        requireClose(trunc.leadingTruncation(), 0.3, 1e-9, "leading trunc 0.3s");
        requireClose(trunc.outgoingStart(), 160.3, 1e-9, "outgoing shifted symmetrically");
        requireClose(trunc.incomingStart(), 0.0, 1e-9, "incoming clamped to 0");

        // Reject when truncation delta > 1.0s
        var bigNeg = new TahoeSpatialTiming.SpatialOffsets(
                true, 0.0, 0.0, 0.0, 0.0, 0.0, -1.5, -1.5,
                List.of(new TahoeSpatialTiming.AlignmentPoint(0.0, -1.5)));
        require(TahoeSpatialTiming.mapAndValidate(
                160.0, 170.0, 0.1, 10.1,
                false, null, 180.0,
                true, bigNeg, 200.0) == null, "delta > 1.0s rejected");

        // Reject when truncated duration < 1.0s
        require(TahoeSpatialTiming.mapAndValidate(
                160.0, 160.8, 2.0, 2.8,
                false, null, 180.0,
                true, shape, 200.0) == null, "duration < 1.0s rejected");

        // Unknown duration (Double.POSITIVE_INFINITY) allowed as unbounded; NaN/0 rejected
        var infMapped = TahoeSpatialTiming.mapAndValidate(
                165.0, 175.0, 2.0, 12.0,
                true, cruel, 180.0,
                false, null, Double.POSITIVE_INFINITY,
                false);
        require(infMapped != null, "POSITIVE_INFINITY incoming duration allowed");
        requireClose(infMapped.incomingStart(), 2.0, 1e-9, "inf incomingStart unchanged");
        require(TahoeSpatialTiming.mapAndValidate(
                165.0, 175.0, 2.0, 12.0,
                true, cruel, Double.NaN,
                false, null, 200.0,
                false) == null, "NaN duration rejected");
        require(TahoeSpatialTiming.mapAndValidate(
                165.0, 175.0, 2.0, 12.0,
                true, cruel, 0.0,
                false, null, 200.0,
                false) == null, "zero duration rejected");

        // TahoeTransitionPlan.withSpatialAlignment shifts windows, rates, effects, endpoints
        var basePlan = new TahoeTransitionPlan(
                TahoePolicySelector.Algorithm.BEAT_MATCHED, 8, 1, 2,
                new TahoeTransitionPlan.Regions(165.0, 175.0, 2.0, 12.0),
                new TahoeTransitionPlan.Endpoints(165_000_000L, 2_000_000L, 12_000_000L),
                List.of(new TahoeDuration.RateRamp(165.0, 175.0, 1.0, 1.04)),
                List.of(new TahoeDuration.RateRamp(2.0, 12.0, 0.96, 1.0)),
                List.of(new TahoeDuration.StyleEightGain(0, List.of(
                        new TahoeDuration.GainRamp(0.0, 10.0, 1.0f, 0.0f, 0)))),
                List.of(new TahoeDuration.StyleEightEffect(0, 1, 0, 165.0, 175.0, 20000.0, 400.0)),
                List.of(),
                new TahoeSmartClockPlan.PlaybackEndState(175.0, 1.04),
                new TahoeSmartClockPlan.PlaybackEndState(12.0, 1.0),
                2.0, 2.0 - 165.0, null);
        var shifted = basePlan.withSpatialAlignment(mapped);
        requireClose(shifted.regions().outgoingStart(), mapped.outgoingStart(), 1e-9, "plan outStart");
        requireClose(shifted.regions().incomingStart(), mapped.incomingStart(), 1e-9, "plan inStart");
        requireClose(shifted.outgoingRates().get(0).start(), mapped.outgoingStart(), 1e-9, "outRate shifted");
        requireClose(shifted.incomingRates().get(0).start(), mapped.incomingStart(), 1e-9, "inRate shifted");
        requireClose(shifted.gains().get(0).ramps().get(0).start(), 0.0, 1e-9, "gains stay transition-relative");
        requireClose(shifted.effects().get(0).start(), mapped.outgoingStart(), 1e-9, "effect shifted");
        require(shifted.endpoints().followStartUs() == Math.round(mapped.incomingStart() * 1_000_000.0),
                "endpoints followStartUs shifted");

        // ATMOS-P1-1: truncation clamps rates/effects/gains, remaps DspRecipe27, shifts EndState by endDelta
        var truncDsp = new TahoeTransitionPlan.DspRecipe27(
                List.of(new TahoeStyleCatalog27.ResolvedRamp(
                        "LOW_PASS", "lp_cutoff_freq", 160.0, 170.0, 20000.0, 400.0, TahoeStyleCatalog27.Curve.LINEAR)),
                List.of(new TahoeStyleCatalog27.ResolvedRamp(
                        "HI_PASS", "hp_cutoff_freq", 0.1, 10.1, 400.0, 20.0, TahoeStyleCatalog27.Curve.LINEAR)));
        var truncPlan = new TahoeTransitionPlan(
                TahoePolicySelector.Algorithm.BEAT_MATCHED, 8, 1, 2,
                new TahoeTransitionPlan.Regions(160.0, 170.0, 0.1, 10.1),
                new TahoeTransitionPlan.Endpoints(160_000_000L, 100_000L, 10_100_000L),
                List.of(new TahoeDuration.RateRamp(160.0, 170.0, 1.0, 1.02)),
                List.of(new TahoeDuration.RateRamp(0.1, 10.1, 0.98, 1.0)),
                List.of(new TahoeDuration.StyleEightGain(0, List.of(
                        new TahoeDuration.GainRamp(1.0, 10.0, 1.0f, 0.0f, 0)))),
                List.of(new TahoeDuration.StyleEightEffect(0, 1, 0, 160.0, 170.0, 20000.0, 400.0)),
                List.of(),
                new TahoeSmartClockPlan.PlaybackEndState(170.0, 170.0),
                new TahoeSmartClockPlan.PlaybackEndState(10.1, 10.1),
                0.1, 0.1 - 160.0, truncDsp);
        var truncShifted = truncPlan.withSpatialAlignment(trunc);
        requireClose(truncShifted.outgoingRates().get(0).start(), 160.3, 1e-9, "trunc outRate clamped start");
        requireClose(truncShifted.outgoingRates().get(0).end(), 170.0, 1e-9, "trunc outRate clamped end");
        requireClose(truncShifted.effects().get(0).end(), 170.0, 1e-9, "trunc effect clamped end");
        requireClose(truncShifted.gains().get(0).ramps().get(0).start(), 0.7, 1e-9, "trunc gain shifted by -leadingTrunc");
        requireClose(truncShifted.gains().get(0).ramps().get(0).end(), 9.7, 1e-9, "trunc gain clamped to 9.7s");
        requireClose(truncShifted.dspRecipe27().outgoingRamps().get(0).startSec(), 160.3, 1e-9, "dsp27 remapped start");
        requireClose(truncShifted.dspRecipe27().outgoingRamps().get(0).endSec(), 170.0, 1e-9, "dsp27 remapped end");
        requireClose(truncShifted.outgoingEndState().song(), 170.0, 1e-9, "outEndState matches mappedEnd");

        // ATMOS-P2-1: ConflictMatrix allows 12ch AutoMix while blocking 12ch resample/exclusive
        var atmosFmt = AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 48_000, 12, false);
        var sw = new FeatureSwitches(true, true, true, 0, 48_000, "auto");
        var ratePlan = new OutputRatePlan(48_000, 2, AudioFormatInfo.ENCODING_PCM_16BIT, "test");
        require(ConflictMatrix.autoMixBlock(sw, atmosFmt, atmosFmt, false) == null, "12ch autoMix allowed");
        require("channel-unsupported".equals(ConflictMatrix.resampleBlock(sw, atmosFmt, atmosFmt, ratePlan)),
                "12ch resample blocked");
        require("channel-unsupported".equals(ConflictMatrix.exclusiveBlock(sw, atmosFmt, atmosFmt, ratePlan)),
                "12ch exclusive blocked");

        // 1. Single-point [(0.0, startOffset)] matching 25G83 0x27ecc0248
        var parsed = new TahoeSpatialTiming.SpatialOffsets(
                true, 0.006, 0.0, 0.25, 0.793, 0.28, 0.793, 0.789,
                List.of(new TahoeSpatialTiming.AlignmentPoint(0.0, 0.793)));
        require(parsed.points().size() == 1, "single startOffset point");
        requireClose(parsed.points().get(0).offsetSec(), 0.793, 1e-9, "startOffsetSec");
        requireClose(parsed.mapStereoToSpatial(150.0), 150.793, 1e-9, "constant shift");

        // 2. allowTruncation=false rejects out-of-bounds BeatMatched regions rather than truncating
        require(TahoeSpatialTiming.mapAndValidate(
                160.0, 170.0, 0.1, 10.1,
                false, null, 180.0,
                true, negOffset, 200.0,
                false) == null, "allowTruncation=false rejects out-of-bounds BeatMatched");

        // 3. isSpatialAudioFormat classification
        require(Boolean.TRUE.equals(TahoeSpatialTiming.isSpatialAudioFormat("audio/eac3-joc", "ec+3", 12)),
                "12ch eac3-joc is spatial");
        require(Boolean.TRUE.equals(TahoeSpatialTiming.isSpatialAudioFormat("audio/ac4", null, 2)),
                "ac4 mime is spatial even before channelCount expands");
        require(Boolean.FALSE.equals(TahoeSpatialTiming.isSpatialAudioFormat("audio/mp4a-latm", "mp4a.40.2", 2)),
                "2ch AAC is stereo");
        require(TahoeSpatialTiming.isSpatialAudioFormat("video/avc", null, 0) == null,
                "video/unknown track is null");
        require(Boolean.FALSE.equals(TahoeSpatialTiming.isSpatialAudioFormat("audio/ac3", "ac-3", 2)),
                "2ch AC-3 is stereo");
        require(Boolean.FALSE.equals(TahoeSpatialTiming.isSpatialAudioFormat("audio/eac3", "ec-3", 2)),
                "2ch E-AC-3 is stereo");
        require(Boolean.TRUE.equals(TahoeSpatialTiming.isSpatialAudioFormat("audio/eac3", "ec-3", 6)),
                "6ch E-AC-3 is spatial");

        // clampGains lane 1 uses outDur (outgoing song delta domain), not inDur
        var lane1Gains = List.of(new TahoeDuration.StyleEightGain(1, List.of(
                new TahoeDuration.GainRamp(0.0, 11.30, 0.0f, 1.0f, 0))));
        var clampedLane1 = TahoeTransitionPlan.clampGains(lane1Gains, 11.30, 10.00, 0.0);
        requireClose(clampedLane1.get(0).ramps().get(0).end(), 11.30, 1e-9,
                "lane 1 gain clamped to outDur for BEAT_MATCHED");
        var deadAirLane1 = TahoeTransitionPlan.clampGains(lane1Gains, 11.30, 10.00, 0.0, true);
        requireClose(deadAirLane1.get(0).ramps().get(0).end(), 10.00, 1e-9,
                "lane 1 gain clamped to inDur for DEAD_AIR");

        // 4. TahoeDuration.expectedDurationMs uses expectedSpatialDuration when spatial+offsets
        long spatialExpMs = TahoeDuration.expectedDurationMs(178_000L, 178_426L, true, cruel);
        require(spatialExpMs == Math.round((178.176 + 0.789 + 0.28) * 1000.0),
                "expectedDurationMs uses expectedSpatialDuration");
        require(TahoeDuration.expectedDurationMs(178_000L, 178_426L, false, cruel) == 178_426L,
                "expectedDurationMs uses catalogMs for stereo");
        require(TahoeDuration.expectedDurationMs(178_000L, null, false, null) == 178_000L,
                "expectedDurationMs falls back to metadataMs");

        // 5. TahoeBeatMatchedPlan.withSpatialAlignment shifts ScheduleLane & endpoints in lockstep
        var beatMapped = TahoeSpatialTiming.mapAndValidate(
                158.35, 169.65, 2.5, 12.5,
                true, parsed, 179.5,
                true, shape, 234.0,
                false);
        require(beatMapped != null, "Cruel Summer -> Shape of You both spatial");
        var outLane = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(158.35, 169.65, 158.35, 169.65, 0.0, 10.62)));
        var inLane = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(2.5, 12.5, 2.5, 12.5, 0.0, 10.62)));
        var beatPlan = new TahoeBeatMatchedPlan(20, 1, 2,
                158_350_000L, 2_500_000L, 12_500_000L,
                outLane, inLane,
                List.of(), List.of(),
                List.of(new TahoeDuration.RateRamp(158.35, 169.65, 1.0, 1.12)),
                List.of(new TahoeDuration.RateRamp(2.5, 12.5, 0.89, 1.0)));
        var alignedBeat = beatPlan.withSpatialAlignment(beatMapped);
        require(alignedBeat.leadStartUs() == Math.round(beatMapped.outgoingStart() * 1_000_000.0),
                "beatPlan leadStartUs aligned");
        require(alignedBeat.followStartUs() == Math.round(beatMapped.incomingStart() * 1_000_000.0),
                "beatPlan followStartUs aligned");
        requireClose(alignedBeat.outgoing().songStart(), beatMapped.outgoingStart(), 1e-9,
                "beatPlan outgoing ScheduleLane aligned");
        requireClose(alignedBeat.incoming().songStart(), beatMapped.incomingStart(), 1e-9,
                "beatPlan incoming ScheduleLane aligned");

        // ScheduleLane.shiftedAndClamped: 1-step non-zero origin & multi-step proportional clipping
        var oneStep = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(0.0, 4.0, 0.0, 4.0, 2.0, 6.0)));
        var oneClamped = oneStep.shiftedAndClamped(0.5, 1.0, 4.5);
        requireClose(oneClamped.songStart(), 1.0, 1e-9, "1-step clamped songStart");
        requireClose(oneClamped.songEnd(), 4.5, 1e-9, "1-step clamped songEnd");
        requireClose(oneClamped.transitionTimeAtSongTime(1.0), 2.0, 1e-9, "1-step non-zero origin preserved");
        requireClose(oneClamped.transitionTimeAtSongTime(4.5), 5.5, 1e-9, "1-step transitionEnd = ts + (se - ss)");

        var oneStepFast = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(0.0, 4.0, 0.0, 2.0, 2.0, 4.0)));
        var oneFastClamped = oneStepFast.shiftedAndClamped(0.0, 1.0, 4.0);
        requireClose(oneFastClamped.transitionTimeAtSongTime(1.0), 2.0, 1e-9, "1-step rate=2 origin preserved");
        requireClose(oneFastClamped.transitionTimeAtSongTime(4.0), 3.5, 1e-9, "1-step rate=2 scaled transitionEnd");

        var multiStep = new TahoeDuration.ScheduleLane(List.of(
                new TahoeDuration.ScheduleStep(10.0, 12.0, 10.0, 12.0, 0.0, 2.0),
                new TahoeDuration.ScheduleStep(12.0, 14.0, 12.0, 14.0, 2.0, 4.0)));
        var multiClamped = multiStep.shiftedAndClamped(0.0, 11.0, 13.5);
        require(multiClamped.steps() == 2, "multi-step kept 2 clipped steps");
        requireClose(multiClamped.transitionTimeAtSongTime(11.0), 0.0, 1e-9, "multi-step originT preserved");
        requireClose(multiClamped.transitionTimeAtSongTime(13.5), 2.5, 1e-9, "multi-step clipped end transitionTime");
        require(Double.isFinite(multiClamped.transitionTimeAtSongTime(12.5)),
                "multi-step transitionTimeAtSongTime finite");

        System.out.println("PASS: SpatialStylingResultCalculator & TahoeTransitionPlan.withSpatialAlignment");
    }

    private static void verifyMultichannelDsp() {
        // 7.1.4 pairing matches SonicAudioUnits 0x2ad651888
        int[][] groups = TahoeSpatialTiming.channelGroups(12);
        require(groups.length == 7, "7.1.4 has 7 groups (5 stereo + 2 mono)");
        require(groups[5][0] == 2 && groups[5][1] == -1, "group 5 is mono C (ch 2)");
        require(groups[6][0] == 3 && groups[6][1] == -1, "group 6 is mono LFE (ch 3)");

        // 12ch TahoeBiquad low-pass: attenuates 10kHz on active channels, zero bleed to silent channels
        int sr = 48_000;
        int frames = 2048;
        int ch = 12;
        TahoeBiquad bq = new TahoeBiquad(TahoeBiquad.LOW_PASS, ch, sr);
        bq.setCutoff(500.0);
        float[] buf = new float[frames * ch];
        for (int f = 0; f < frames; f++) {
            float hi = (float) Math.sin(2.0 * Math.PI * 10_000.0 * f / sr);
            buf[f * ch + 0] = hi;   // FL
            buf[f * ch + 2] = hi;   // C
            buf[f * ch + 11] = hi;  // TBR
            // ch 3 (LFE) left at 0 to verify zero cross-channel bleed
        }
        bq.process(buf, frames);
        double energyCh0 = 0, energyCh2 = 0, energyCh11 = 0, energyCh3 = 0;
        for (int f = frames / 2; f < frames; f++) {
            energyCh0 += buf[f * ch + 0] * buf[f * ch + 0];
            energyCh2 += buf[f * ch + 2] * buf[f * ch + 2];
            energyCh11 += buf[f * ch + 11] * buf[f * ch + 11];
            energyCh3 += buf[f * ch + 3] * buf[f * ch + 3];
        }
        double rmsCh0 = Math.sqrt(energyCh0 / (frames / 2));
        double rmsCh2 = Math.sqrt(energyCh2 / (frames / 2));
        double rmsCh11 = Math.sqrt(energyCh11 / (frames / 2));
        require(rmsCh0 < 0.05 && rmsCh2 < 0.05 && rmsCh11 < 0.05, "12ch biquad attenuates 10kHz");
        require(energyCh3 == 0.0, "12ch biquad zero bleed to silent channel");

        // 12ch TahoeDsp27.MultiChannel: 5 stereo + 2 mono instances with low-pass ramp
        var lpRamp = new TahoeStyleCatalog27.ResolvedRamp(
                "LOW_PASS", "lp_cutoff_freq", 0.0, 2.0, 500.0, 500.0, TahoeStyleCatalog27.Curve.LINEAR);
        var dsp27 = new TahoeDsp27.MultiChannel(sr, ch, List.of(lpRamp));
        float[] buf27 = new float[frames * ch];
        for (int f = 0; f < frames; f++) {
            float hi = (float) Math.sin(2.0 * Math.PI * 10_000.0 * f / sr);
            buf27[f * ch + 0] = hi;
            buf27[f * ch + 3] = hi;  // LFE mono instance
            buf27[f * ch + 10] = hi; // TBL stereo instance
            // ch 2 (C) left at 0 to verify isolation between C and LFE mono instances
        }
        dsp27.processInterleaved(buf27, 0, frames, 0.5, 1.0);
        double e27_0 = 0, e27_3 = 0, e27_10 = 0, e27_2 = 0;
        for (int f = frames / 2; f < frames; f++) {
            e27_0 += buf27[f * ch + 0] * buf27[f * ch + 0];
            e27_3 += buf27[f * ch + 3] * buf27[f * ch + 3];
            e27_10 += buf27[f * ch + 10] * buf27[f * ch + 10];
            e27_2 += buf27[f * ch + 2] * buf27[f * ch + 2];
        }
        require(Math.sqrt(e27_0 / (frames / 2)) < 0.05, "12ch Dsp27 FL attenuated");
        require(Math.sqrt(e27_3 / (frames / 2)) < 0.05, "12ch Dsp27 LFE attenuated");
        require(Math.sqrt(e27_10 / (frames / 2)) < 0.05, "12ch Dsp27 TBL attenuated");
        require(e27_2 == 0.0, "12ch Dsp27 zero bleed into silent C channel");

        // ATMOS-P0-4: mono C channel (ch 2) receives 0 dB reverb excitation (matching stereo pair FL/FR, not -6 dB)
        var revRamps = List.of(
                new TahoeStyleCatalog27.ResolvedRamp("AUX_REVERB", "send_mixer_gain", 0.0, 2.0, 1.0, 1.0, TahoeStyleCatalog27.Curve.LINEAR),
                new TahoeStyleCatalog27.ResolvedRamp("AUX_REVERB", "fx_mixer_dry", 0.0, 2.0, 0.0, 0.0, TahoeStyleCatalog27.Curve.LINEAR),
                new TahoeStyleCatalog27.ResolvedRamp("AUX_REVERB", "fx_mixer_wet", 0.0, 2.0, 1.0, 1.0, TahoeStyleCatalog27.Curve.LINEAR));
        var rev27 = new TahoeDsp27.MultiChannel(sr, ch, revRamps);
        float[] revBuf = new float[frames * ch];
        for (int f = 0; f < 256; f++) {
            float imp = (float) (0.5 * Math.sin(2.0 * Math.PI * 1000.0 * f / sr));
            revBuf[f * ch + 0] = imp; // FL
            revBuf[f * ch + 1] = imp; // FR (identical mono input into stereo pair)
            revBuf[f * ch + 2] = imp; // C (mono group)
        }
        rev27.processInterleaved(revBuf, 0, frames, 0.5, 1.0);
        double revE0 = 0, revE2 = 0;
        for (int f = 256; f < frames; f++) {
            revE0 += revBuf[f * ch + 0] * revBuf[f * ch + 0];
            revE2 += revBuf[f * ch + 2] * revBuf[f * ch + 2];
        }
        require(revE0 > 1e-4 && revE2 > 1e-4, "12ch Dsp27 reverb produced wet tail");
        double ratio = Math.sqrt(revE2 / revE0);
        require(ratio > 0.99 && ratio < 1.01, "mono C reverb excitation matches stereo 0 dB (ratio=" + ratio + ")");

        System.out.println("PASS: 12-channel (7.1.4) TahoeBiquad & TahoeDsp27.MultiChannel");
    }

    private static void verifyMultichannelPitch(String streamDll) {
        System.load(streamDll);
        int sr = 48_000;
        int ch = 12;
        int frames = 4096;
        TahoePcmProcessor proc = new TahoePcmProcessor(sr, ch, true);
        float[] in = new float[frames * ch];
        for (int f = 0; f < frames; f++) {
            float sig = (float) (0.5 * Math.sin(2.0 * Math.PI * 440.0 * f / sr));
            in[f * ch + 0] = sig;  // FL
            in[f * ch + 2] = sig;  // C (mono)
            in[f * ch + 9] = sig;  // TFR
            // ch 3 (LFE) left at 0 to verify isolation
        }
        float[] out1 = proc.stretch(in, frames, 1.05);
        float[] out2 = proc.stretch(in, frames, 1.05);
        int totalOutFrames = (out1.length + out2.length) / ch;
        require(out1.length % ch == 0 && out2.length % ch == 0, "12ch pitch output frame-aligned");
        require(totalOutFrames > 3000, "12ch pitch produced frames=" + totalOutFrames);

        double energyFL = 0, energyC = 0, energyTFR = 0, energyLFE = 0;
        int outFrames2 = out2.length / ch;
        for (int f = 0; f < outFrames2; f++) {
            energyFL += out2[f * ch + 0] * out2[f * ch + 0];
            energyC += out2[f * ch + 2] * out2[f * ch + 2];
            energyTFR += out2[f * ch + 9] * out2[f * ch + 9];
            energyLFE += out2[f * ch + 3] * out2[f * ch + 3];
        }
        require(energyFL > 1.0 && energyC > 1.0 && energyTFR > 1.0, "12ch pitch active channels have energy");
        require(energyLFE < 1e-6, "12ch pitch silent LFE channel stays silent");

        System.out.println("PASS: 12-channel (7.1.4) TahoePcmProcessor native NewTimePitch stretch");
    }

    public static void main(String[] args) throws Exception {
        verifyAlignmentAndDuration();
        verifyComplexityDowngradeMatrix();
        verifyMapAndValidateAndPlanShift();
        verifyMultichannelDsp();
        if (args.length > 0 && args[0] != null && !args[0].isEmpty()) {
            verifyMultichannelPitch(args[0]);
        }
    }
}
