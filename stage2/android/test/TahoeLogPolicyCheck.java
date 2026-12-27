package dev.amautomix.diagnostics;

/** File-log sampling: critical lines pass, per-buffer lines are bounded. */
public final class TahoeLogPolicyCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    public static void main(String[] args) {
        TahoeLogPolicy.resetForTest();
        require(TahoeLogPolicy.allow("tNs=1 tahoe-predecode-intake sink=1", 0), "first intake");
        require(!TahoeLogPolicy.allow("tNs=2 tahoe-predecode-intake sink=1", 500), "sampled intake");
        require(TahoeLogPolicy.allow("tNs=3 tahoe-predecode-intake sink=1", 2000), "interval intake");

        require(TahoeLogPolicy.allow("tNs=4 tahoe-plan request=1 state=frozen", 0), "plan first");
        require(TahoeLogPolicy.allow("tNs=5 tahoe-plan request=1 state=frozen", 1), "plan always");
        require(!TahoeLogPolicy.allow("tNs=6 tahoe-replay-input data=00", 0), "hex payload dropped");

        TahoeLogPolicy.resetForTest();
        String rate = "tNs=7 tahoe-module-pitch-rate serial=1 first=1.0 last=1.0 min=1.0 max=1.0 changes=0 stretchedIn=0 stretchedOut=0";
        require(TahoeLogPolicy.allow(rate, 0), "pitch first");
        require(!TahoeLogPolicy.allow(rate, 500), "unchanged pitch sampled");
        String changed = "tNs=8 tahoe-module-pitch-rate serial=1 first=1.0 last=1.1 min=1.0 max=1.1 changes=5 stretchedIn=10 stretchedOut=9";
        require(TahoeLogPolicy.allow(changed, 600), "pitch change-only");

        TahoeLogPolicy.resetForTest();
        TahoeLogPolicy.allow("tNs=9 tahoe-predecode-intake sink=1", 0);
        TahoeLogPolicy.allow("tNs=10 tahoe-predecode-intake sink=1", 1);
        String summary = TahoeLogPolicy.summary(30_000);
        require(summary != null && summary.contains("tahoe-predecode-intake"),
                "suppressed summary");

        System.out.println("PASS: log policy keeps critical lines, samples runtime telemetry and drops hex payload");
    }
}
