package dev.amautomix.diagnostics;

import java.util.ArrayList;
import java.util.List;

/** Step 5 regression: Style 8 uses the normalized bar score (bars/8.0),
 *  matching bars use the shorter aligned span, and Style 9 must beat Style 8
 *  at eight bars. The 13>17 case still includes the reference follow vocal map
 *  (the region 16.34-27.0 contains a strength-4 vocal), which is the input
 *  that makes 27.0 win. Android currently receives followVocals=-1; .250 must
 *  fill that map before the live device selection can match this reference. */
public final class BeatRecipeScoringCheck {
    public static void main(String[] args) {
        if (args.length == 0) throw new AssertionError("host score library path required");
        System.load(args[0]);

        var events = events();
        var outgoing13 = new TahoeDuration.Candidate(512, 198.26, 128, 544, 210.42, 136);
        var c0 = new TahoeDuration.Candidate(1, 0.34, 0, 17, 5.67, 4);
        var c1 = new TahoeDuration.Candidate(17, 5.67, 4, 49, 16.34, 12);
        var c2 = new TahoeDuration.Candidate(49, 16.34, 12, 81, 27.0, 20);
        var c3 = new TahoeDuration.Candidate(81, 27.0, 20, 113, 37.67, 28);
        var c4 = new TahoeDuration.Candidate(113, 37.67, 28, 145, 48.33, 36);

        // 13>17: 0.34/5.67 have a short scaled bar factor; 16.34 is penalised
        // by the reference follow vocal; 27.0 becomes the winner.
        var ranking = new TahoeBeatRanking<TahoeDuration.Candidate>();
        offer(ranking, outgoing13, c0, 0.25, false);
        offer(ranking, outgoing13, c1, 0.75, false);
        offer(ranking, outgoing13, c2, 1.0, true);
        offer(ranking, outgoing13, c3, 1.0, false);
        offer(ranking, outgoing13, c4, 1.0, false);
        complete(ranking);
        var thirteen = ranking.select();
        require(!thirteen.pending(), "13>17 ranking pending");
        require(thirteen.winner() != null, "13>17 winner");
        require(Math.abs(thirteen.winner().value().start() - 27.0) < 1e-9,
                "13>17 selected start " + thirteen.winner().value().start());
        require(Math.abs(thirteen.winner().value().end() - 37.67) < 1e-9,
                "13>17 selected end " + thirteen.winner().value().end());

        // Diagnostic for the current device input: followVocals=-1 makes the
        // reference vocal penalty unavailable, so the same score selects the
        // 16.34-27.0 region (end 27.0) instead of a 27.0 start.
        var noVocal = new TahoeBeatRanking<TahoeDuration.Candidate>();
        offer(noVocal, outgoing13, c0, 0.25, false);
        offer(noVocal, outgoing13, c1, 0.75, false);
        offer(noVocal, outgoing13, c2, 1.0, false);
        offer(noVocal, outgoing13, c3, 1.0, false);
        offer(noVocal, outgoing13, c4, 1.0, false);
        complete(noVocal);
        var noVocalWinner = noVocal.select().winner();
        require(Math.abs(noVocalWinner.value().start() - 16.34) < 1e-9,
                "current-input 13>17 start " + noVocalWinner.value().start());
        require(Math.abs(noVocalWinner.value().end() - 27.0) < 1e-9,
                "current-input 13>17 end " + noVocalWinner.value().end());
        System.out.println("INFO: 13>17 without follow vocal map selects "
                + noVocalWinner.value().start() + "-" + noVocalWinner.value().end());

        var outgoing25 = new TahoeDuration.Candidate(370, 173.43, 84, 402, 188.44, 100);
        var a0 = new TahoeDuration.Candidate(5, 2.5, 0, 37, 18.5, 9);
        var a1 = new TahoeDuration.Candidate(45, 22.5, 9, 77, 38.5, 25);
        var a2 = new TahoeDuration.Candidate(77, 38.5, 25, 109, 54.5, 41);
        var ranking25 = new TahoeBeatRanking<TahoeDuration.Candidate>();
        offer(ranking25, outgoing25, a0, 0.5625, false);
        offer(ranking25, outgoing25, a1, 1.0, false);
        offer(ranking25, outgoing25, a2, 1.0, false);
        complete(ranking25);
        var twentyFive = ranking25.select();
        require(!twentyFive.pending(), "25>31 ranking pending");
        require(twentyFive.winner() != null, "25>31 winner");
        require(Math.abs(twentyFive.winner().value().start() - 22.5) < 1e-9,
                "25>31 selected start " + twentyFive.winner().value().start());

        // 25G83 0x27ecd1554 / 26B131 0x2b5eb3008: matchedBarCount requires
        // scaledIncomingBars == outgoingBars (returns -1 on mismatch).
        var scaled0 = new TahoeDuration.Candidate(2, 0.48, 0, 37, 18.5, 9);
        var scaled1 = new TahoeDuration.Candidate(13, 6.5, 11, 77, 38.5, 19);
        var scaled16 = new TahoeDuration.Candidate(1, 5.67, 4, 17, 16.34, 10);
        require(TahoeDuration.matchedBarCount(outgoing25, scaled0, 1, eventsLarge(), eventsLarge()) == -1,
                "9 vs 16 bars must return -1");
        require(TahoeDuration.matchedBarCount(outgoing25, scaled1, 1, eventsLarge(), eventsLarge()) == -1,
                "8 vs 16 bars (rel=1) must return -1");
        require(TahoeDuration.matchedBarCount(outgoing25, scaled1, 0, eventsLarge(), eventsLarge()) == -1,
                "8/2 vs 16 bars (rel=0) must return -1");
        require(TahoeDuration.matchedBarCount(outgoing25, scaled1, 2, eventsLarge(), eventsLarge()) == 16,
                "8*2 == 16 bars (rel=2) must return 16");
        require(TahoeDuration.matchedBarCount(outgoing13, scaled1, 1, eventsLarge(), eventsLarge()) == 8,
                "8 == 8 bars (rel=1) must return 8");
        require(TahoeDuration.matchedBarCount(outgoing13, scaled16, 1, eventsLarge(), eventsLarge()) == -1,
                "6 vs 8 bars must return -1");
        // First Class (107 BPM) -> Glamorous (131 BPM) Core 26 (25G83 base=10.0) regression:
        var fcOut = new TahoeDuration.Candidate(216, 130.42, 58, 280, 166.33, 74);
        var glam8 = new TahoeDuration.Candidate(16, 8.53, 4, 48, 23.18, 12);
        var glam16 = new TahoeDuration.Candidate(16, 8.53, 4, 80, 37.84, 20);
        long fcMatched8 = TahoeDuration.matchedBarCount(fcOut, glam8, 1, eventsLarge(), eventsLarge());
        require(fcMatched8 == -1, "First Class 16 vs Glamorous 8 bars must return -1");
        require(TahoeBeatRecipeScoring.style12(fcOut, glam8, 252, 129, fcMatched8,
                false, 0.956861264) == 0.0, "First Class 8-bar Style 12 must score 0.0");
        long fcMatched16 = TahoeDuration.matchedBarCount(fcOut, glam16, 1, eventsLarge(), eventsLarge());
        require(fcMatched16 == 16, "First Class 16 vs Glamorous 16 bars must return 16");
        double fcScore16 = TahoeBeatRecipeScoring.style12(fcOut, glam16, 252, 129, fcMatched16,
                false, 0.956861264);
        require(Math.abs(fcScore16 - 9.697103) < 1e-5,
                "First Class 16-bar Core 26 Style 12 expected ~9.697103, got " + fcScore16);
        var s0 = TahoeBeatRecipeScoring.style9(outgoing25, scaled0, 129, true, 8,
                false, false, 1.2604532418909529);
        var s1 = TahoeBeatRecipeScoring.style9(outgoing25, scaled1, 129, true, 8,
                false, false, 1.4557554917454374);
        require(s0 > 0.0, "style9 explicit matchedBars=8 scores: " + s0);
        require(s1 > 0.0, "style9 8/16 candidate must score: " + s1);

        // 25G83 0x27ecccd08..0x27ecccd40: Style 12 requires before(0.16) >= 0xFC
        // (incompatible under normal 0.16 threshold) AND after(0.287) <= 0xFB
        // (compatible under expanded 0.287 threshold).
        require(TahoeBeatRecipeScoring.styleTwelveAfterTag(120.0, 180.0) == 252,
                "scaled 180 BPM must fail the expanded band");
        require(TahoeBeatRecipeScoring.styleTwelveAfterTag(107.0, 131.0) == 129,
                "scaled 131 BPM must pass the expanded band");
        var style12 = TahoeBeatRecipeScoring.style12(outgoing25, scaled1, 252, 129, 8,
                false, 1.4557554917454374);
        require(style12 > 0.0, "style12 incompatible-before/compatible-after must score: " + style12);
        require(TahoeBeatRecipeScoring.style12(outgoing25, scaled1, 129, 252, 8,
                false, 1.4557554917454374) == 0.0,
                "style12 reversed gate must not score");
        require(TahoeBeatRecipeScoring.style12(outgoing25, scaled1, 129, 129, 8,
                false, 1.4557554917454374) == 0.0,
                "style12 compatible-before must not score");

        // 25G83 0x27ecccd08/0x27ecccd28: same tempo pair, 0.16 then 0.287.
        // 107/131 is inside the expanded band; 180/128 is outside both.
        require(TahoeDuration.tempoCompatibilityRelationship(107.0, 131.0, 0) == 252,
                "107/131 must fail the normal 0.16 threshold");
        require(TahoeDuration.tempoCompatibilityRelationship(107.0, 131.0, 1) == 129,
                "107/131 must pass the expanded 0.287 threshold");
        require(TahoeDuration.tempoCompatibilityRelationship(180.0, 128.0, 1) == 252,
                "180/128 must fail even the expanded threshold");
        var expandedStack = TahoeBeatRecipeScoring.style12(outgoing25, scaled1, 252, 129, 8,
                false, 1.4557554917454374);
        require(expandedStack > 0.0, "style12 expanded tempo must score: " + expandedStack);

        // Eight bars: normalized Style 8 is 10, Style 9 is 15.
        double style8Eight = TahoeBeatRecipeScoring.style8(outgoing25, scaled1, 1, events,
                129, false, Double.NaN);
        double style9Eight = TahoeBeatRecipeScoring.style9(outgoing25, scaled1, 129, true, 8,
                false, false, Double.NaN);
        require(Math.abs(style8Eight - 10.14994) < 1e-9, "normalized style8 eight-bar score: " + style8Eight);
        require(Math.abs(style9Eight - 15.14994) < 1e-9, "style9 eight-bar score: " + style9Eight);
        require(style9Eight > style8Eight, "style9 must beat style8 at eight bars");

        // Sixteen bars: Style 12 is still scale 10, so Style 9's 15 wins.
        var sixteenBars = new TahoeDuration.Candidate(45, 22.5, 9, 77, 38.5, 25);
        double style12Sixteen = TahoeBeatRecipeScoring.style12(outgoing25, sixteenBars, 252, 129,
                16, false, Double.NaN);
        double style9Sixteen = TahoeBeatRecipeScoring.style9(outgoing25, sixteenBars, 129, true,
                16, false, false, Double.NaN);
        require(Math.abs(style12Sixteen - 10.14994) < 1e-9, "style12 sixteen-bar score: " + style12Sixteen);
        require(Math.abs(style9Sixteen - 15.14994) < 1e-9, "style9 sixteen-bar score: " + style9Sixteen);
        require(style9Sixteen > style12Sixteen, "style9 must beat style12 at sixteen bars");

        var finalRanking = new TahoeBeatRanking<TahoeDuration.Candidate>();
        double style8 = TahoeBeatRecipeScoring.style8(outgoing25, scaled1, 1, events,
                129, false, 1.4557554917454374);
        finalRanking.offer(8, style8, scaled1);
        finalRanking.offer(9, s0, a0);
        finalRanking.offer(9, s1, scaled1);
        complete(finalRanking);
        var finalWinner = finalRanking.select().winner();
        require(finalWinner != null && finalWinner.style() == 9
                        && Math.abs(finalWinner.value().start() - 6.5) < 1e-9,
                "style9 must beat style8 for 25>31: " + finalWinner);
        require(s1 > style8, "style9 score must exceed normalized style8: " + style8 + " >= " + s1);
        System.out.println("INFO: 25>31 style8=" + style8 + " style9 candidate0=" + s0
                + " candidate1=" + s1 + " style12=" + style12
                + " winner=" + finalWinner.style() + "@" + finalWinner.value().start());

        // The helper itself must return the scaled factor, not 1.0.
        require(Math.abs(TahoeDuration.style8BarRatio(outgoing13, scaled16, 1, events) - 0.75) < 1e-9,
                "scaled bar ratio 0.75");
        require(Math.abs(TahoeDuration.style8BarCount(scaled16, 1, events) - 0.75) < 1e-9,
                "style8 bar score must be the normalized interval count");
        var scaled25 = new TahoeDuration.Candidate(5, 2.5, 0, 37, 18.5, 9);
        require(Math.abs(TahoeDuration.style8BarCount(scaled25, 1, events) - 1.125) < 1e-9,
                "style8 2.5 candidate score");
        var scaledBar8 = new TahoeDuration.Candidate(45, 22.5, 9, 77, 38.5, 17);
        require(Math.abs(TahoeDuration.style8BarCount(scaledBar8, 1, events) - 1.0) < 1e-9,
                "style8 22.5 candidate score");
        require(Math.abs(TahoeDuration.style8BarCount(scaledBar8, 0, events) - 0.5) < 1e-9,
                "style8 half relationship halves the score");

        // Candidate binding: score the scaled window but keep the unscaled
        // candidate separate; the winner must carry the scaled window.
        var binding = new TahoeBeatRanking<TahoeDuration.Candidate>();
        var bindingIncoming = new TahoeDuration.Candidate(17, 5.67, 4, 49, 16.34, 12);
        offer(binding, outgoing13, bindingIncoming, 0.75, false);
        complete(binding);
        var bound = binding.select().winner();
        require(bound != null && bound.value().lastIndex() == 10,
                "winner must carry the scored scaled window, got " + bound);
        var outgoingBars16 = new TahoeDuration.Candidate(370, 173.43, 84, 402, 188.44, 100);
        require(Math.abs(TahoeDuration.style8BarRatio(outgoingBars16, scaled25, 1, events) - 0.5625) < 1e-9,
                "scaled bar ratio 0.5625");
        System.out.println("PASS: recipe ranking uses scaledBarCount and selects 27.0/22.5");
    }

    private static void offer(TahoeBeatRanking<TahoeDuration.Candidate> ranking,
                              TahoeDuration.Candidate outgoing, TahoeDuration.Candidate incoming,
                              double barRatio, boolean vocals) {
        // Force the candidate's lastIndex to the requested bar factor; the
        // native score is then the 25G83 formula, and the ranking is the real
        // TahoeBeatRanking used in production.
        long bars = Math.round((outgoing.lastIndex() - outgoing.firstIndex()) * barRatio);
        var scaled = new TahoeDuration.Candidate(incoming.firstBeat(), incoming.start(), incoming.firstIndex(),
                incoming.lastBeat(), incoming.end(), incoming.firstIndex() + bars);
        double score = TahoeBeatRecipeScoring.style8(outgoing, scaled, 1, events(),
                129, vocals, Double.NaN);
        // The execution window must be the scored scaled window, not the
        // unscaled incoming candidate.
        ranking.offer(8, score, scaled);
    }

    private static void complete(TahoeBeatRanking<TahoeDuration.Candidate> ranking) {
        ranking.complete(3);
        ranking.complete(6);
        ranking.complete(8);
        ranking.complete(9);
        ranking.complete(12);
    }

    private static List<TahoeFlexEvent> events() {
        return events(160);
    }

    private static List<TahoeFlexEvent> eventsLarge() {
        return events(600);
    }

    private static List<TahoeFlexEvent> events(int count) {
        var events = new ArrayList<TahoeFlexEvent>(count);
        for (int i = 0; i < count; i++) events.add(new TahoeFlexEvent(i * 0.333, 1, 1.0));
        return events;
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
