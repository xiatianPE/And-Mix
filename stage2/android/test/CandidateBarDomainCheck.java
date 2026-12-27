package dev.amautomix.diagnostics;

import java.util.ArrayList;

/** Host check for the bar-level Flex grid. 25G83 scale 1 is a bar/downbeat,
 *  scale 2 a segment boundary and scale 3 a section boundary. Selecting only
 *  scale >= 2 used to make every candidate bar index a four-bar segment. */
public final class CandidateBarDomainCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static ArrayList<TahoeFlexEvent> grid(int bars) {
        var events = new ArrayList<TahoeFlexEvent>();
        double time = 0;
        for (int bar = 0; bar < bars; bar++) {
            // One bar event per bar; bar 0 is also a section boundary.
            events.add(new TahoeFlexEvent(time, bar == 0 ? 3 : 1, 0));
            time += 0.5;
            // Bar 3 is missing a beat: two scale-0 beats instead of three.
            int beats = bar == 3 ? 2 : 3;
            for (int beat = 0; beat < beats; beat++) {
                events.add(new TahoeFlexEvent(time, 0, 0));
                time += 0.5;
            }
        }
        return events;
    }

    private static ArrayList<TahoeFlexEvent> shiftedGrid() {
        return grid(8);
    }

    public static void main(String[] args) {
        var downbeats = TahoeFlexEvent.downbeats(shiftedGrid());
        require(downbeats.size() == 8, "one bar event per bar");

        var phrase = TahoeFlexEvent.firstPhraseDownbeat(downbeats);
        require(phrase != null, "phrase exists");
        int phraseBar = TahoeDuration.phraseBarIndex(downbeats, phrase);
        require(phraseBar == 0, "phrase maps to its bar ordinal");

        int endPhraseBar = TahoeDuration.candidatePhraseBar(downbeats, phrase);
        require(endPhraseBar >= 0 && endPhraseBar <= 3,
                "outgoing phrase anchor must stay in the 0..3 bar phase: " + endPhraseBar);
        require(endPhraseBar == phraseBar,
                "candidate phrase must use the first phrase bar index");

        int barSelected = 0;
        for (int index = 0; index < downbeats.size(); index++) {
            if (index > endPhraseBar && (index & 3) == (endPhraseBar & 3)) barSelected++;
        }
        require(barSelected == 1, "eight-bar grid exposes one later four-bar boundary");

        // A 3-minute song exposes many four-bar phrase boundaries, not just the
        // final bar. This is the regression for the old last-4 anchor.
        var longGrid = grid(16);
        var longDownbeats = TahoeFlexEvent.downbeats(longGrid);
        var longPhrase = TahoeFlexEvent.firstPhraseDownbeat(longDownbeats);
        int longPhraseBar = TahoeDuration.candidatePhraseBar(longDownbeats, longPhrase);
        require(longPhraseBar >= 0 && longPhraseBar <= 3,
                "long-grid phrase anchor must stay in 0..3: " + longPhraseBar);
        int longSelected = 0;
        for (int index = 0; index < longDownbeats.size(); index++) {
            if (index > longPhraseBar && (index & 3) == (longPhraseBar & 3)) longSelected++;
        }
        require(longSelected > 1,
                "outgoing candidate generation must expose multiple 4-bar phrase boundaries: "
                        + longSelected);
        require(TahoeDuration.phraseBarIndex(downbeats, null) == -1, "missing phrase is -1");

        // .235 moved the candidate grid to scale=1 bars. Beat matching must accept
        // bar endpoints, not only segment/section boundaries (scale >= 2).
        var barFirst = downbeats.get(1);
        var barLast = downbeats.get(5);
        require(barFirst.eventOrdinal() == 4 && barLast.eventOrdinal() == 19,
                "expected bar event positions");
        require(shiftedGrid().get(barFirst.eventOrdinal()).scale() == 1
                        && shiftedGrid().get(barLast.eventOrdinal()).scale() == 1,
                "bar endpoints use scale 1");
        var barCandidate = new TahoeDuration.Candidate(
                barFirst.eventOrdinal(), barFirst.time(), barFirst.nonShortOrdinal(),
                barLast.eventOrdinal(), barLast.time(), barLast.nonShortOrdinal());
        long matched = TahoeDuration.matchedBarCount(
                barCandidate, barCandidate, 1, shiftedGrid(), shiftedGrid());
        require(matched == 4, "scale=1 bar endpoints must produce a valid Beat match");

        var beatOnly = new TahoeDuration.Candidate(1, 0.5, 0, 2, 1.0, 0);
        require(TahoeDuration.matchedBarCount(
                        beatOnly, beatOnly, 1, shiftedGrid(), shiftedGrid()) == -1,
                "scale=0 endpoints must not pass the bar range");

        System.out.println("PASS: bar-level Flex grid keeps one downbeat per bar and end-phrase anchoring");
    }
}
