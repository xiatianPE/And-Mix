package dev.amautomix.diagnostics;

/** Analyzer input boundary: mandatory flex/duration, optional extra inputs. */
public final class AutoMixAnalyzerCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        require(AutoMixAnalyzer.ready(new AutoMixAnalyzer.Inputs(true, true, 180_000L, 200_000L)),
                "full inputs ready");
        require("lead-flex-missing".equals(AutoMixAnalyzer.missing(
                new AutoMixAnalyzer.Inputs(false, true, 180_000L, 200_000L))), "lead flex");
        require("follow-flex-missing".equals(AutoMixAnalyzer.missing(
                new AutoMixAnalyzer.Inputs(true, false, 180_000L, 200_000L))), "follow flex");
        require("lead-duration-missing".equals(AutoMixAnalyzer.missing(
                new AutoMixAnalyzer.Inputs(true, true, null, 200_000L))), "lead duration");
        require("follow-duration-missing".equals(AutoMixAnalyzer.missing(
                new AutoMixAnalyzer.Inputs(true, true, 180_000L, null))), "follow duration");
        require("duration-nonpositive".equals(AutoMixAnalyzer.missing(
                new AutoMixAnalyzer.Inputs(true, true, 0L, 200_000L))), "zero duration");
        require("no-inputs".equals(AutoMixAnalyzer.missing(null)), "null inputs");
        System.out.println("PASS: automix analyzer input boundary and skip reasons");
    }
}
