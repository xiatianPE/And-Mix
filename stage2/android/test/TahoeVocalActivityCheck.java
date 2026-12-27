package dev.amautomix.diagnostics;

import java.util.List;

/** Host regression for multi-interval vocal coverage rather than one song-wide
 *  boolean. */
public final class TahoeVocalActivityCheck {
    public static void main(String[] args) {
        var intervals = List.of(
                new TahoeVocalInterval(0.0, 2.0, 4),
                new TahoeVocalInterval(5.0, 6.0, 1),
                new TahoeVocalInterval(7.0, 8.0, 3));
        require(TahoeVocalActivity.coverage(intervals, 0.0, 1.0) == 1.0, "covered window");
        require(TahoeVocalActivity.coverage(intervals, 2.0, 3.0) == 0.0, "clean window");
        require(TahoeVocalActivity.significantForCandidate(intervals, 0.0, 1.0),
                "covered candidate must be penalized");
        require(!TahoeVocalActivity.significantForCandidate(
                        List.of(new TahoeVocalInterval(7.0, 8.0, 3)), 2.0, 3.0),
                "candidate before any significant interval must pass");
        require(TahoeVocalActivity.significantForCandidate(intervals, 7.0, 8.0),
                "strength 3 interval must count");
        require(!TahoeVocalActivity.significantForCandidate(
                        List.of(new TahoeVocalInterval(0.0, 8.0, 1)), 2.0, 3.0),
                "strength 1 must not count");
        require(TahoeVocalActivity.leading(intervals, 1.0), "leading interval before 1s");
        require(!TahoeVocalActivity.leading(intervals, -1.0), "no leading interval before 0s");
        System.out.println("PASS: multi-interval vocal activity changes candidate penalties");
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
