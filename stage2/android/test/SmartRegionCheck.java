package dev.amautomix.diagnostics;

/** Pins the 25G83 Smart region rule: the last outgoing section span drives the
 *  transition, the incoming region is aligned to that span, only a 2 s minimum
 *  exists, and there is no 60 s cap. */
public final class SmartRegionCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
    private static void near(double actual, double expected, String label) {
        if (Math.abs(actual - expected) > 1e-9)
            throw new AssertionError(label + " expected=" + expected + " actual=" + actual);
    }
    private static java.nio.ByteBuffer map(double[][] timeLevel) {
        var map = java.nio.ByteBuffer.allocate(timeLevel.length * 16);
        for (int i = 0; i < timeLevel.length; i++) {
            map.putDouble(i * 16, timeLevel[i][1]);
            map.putDouble(i * 16 + 8, timeLevel[i][0]);
        }
        return map;
    }
    public static void main(String[] args) {
        var regions = TahoeSmartCrossFade.stylingRegionsFromSections(168.5, 182.5, 0.0, 200.0);
        require(regions != null, "section region accepted");
        near(regions.outgoingStart(), 168.5, "outgoing start");
        near(regions.outgoingEnd(), 182.5, "outgoing end");
        near(regions.incomingEnd() - regions.incomingStart(), 14.0,
                "incoming aligned to outgoing span");
        require(regions.incomingEnd() == 14.0, "incoming end");

        var longSection = TahoeSmartCrossFade.stylingRegionsFromSections(10.0, 100.0, 0.0, 200.0);
        require(longSection != null, "no 60 s cap");
        near(longSection.outgoingEnd() - longSection.outgoingStart(), 90.0, "long section kept");

        require(TahoeSmartCrossFade.stylingRegionsFromSections(10.0, 11.9, 0.0, 200.0) == null,
                "2 s minimum");
        require(TahoeSmartCrossFade.stylingRegionsFromSections(10.0, 20.0, 190.0, 195.0) == null,
                "incoming track exhaustion rejects");
        require(TahoeSmartCrossFade.stylingRegionsFromSections(20.0, 10.0, 0.0, 200.0) == null,
                "inverted outgoing range rejects");

        // 25G83 0x27ecaed14 / 0x27ecaee80 / 26B131 0x2b5e83c18: outgoing requires
        // delta <= -6.0, OLS tail slope <= -1.0, and consistent trend -> 0x41.
        var section = new TahoeFlexEvent.SongInterval(
                new TahoeFlexEvent(10.0, 1, 1.0), new TahoeFlexEvent(20.0, 1, 1.0));
        var fadeMap = map(new double[][]{
                {10, -20}, {11, -20}, {12, -20}, {13, -20}, {14, -20},
                {15, -20}, {16, -20}, {17, -20}, {18, -20}, {19, -20}, {20, -20},
                {21, -22}, {22, -24}, {23, -26}, {24, -28}, {25, -30},
                {26, -32}, {27, -34}, {28, -36}, {29, -38}, {30, -40},
        });
        int fadeTag = TahoeSmartCrossFade.sectionTrendTag(fadeMap, section, true);
        require(fadeTag == 0x41, "outgoing consistent falling slope<=-1 must be 0x41: " + fadeTag);

        var slowFadeMap = map(new double[][]{
                {10, -20}, {11, -20}, {12, -20}, {13, -20}, {14, -20},
                {15, -20}, {16, -20}, {17, -20}, {18, -20}, {19, -20}, {20, -20},
                {21, -28}, {22, -28}, {23, -28}, {24, -28}, {25, -28},
                {26, -28}, {27, -28}, {28, -28}, {29, -28}, {30, -28},
        });
        require(TahoeSmartCrossFade.sectionTrendTag(slowFadeMap, section, true) == -1,
                "outgoing flat tail (|slope| < 1.0) must reject as 0x40");

        // First Class regression: delta <= -6.0 with non-monotonic tail must reject (never 0x41).
        var nonMonoMap = map(new double[][]{
                {10, -10}, {11, -10}, {12, -10}, {13, -10}, {14, -10},
                {15, -10}, {16, -10}, {17, -10}, {18, -10}, {19, -10}, {20, -10},
                {21, -25}, {22, -20}, {23, -30}, {24, -22}, {25, -35},
        });
        require(TahoeSmartCrossFade.sectionTrendTag(nonMonoMap, section, true) == -1,
                "First Class non-monotonic falling tail must reject");

        var quietMap = map(new double[][]{
                {10, -35}, {11, -35}, {12, -35}, {13, -35}, {14, -35},
                {15, -35}, {16, -35}, {17, -35}, {18, -35}, {19, -35}, {20, -35},
                {21, -40}, {22, -40}, {23, -40}, {24, -40}, {25, -40},
        });
        require(TahoeSmartCrossFade.sectionTrendTag(quietMap, section, true) < 0,
                "outgoing delta > -6 dB rejects");

        var fastFade = map(new double[][]{
                {10, -20}, {11, -20}, {12, -20}, {13, -20},
                {14, -28}, {15, -36},
        });
        near(TahoeSmartCrossFade.outgoingNonSilentDuration(fastFade, 13.0), 2.0,
                "Smart outgoing non-silent prefix has no Beat fade-rate gate");
        require(TahoeSmartCrossFade.outgoingNonSilentDuration(slowFadeMap, 20.0) > 0.0,
                "outgoing slow fade is accepted");
        var thresholdTail = map(new double[][]{
                {10, -45.0}, {11, -59.9}, {12, -60.0}, {13, -10.0},
        });
        near(TahoeSmartCrossFade.outgoingNonSilentDuration(thresholdTail, 10.0), 1.0,
                "Smart outgoing non-silent prefix stops at <= -60.0 dB");
        near(TahoeSmartCrossFade.outgoingNonSilentDuration(thresholdTail, 12.0), 0.0,
                "Smart outgoing sample at -60.0 dB is silent");
        require(!TahoeSmartCrossFade.passesOutgoingLoudnessGate(fastFade, 10.0, 15.0),
                "25G83 0x27eccda1c rejects Beat outgoing candidate with |fadeRate| >= 1.0");
        require(TahoeSmartCrossFade.passesOutgoingLoudnessGate(fastFade, 10.0, 13.0),
                "25G83 0x27eccda1c accepts steady Beat outgoing candidate");
        require(!TahoeSmartCrossFade.passesOutgoingLoudnessGate(quietMap, 10.0, 20.0),
                "25G83 0x27eccda1c rejects Beat outgoing candidate <= -30 dB");

        var incomingSection = new TahoeFlexEvent.SongInterval(
                new TahoeFlexEvent(5.0, 1, 1.0), new TahoeFlexEvent(10.0, 1, 1.0));
        var risingMap = map(new double[][]{
                {0, -36}, {1, -34}, {2, -32}, {3, -30}, {4, -28}, {5, -26},
                {6, -20}, {7, -20}, {8, -20}, {9, -20}, {10, -20},
        });
        int risingTag = TahoeSmartCrossFade.sectionTrendTag(risingMap, incomingSection, false);
        require(risingTag == 0, "incoming +6 dB consistent slope>=1 tag must be 0: " + risingTag);
        require(TahoeSmartCrossFade.isIncomingTrendAccepted(risingTag), "tag 0 accepted");
        require(TahoeSmartCrossFade.preferredStyleFromTrend(risingTag, 10.0) == 3,
                "consistent rising must select 3");
        require(TahoeSmartCrossFade.preferredStyleFromTrend(risingTag, 4.0) == 33,
                "consistent rising short tail must select 33");
        var flatRise = map(new double[][]{
                {0, -30}, {1, -30}, {2, -30}, {3, -30}, {4, -30}, {5, -30},
                {6, -20}, {7, -20}, {8, -20}, {9, -20}, {10, -20},
        });
        int flatRiseTag = TahoeSmartCrossFade.sectionTrendTag(flatRise, incomingSection, false);
        require(flatRiseTag == 1, "incoming +6 dB flat head slope tag must be 1: " + flatRiseTag);
        require(TahoeSmartCrossFade.preferredStyleFromTrend(flatRiseTag, 10.0) == 4,
                "flat head rising must select 4");
        var noisySection = new TahoeFlexEvent.SongInterval(
                new TahoeFlexEvent(5.0, 1, 1.0), new TahoeFlexEvent(10.0, 1, 1.0));
        var noisyRise = map(new double[][]{
                {0, -40}, {1, -20}, {2, -40}, {3, -20}, {4, -40},
                {5, -20}, {6, -20}, {7, -20}, {8, -20}, {9, -20}, {10, -20},
        });
        int noisyTag = TahoeSmartCrossFade.sectionTrendTag(noisyRise, noisySection, false);
        require(noisyTag == 1, "incoming +6 dB inconsistent tag must be 1: " + noisyTag);
        require(TahoeSmartCrossFade.preferredStyleFromTrend(noisyTag, 10.0) == 4,
                "inconsistent rising must select 4");

        // 25G83 0x27ecd6f20:324-326 / 26B131 0x2b5ebef80:583-585: only tag <= 0x3F accepted.
        require(TahoeSmartCrossFade.preferredStyleFromTrend(0, 10.0) == 3,
                "trend 0 long tail selects 3");
        require(TahoeSmartCrossFade.preferredStyleFromTrend(0, 4.0) == 33,
                "trend 0 short tail selects 33");
        require(TahoeSmartCrossFade.preferredStyleFromTrend(1, 10.0) == 4,
                "trend 1 long tail selects 4");
        require(TahoeSmartCrossFade.preferredStyleFromTrend(1, 4.0) == 44,
                "trend 1 short tail selects 44");
        for (int rejected : new int[]{0x80, 0xFE, 0x40, 0x41}) {
            require(!TahoeSmartCrossFade.isIncomingTrendAccepted(rejected),
                    "incoming tag > 0x3F must be rejected: " + rejected);
            require(TahoeSmartCrossFade.preferredStyleFromTrend(rejected, 10.0) == -1,
                    "rejected incoming tag must return -1: " + rejected);
            require(TahoeSmartCrossFade.scoreCandidates(regions, rejected, 10.0, true).isEmpty(),
                    "rejected incoming tag must score empty: " + rejected);
        }
        require(TahoeSmartCrossFade.sectionTrendTag(null, incomingSection, false) == 0xFE,
                "missing incoming map is the 0xFE trend code");
        require(!TahoeSmartCrossFade.acceptsSectionTrend(null, incomingSection, false),
                "missing incoming map must not pass incoming trend gate");

        var startMap = map(new double[][]{
                {0, -20}, {1, -20}, {2, -20}, {3, -20}, {4, -20}, {5, -20},
        });
        var firstSection = new TahoeFlexEvent.SongInterval(
                new TahoeFlexEvent(5.0, 1, 1.0), new TahoeFlexEvent(8.0, 1, 1.0));
        near(TahoeSmartCrossFade.incomingNonSilentStart(startMap, firstSection), 0.0,
                "incoming loudness region start");
        var quietHead = map(new double[][]{
                {0, -65.0}, {1, -55.0}, {2, -40.0}, {3, -60.0}, {4, -20.0}, {5, -20.0}, {6, -20.0},
        });
        near(TahoeSmartCrossFade.incomingNonSilentStart(quietHead, firstSection), 4.0,
                "Smart incoming prefix stops at <= -60.0 dB");
        var quietContinuous = map(new double[][]{
                {0, -65.0}, {1, -55.0}, {2, -40.0}, {3, -35.0}, {4, -32.0}, {5, -20.0}, {6, -20.0},
        });
        near(TahoeSmartCrossFade.incomingNonSilentStart(quietContinuous, firstSection), 1.0,
                "Smart incoming prefix includes -55..-32 dB samples above -60.0 dB");
        var marginRegions = new TahoeSmartCrossFade.StylingRegions(50.5, 60.0, 0.0, 9.5);
        require(TahoeSmartCrossFade.outgoingAfterPlacement(marginRegions, 40_000_000L, 100.0, 10.5)
                == TahoeSmartCrossFade.AfterPlacement.ALLOWED,
                "outgoingAfterPlacement allows start == cur + safetyMargin");
        require(TahoeSmartCrossFade.outgoingAfterPlacement(
                new TahoeSmartCrossFade.StylingRegions(50.49, 60.0, 0.0, 9.51), 40_000_000L, 100.0, 10.5)
                == TahoeSmartCrossFade.AfterPlacement.TOO_EARLY,
                "outgoingAfterPlacement rejects start < cur + safetyMargin");
        require(TahoeSmartCrossFade.outgoingAfterPlacement(marginRegions, 90_000_000L, 100.0, 10.5)
                == TahoeSmartCrossFade.AfterPlacement.INVALID_REQUEST,
                "outgoingAfterPlacement rejects cur + safetyMargin > duration");

        var typed = TahoeSmartCrossFade.stylingRegionsAt(10.0, 100.0, 100.0,
                java.util.List.of(), 1.2);
        require(typed != null, "non-zero incoming start accepted");
        near(typed.incomingStart(), 1.2, "non-zero incoming start is not clamped to zero");

        // 25G83 0x27ecda2c8: rhythmic start searches the last two downbeats
        // before firstSection.start within outgoingDuration, never jumping to
        // firstSection.start itself when no preceding downbeat fits.
        var introEvents = java.util.List.of(
                new TahoeFlexEvent(0.5, 1, 1.0),
                new TahoeFlexEvent(10.0, 1, 1.0),
                new TahoeFlexEvent(28.0, 1, 1.0),
                new TahoeFlexEvent(32.5, 3, 1.0));
        near(TahoeSmartCrossFade.incomingRhythmicStart(introEvents, 5.0), 28.0,
                "preceding downbeat within outgoing duration");
        require(Double.isNaN(TahoeSmartCrossFade.incomingRhythmicStart(introEvents, 3.0)),
                "no preceding downbeat within outgoing duration returns NaN");

        // D5-09: stylingRegionsAt combines rhythmic start and nonSilentStart via Math.max.
        var combined = TahoeSmartCrossFade.stylingRegionsAt(10.0, 100.0, 100.0, introEvents, 1.2, 5.0);
        require(combined != null, "combined rhythmic+nonSilent region accepted");
        near(combined.incomingStart(), 28.0, "D5-09 max(nonSilent=1.2, rhythmic=28.0) must be 28.0");
        // D5-11 / D5-12: Core 26 vs Core 27 Smart (3.0 vs 10.0) and Dead-Air (2.0 vs 1.0) base scores.
        var scores26 = TahoeSmartCrossFade.scoreCandidates(regions, 0, 10.0, false, false);
        var scores27 = TahoeSmartCrossFade.scoreCandidates(regions, 0, 10.0, false, true);
        near(scores26.get(0).score(), 3.0, "D5-11 Core 26 Smart base score 3.0");
        near(scores27.get(0).score(), 10.0, "D5-11 Core 27 Smart base score 10.0");
        near(TahoeLowerPolicyScore.score(TahoePolicySelector.Algorithm.DEAD_AIR, 0.0, false, false),
                2.0, "D5-12 Core 26 Dead-Air base score 2.0");
        near(TahoeLowerPolicyScore.score(TahoePolicySelector.Algorithm.DEAD_AIR, 0.0, false, true),
                1.0, "D5-12 Core 27 Dead-Air base score 1.0");

        System.out.println("PASS: Smart section-driven regions, outgoing-span alignment, 2 s minimum, no 60 s cap");
        System.out.println("PASS: Smart -60 dB non-silent prefix, Beat -30 dB/|fadeRate|<1 gate, +/-6 dB tag, safetyMargin, non-zero incoming start");
    }
}
