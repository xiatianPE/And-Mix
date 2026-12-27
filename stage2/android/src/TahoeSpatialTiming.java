package dev.amautomix.diagnostics;

import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Pure-Java port of macOS 25G83 & 26B131 Spatial Audio / Dolby Atmos timing,
 * duration mapping, complexity downgrade, and region alignment:
 * <ul>
 *   <li>{@code SpatialTimeAlignmentMap}: 25G83 {@code 0x27ecaa908} / 26B131 {@code 0x2b5e7ef24}</li>
 *   <li>{@code SpatialDurationMap}: 25G83 {@code 0x27ecb8e18} / 26B131 {@code 0x2b5e94594}</li>
 *   <li>{@code SpatialTransitionComplexities}: 25G83 {@code 0x27ecbe844/bee3c/bf1ec} / 26B131 {@code 0x2b5e9a178/afac/b3e0}</li>
 *   <li>{@code SpatialStylingResultCalculator}: 25G83 {@code 0x27ecaabc8/b7b8/bb94/c0ac} / 26B131 {@code 0x2b5e7f054/7f448/801e8/80658/80c64}</li>
 * </ul>
 * Completely passive for stereo (non-spatial) tracks.
 */
final class TahoeSpatialTiming {
    /** 25G83 0x27ecbf1ec / 26B131 0x2b5e9b3e0: 0x3fa47ae147ae147b = 0.04 s (40 ms). */
    static final double MAX_HIGH_CONFIDENCE_TIME_DRIFT_SECONDS = 0.04;
    /** 25G83 0x27ecac0ac / 26B131 0x2b5e80c64: minimum spatial region duration = 1.0 s. */
    static final double MIN_SPATIAL_REGION_DURATION_SECONDS = 1.0;
    /** 25G83 0x27ecac0ac / 26B131 0x2b5e80c64: maximum truncated duration delta = 1.0 s. */
    static final double MAX_TRUNCATED_DURATION_DELTA_SECONDS = 1.0;

    static final int CONFIDENCE_NONE = 0;
    static final int CONFIDENCE_LOW = 1;
    static final int CONFIDENCE_HIGH = 2;

    record AlignmentPoint(double stereoTimeSec, double offsetSec) {}

    record SpatialOffsets(
            Boolean isCloseMatch,
            Double timeDriftSec,
            Double stereoLeadingSilenceSec,
            Double stereoTrailingSilenceSec,
            Double spatialLeadingSilenceSec,
            Double spatialTrailingSilenceSec,
            Double startOffsetSec,
            Double endOffsetSec,
            List<AlignmentPoint> points) {

        SpatialOffsets {
            points = points == null ? List.of() : List.copyOf(points);
        }

        /** 25G83 0x27ecbee3c / 26B131 0x2b5e9afac. */
        int closeMatchConfidence() {
            if (isCloseMatch == null) return CONFIDENCE_NONE;
            return isCloseMatch ? CONFIDENCE_HIGH : CONFIDENCE_LOW;
        }

        /** 25G83 0x27ecbf1ec / 26B131 0x2b5e9b3e0: <= 0.04s -> High, > 0.04s -> Low, nil -> None. */
        int timeDriftConfidence() {
            if (timeDriftSec == null || !Double.isFinite(timeDriftSec)) return CONFIDENCE_NONE;
            return timeDriftSec <= MAX_HIGH_CONFIDENCE_TIME_DRIFT_SECONDS ? CONFIDENCE_HIGH : CONFIDENCE_LOW;
        }

        /** 25G83 0x27ecbe844 / 26B131 0x2b5e9a178 complexity mask for a spatial song. */
        int allowedMask(boolean spatial) {
            if (!spatial) return TahoeTransitionComplexity.ALL_ALGORITHMS;
            return TahoeTransitionComplexity.allowedMask(true, closeMatchConfidence(), timeDriftConfidence());
        }

        /** 25G83 0x27ecaa908 / 26B131 0x2b5e7ef24: piecewise-linear stereoTime -> spatialTime. */
        double mapStereoToSpatial(double stereoSec) {
            if (!Double.isFinite(stereoSec)) return stereoSec;
            if (points.isEmpty()) {
                if (startOffsetSec != null && Double.isFinite(startOffsetSec)) {
                    return stereoSec + startOffsetSec;
                }
                return stereoSec;
            }
            AlignmentPoint first = points.get(0);
            if (stereoSec <= first.stereoTimeSec()) {
                return stereoSec + first.offsetSec();
            }
            int lastIdx = points.size() - 1;
            AlignmentPoint last = points.get(lastIdx);
            if (stereoSec > last.stereoTimeSec()) {
                return stereoSec + last.offsetSec();
            }
            for (int i = 0; i < lastIdx; i++) {
                AlignmentPoint a = points.get(i);
                AlignmentPoint b = points.get(i + 1);
                if (stereoSec > a.stereoTimeSec() && stereoSec <= b.stereoTimeSec()) {
                    double span = b.stereoTimeSec() - a.stereoTimeSec();
                    double alpha = span > 0.0 ? Math.max(0.0, Math.min(1.0, (stereoSec - a.stereoTimeSec()) / span)) : 0.0;
                    double offset = a.offsetSec() + alpha * (b.offsetSec() - a.offsetSec());
                    return stereoSec + offset;
                }
            }
            return stereoSec + last.offsetSec();
        }

        /** 25G83 0x27ecb8e18 / 26B131 0x2b5e94594: expected spatial duration from stereo duration. */
        double expectedSpatialDuration(double stereoDurationSec) {
            if (!Double.isFinite(stereoDurationSec) || stereoDurationSec <= 0.0) return stereoDurationSec;
            if (points.isEmpty() && startOffsetSec == null) {
                return stereoDurationSec;
            }
            if (stereoTrailingSilenceSec == null || spatialTrailingSilenceSec == null
                    || !Double.isFinite(stereoTrailingSilenceSec) || !Double.isFinite(spatialTrailingSilenceSec)) {
                return stereoDurationSec;
            }
            double stereoExcl = stereoDurationSec - stereoTrailingSilenceSec;
            double spatialExcl = mapStereoToSpatial(stereoExcl);
            return spatialExcl + spatialTrailingSilenceSec;
        }
    }

    record MappedRegions(double outgoingStart, double outgoingEnd,
                         double incomingStart, double incomingEnd,
                         double leadingTruncation, double trailingTruncation) {}

    private TahoeSpatialTiming() {}

    /** Parses {@code songs[].attributes.spatialOffsets} JSON object (values in ms -> seconds). */
    static SpatialOffsets parseJson(JSONObject obj) {
        if (obj == null) return null;
        Boolean closeMatch = obj.has("isCloseMatch") && !obj.isNull("isCloseMatch")
                ? obj.optBoolean("isCloseMatch") : null;
        Double timeDriftSec = optMillisToSec(obj, "timeDrift");
        Double stereoLead = optMillisToSec(obj, "stereoLeadingSilenceInMilliseconds");
        Double stereoTrail = optMillisToSec(obj, "stereoTrailingSilenceInMilliseconds");
        Double spatialLead = optMillisToSec(obj, "spatialLeadingSilenceInMilliseconds");
        Double spatialTrail = optMillisToSec(obj, "spatialTrailingSilenceInMilliseconds");
        Double startOffset = optMillisToSec(obj, "startOffsetInMilliseconds");
        Double endOffset = optMillisToSec(obj, "endOffsetInMilliseconds");
        var points = new ArrayList<AlignmentPoint>();
        if (startOffset != null) {
            points.add(new AlignmentPoint(0.0, startOffset));
        }
        if (closeMatch == null && timeDriftSec == null && points.isEmpty()
                && startOffset == null && endOffset == null) {
            return null;
        }
        return new SpatialOffsets(closeMatch, timeDriftSec, stereoLead, stereoTrail,
                spatialLead, spatialTrail, startOffset, endOffset, points);
    }

    /** Classifies an ExoPlayer track format as spatial/multichannel ({@code true}),
     *  stereo/mono ({@code false}), or unknown/non-audio ({@code null}). */
    static Boolean isSpatialAudioFormat(String sampleMimeType, String codecs, int channelCount) {
        if (channelCount > 2) return Boolean.TRUE;
        boolean codecDolby = false;
        if (codecs != null) {
            String lower = codecs.toLowerCase(java.util.Locale.ROOT);
            if (lower.contains("ec+3") || lower.contains("ac-4")) {
                codecDolby = true;
            }
        }
        if (codecDolby) return Boolean.TRUE;
        if (sampleMimeType != null) {
            if ("audio/eac3-joc".equals(sampleMimeType)
                    || "audio/ac4".equals(sampleMimeType)) {
                return Boolean.TRUE;
            }
            if (sampleMimeType.startsWith("audio/")) {
                return Boolean.FALSE;
            }
        }
        return null;
    }

    private static Double optMillisToSec(JSONObject obj, String key) {
        if (!obj.has(key) || obj.isNull(key)) return null;
        double v = obj.optDouble(key, Double.NaN);
        return Double.isFinite(v) ? v / 1000.0 : null;
    }

    /** 25G83 0x27ecbe844 / 26B131 0x2b5e9a178 pair complexity mask:
     *  intersect outgoing and incoming spatial complexity masks. */
    static int pairAllowedMask(boolean outgoingSpatial, SpatialOffsets outgoingOffsets,
                               boolean incomingSpatial, SpatialOffsets incomingOffsets) {
        int outMask = (!outgoingSpatial || outgoingOffsets == null)
                ? TahoeTransitionComplexity.ALL_ALGORITHMS
                : outgoingOffsets.allowedMask(true);
        int inMask = (!incomingSpatial || incomingOffsets == null)
                ? TahoeTransitionComplexity.ALL_ALGORITHMS
                : incomingOffsets.allowedMask(true);
        return outMask & inMask;
    }

    /**
     * 25G83 {@code 0x27ecaabc8/b7b8/bb94/c0ac} & 26B131 {@code 0x2b5e7f054/7f448/801e8/80658/80c64}:
     * maps stereo regions into spatial song time (for whichever lanes are spatial),
     * applies symmetric leading/trailing truncation, and validates both lanes against
     * {@code [0, songDuration]}, {@code >= 1.0s} min duration, and {@code <= 1.0s} max delta.
     *
     * @return mapped regions, or {@code null} if invalid after truncation.
     */
    static MappedRegions mapAndValidate(
            double stereoOutStart, double stereoOutEnd,
            double stereoInStart, double stereoInEnd,
            boolean outgoingSpatial, SpatialOffsets outgoingOffsets, double outgoingDurationSec,
            boolean incomingSpatial, SpatialOffsets incomingOffsets, double incomingDurationSec) {
        return mapAndValidate(stereoOutStart, stereoOutEnd, stereoInStart, stereoInEnd,
                outgoingSpatial, outgoingOffsets, outgoingDurationSec,
                incomingSpatial, incomingOffsets, incomingDurationSec, true);
    }

    static MappedRegions mapAndValidate(
            double stereoOutStart, double stereoOutEnd,
            double stereoInStart, double stereoInEnd,
            boolean outgoingSpatial, SpatialOffsets outgoingOffsets, double outgoingDurationSec,
            boolean incomingSpatial, SpatialOffsets incomingOffsets, double incomingDurationSec,
            boolean allowTruncation) {
        if (!Double.isFinite(stereoOutStart) || !Double.isFinite(stereoOutEnd)
                || !Double.isFinite(stereoInStart) || !Double.isFinite(stereoInEnd)
                || Double.isNaN(outgoingDurationSec) || outgoingDurationSec <= 0.0
                || Double.isNaN(incomingDurationSec) || incomingDurationSec <= 0.0) {
            return null;
        }
        double mappedOutStart = (outgoingSpatial && outgoingOffsets != null)
                ? outgoingOffsets.mapStereoToSpatial(stereoOutStart) : stereoOutStart;
        double mappedOutEnd = (outgoingSpatial && outgoingOffsets != null)
                ? outgoingOffsets.mapStereoToSpatial(stereoOutEnd) : stereoOutEnd;
        double mappedInStart = (incomingSpatial && incomingOffsets != null)
                ? incomingOffsets.mapStereoToSpatial(stereoInStart) : stereoInStart;
        double mappedInEnd = (incomingSpatial && incomingOffsets != null)
                ? incomingOffsets.mapStereoToSpatial(stereoInEnd) : stereoInEnd;
        if (!(mappedOutEnd > mappedOutStart) || !(mappedInEnd > mappedInStart)) {
            return null;
        }

        double origOutDur = mappedOutEnd - mappedOutStart;
        double origInDur = mappedInEnd - mappedInStart;

        double leadingTrunc = 0.0;
        double trailingTrunc = 0.0;
        double outStart = mappedOutStart;
        double outEnd = mappedOutEnd;
        double inStart = mappedInStart;
        double inEnd = mappedInEnd;
        if (allowTruncation) {
            leadingTrunc = Math.max(0.0, Math.max(-mappedOutStart, -mappedInStart));
            trailingTrunc = Math.max(0.0, Math.max(
                    mappedOutEnd - outgoingDurationSec,
                    mappedInEnd - incomingDurationSec));

            outStart = mappedOutStart + leadingTrunc;
            outEnd = mappedOutEnd - trailingTrunc;
            if (!(outEnd > outStart)) {
                outStart = mappedOutStart;
                outEnd = mappedOutEnd;
            }
            inStart = mappedInStart + leadingTrunc;
            inEnd = mappedInEnd - trailingTrunc;
            if (!(inEnd > inStart)) {
                inStart = mappedInStart;
                inEnd = mappedInEnd;
            }
        }

        if (!isValidRegion(outStart, outEnd, origOutDur, outgoingDurationSec)) return null;
        if (!isValidRegion(inStart, inEnd, origInDur, incomingDurationSec)) return null;
        return new MappedRegions(outStart, outEnd, inStart, inEnd, leadingTrunc, trailingTrunc);
    }

    private static boolean isValidRegion(double start, double end, double origDur, double songDurationSec) {
        if (start < 0.0 || end > songDurationSec) return false;
        double dur = end - start;
        if (dur < MIN_SPATIAL_REGION_DURATION_SECONDS) return false;
        return Math.abs(origDur - dur) <= MAX_TRUNCATED_DURATION_DELTA_SECONDS;
    }

    /** 26B131 0x2ad651888 / 0x2ad625dd0: 7.1.4 (12ch) symmetric channel pairing:
     *  5 stereo pairs (L/R, Ls/Rs, Lrs/Rrs, Ltf/Rtf, Ltr/Rtr) + 2 mono channels (C, LFE).
     *  Returns array of {chA, chB} where chB == -1 denotes a mono channel. */
    static int[][] channelGroups(int channels) {
        if (channels <= 1) return new int[][]{{0, -1}};
        if (channels == 2) return new int[][]{{0, 1}};
        if (channels == 12) {
            // Standard Android/Dolby 7.1.4 order:
            // 0:FL, 1:FR, 2:FC, 3:LFE, 4:BL/SL, 5:BR/SR, 6:SL/BL, 7:SR/BR, 8:TFL, 9:TFR, 10:TBL, 11:TBR
            return new int[][]{
                    {0, 1}, {4, 5}, {6, 7}, {8, 9}, {10, 11}, {2, -1}, {3, -1}
            };
        }
        if (channels == 6) {
            // 5.1: 0:FL, 1:FR, 2:FC, 3:LFE, 4:SL, 5:SR
            return new int[][]{{0, 1}, {4, 5}, {2, -1}, {3, -1}};
        }
        if (channels == 8) {
            // 7.1: 0:FL, 1:FR, 2:FC, 3:LFE, 4:BL, 5:BR, 6:SL, 7:SR
            return new int[][]{{0, 1}, {4, 5}, {6, 7}, {2, -1}, {3, -1}};
        }
        // Generic fallback: pair adjacent channels, trailing odd channel mono.
        int count = (channels + 1) / 2;
        int[][] groups = new int[count][2];
        for (int i = 0; i < count; i++) {
            int a = i * 2;
            int b = a + 1 < channels ? a + 1 : -1;
            groups[i][0] = a;
            groups[i][1] = b;
        }
        return groups;
    }
}
