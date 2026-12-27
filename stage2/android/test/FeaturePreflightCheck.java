package dev.amautomix.diagnostics;

/** Feature preflight: three independent switches, independent fallback reasons,
 *  and one locked output rate per queue. */
public final class FeaturePreflightCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }

    private static FeatureSwitches switches(boolean autoMix, boolean hq, boolean exclusive) {
        return new FeatureSwitches(autoMix, hq, exclusive, 0, 96_000, "auto");
    }

    private static final AudioFormatInfo PCM16_44 =
            AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 44_100, 2, false);
    private static final AudioFormatInfo PCM16_96 =
            AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 96_000, 2, false);
    private static final AudioFormatInfo FLOAT_96 =
            AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_FLOAT, 96_000, 2, false);

    public static void main(String[] args) {
        // 1. Everything off: no ownership, output still follows the system rate.
        var allOff = FeaturePreflight.evaluate(switches(false, false, false), PCM16_44, PCM16_44, 48_000);
        require(!allOff.ownsOutput(), "all off owns nothing");
        require("switch-off".equals(allOff.autoMixReason()), "automix switch reason");
        require("switch-off".equals(allOff.resampleReason()), "resample switch reason");
        require("switch-off".equals(allOff.exclusiveReason()), "exclusive switch reason");
        require(48_000 == allOff.ratePlan().outputRate(), "system rate");
        require(OutputRatePlan.SOURCE_SYSTEM.equals(allOff.ratePlan().source()), "system source");

        // 2. AutoMix only, same rate: allowed, resample stays off.
        var sameRate = FeaturePreflight.evaluate(switches(true, false, false), PCM16_44, PCM16_44, 48_000);
        require(sameRate.autoMix(), "same-rate automix");
        require(!sameRate.resample(), "resample switch off");
        require(!sameRate.exclusive(), "exclusive off");

        // 3. AutoMix only, mixed rates: only AutoMix falls back.
        var mixed = FeaturePreflight.evaluate(switches(true, false, false), PCM16_96, PCM16_44, 48_000);
        require(!mixed.autoMix(), "mixed-rate automix off");
        require("mixed-rate-without-resample".equals(mixed.autoMixReason()), "mixed-rate reason");
        require(48_000 == mixed.ratePlan().outputRate(), "mixed rate still system");

        // 4. AutoMix + resample: mixed rates become legal.
        var mixedHq = FeaturePreflight.evaluate(switches(true, true, false), PCM16_96, PCM16_44, 48_000);
        require(mixedHq.autoMix(), "resampled mixed-rate automix");
        require(mixedHq.resample(), "resample on");
        require(48_000 == mixedHq.ratePlan().outputRate(), "once to system rate");

        // 5. Exclusive requested but the DAC backend is not linked: only the
        // exclusive feature falls back, with an explicit reason.
        var exclusive = FeaturePreflight.evaluate(switches(false, false, true), FLOAT_96, PCM16_44, 0);
        require(!exclusive.exclusive(), "exclusive stub unavailable");
        require("exclusive-backend-not-linked".equals(exclusive.exclusiveReason()),
                "exclusive reason");
        require(!exclusive.resample(), "resample independent");
        require(!exclusive.autoMix(), "automix independent");

        // 6. Resample + exclusive request: resample still reaches the system rate.
        var hqExclusive = FeaturePreflight.evaluate(switches(true, true, true), PCM16_96, PCM16_44, 48_000);
        require(hqExclusive.autoMix() && hqExclusive.resample(), "automix and resample unaffected");
        require(!hqExclusive.exclusive(), "exclusive backend missing");
        require(48_000 == hqExclusive.ratePlan().outputRate(), "system rate after exclusive fallback");
        require(hqExclusive.ownsOutput(), "owns output");

        // 7. AutoMix + Exclusive forces HQ Resample ON, so mixed rates succeed.
        var exclusiveForcedHq = FeaturePreflight.evaluate(switches(true, false, true), PCM16_96, PCM16_44, 48_000);
        require(exclusiveForcedHq.resample(), "automix + exclusive forces hq resample");
        require(exclusiveForcedHq.autoMix(), "automix enabled via forced hq resample");
        require(!exclusiveForcedHq.exclusive(), "exclusive still unavailable");
        require(48_000 == exclusiveForcedHq.ratePlan().outputRate(), "system rate survives");

        // 8. Non-exclusive with unknown system rate: resample cannot lock.
        var unlocked = FeaturePreflight.evaluate(switches(true, true, false), PCM16_96, PCM16_44, 0);
        require(!unlocked.resample(), "unlocked resample off");
        require("output-rate-unlocked".equals(unlocked.resampleReason()), "unlocked reason");
        require(!unlocked.autoMix(), "mixed-rate automix follows resample");

        // 9. A configured exclusive rate is still reported as a rejected request
        // until the DAC backend links; the queue keeps the system rate.
        var custom = new FeatureSwitches(false, false, true, 0, 44_100, "auto");
        var customRate = FeaturePreflight.evaluate(custom, PCM16_44, PCM16_44, 48_000);
        require(!customRate.exclusive(), "custom exclusive still unlinked");
        require(48_000 == customRate.ratePlan().outputRate(), "custom exclusive keeps system rate");

        // 10. Shared blockers: offload, channels, unknown format, rate bounds.
        var offload = FeaturePreflight.evaluate(switches(true, true, true),
                AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 48_000, 2, true), PCM16_44, 48_000);
        require(!offload.autoMix() && !offload.resample() && !offload.exclusive(), "offload blocks all");
        require("offload-no-pcm".equals(offload.autoMixReason()), "offload reason");
        var surround = FeaturePreflight.evaluate(switches(true, true, true),
                AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 48_000, 12, false),
                AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 48_000, 12, false), 48_000);
        require(surround.autoMix(), "12ch Atmos allows automix");
        require(!surround.resample() && !surround.exclusive(), "12ch Atmos blocks resample/exclusive");
        require("channel-unsupported".equals(surround.resampleReason()), "surround resample reason");
        var tooManyCh = FeaturePreflight.evaluate(switches(true, true, true),
                AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 48_000, 13, false), PCM16_44, 48_000);
        require(!tooManyCh.autoMix(), "13ch blocks automix");
        require("channel-unsupported".equals(tooManyCh.autoMixReason()), "13ch reason");
        var unknown = FeaturePreflight.evaluate(switches(true, true, true),
                AudioFormatInfo.unknown(), PCM16_44, 48_000);
        require(!unknown.autoMix() && !unknown.resample() && !unknown.exclusive(), "unknown blocks all");
        require("format-unknown".equals(unknown.exclusiveReason()), "unknown reason");
        var highRate = FeaturePreflight.evaluate(switches(true, true, true),
                AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_16BIT, 384_000, 2, false), PCM16_44, 48_000);
        require(!highRate.autoMix(), "high rate blocked");
        require("sample-rate-unsupported".equals(highRate.autoMixReason()), "rate reason");

        // 11. 24-bit and float are accepted inputs for resampling.
        var hires = FeaturePreflight.evaluate(switches(true, true, false), FLOAT_96,
                AudioFormatInfo.of(AudioFormatInfo.ENCODING_PCM_24BIT_PACKED, 192_000, 2, false), 48_000);
        require(hires.autoMix() && hires.resample(), "float + 24-bit admitted");
        require(48_000 == hires.ratePlan().outputRate(), "hires to system rate");

        // 12. AutoMixGate mirrors the preflight automix decision exactly.
        require(!AutoMixGate.open(switches(false, true, false)), "gate switch off");
        require(AutoMixGate.open(switches(true, true, false), PCM16_96, PCM16_44, true), "gate mixed ok");
        require(!AutoMixGate.open(switches(true, true, false), PCM16_96, PCM16_44, false), "gate mixed blocked");
        require("mixed-rate-without-resample".equals(AutoMixGate.reason(switches(true, true, false),
                PCM16_96, PCM16_44, false)), "gate reason");

        // 13. Execution-layer guard: Exclusive without HQ Resample + different rates skips transition.
        require(AutoMixGate.shouldSkipExecutionForExclusiveRateMismatch(true, false, 44_100, 96_000),
                "exclusive no-hq mixed rate must skip transition");
        require(!AutoMixGate.shouldSkipExecutionForExclusiveRateMismatch(true, false, 48_000, 48_000),
                "exclusive no-hq same rate must not skip");
        require(!AutoMixGate.shouldSkipExecutionForExclusiveRateMismatch(true, true, 44_100, 96_000),
                "exclusive with hq must not skip");
        require(!AutoMixGate.shouldSkipExecutionForExclusiveRateMismatch(false, false, 44_100, 96_000),
                "non-exclusive must not skip via exclusive guard");

        // 14. HQ Resampler target rate resolution & exclusive native-rate passthrough.
        var autoNonEx = new FeatureSwitches(false, true, false, 0, 96_000, "auto");
        require(48_000 == autoNonEx.resolveHqTargetRate(48_000), "auto non-exclusive follows system rate");
        var autoExHq = new FeatureSwitches(false, true, true, 0, 96_000, "auto");
        require(96_000 == autoExHq.resolveHqTargetRate(48_000), "auto exclusive+hq defaults to 96kHz");
        var explicitHq = new FeatureSwitches(false, true, false, 88_200, 96_000, "auto");
        require(88_200 == explicitHq.resolveHqTargetRate(48_000), "explicit hq target rate wins");
        var exNoHqPlan = OutputRatePlan.forQueue(switches(false, false, true), true, PCM16_44, PCM16_96, 48_000);
        require(44_100 == exNoHqPlan.outputRate(), "exclusive without hq follows track native rate");
        var exHqPlan = OutputRatePlan.forQueue(autoExHq, true, PCM16_44, PCM16_96, 48_000);
        require(96_000 == exHqPlan.outputRate(), "exclusive with hq auto locks to 96kHz");

        System.out.println("PASS: feature preflight switches, independent fallbacks and locked output rate");
    }
}
