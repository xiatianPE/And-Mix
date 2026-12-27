package dev.amautomix.diagnostics;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Host unit test for libam_hq_resample (SoXR + Kaiser-Windowed Sinc),
 *  16/24/32-bit ByteBuffer JNI path, click-free hot engine switch, and the
 *  AutoMix + Exclusive => HQ Resample forced-ON constraint. */
public final class TahoeResamplerCheck {
    public static void main(String[] args) {
        if (args.length < 1) {
            throw new IllegalArgumentException("Expected path to am_hq_resample.dll");
        }
        if (!TahoeResampler.loadNativePath(args[0])) {
            throw new AssertionError("Failed to load HQ resampler DLL: " + TahoeResampler.loadError());
        }

        verifyThreeSwitchConstraint();
        verifyTailEncodingSafety();
        verifySineResample(TahoeResampler.ENGINE_SOXR, 44_100, 48_000);
        verifySineResample(TahoeResampler.ENGINE_SOXR, 44_100, 96_000);
        verifySineResample(TahoeResampler.ENGINE_KAISER_SINC, 44_100, 48_000);
        verifySineResample(TahoeResampler.ENGINE_KAISER_SINC, 44_100, 96_000);
        verifyHiResBytePath(TahoeResampler.ENGINE_SOXR, TahoeResampler.EXO_PCM_24BIT, TahoeResampler.EXO_PCM_24BIT);
        verifyHiResBytePath(TahoeResampler.ENGINE_KAISER_SINC, TahoeResampler.EXO_PCM_32BIT, TahoeResampler.ENC_PCM_16BIT);
        verifySameRateFormatConvert(TahoeResampler.ENGINE_SOXR, TahoeResampler.ENC_PCM_16BIT, TahoeResampler.ENC_PCM_FLOAT);
        verifySameRateFormatConvert(TahoeResampler.ENGINE_KAISER_SINC, TahoeResampler.ENC_PCM_FLOAT, TahoeResampler.ENC_PCM_16BIT);
        verifyHotEngineSwitch();

        System.out.println("PASS: HQ resampler SoXR + Kaiser-Sinc, 16/24/32-bit PCM, hot engine switch and 3-switch constraint");
    }

    private static void verifyThreeSwitchConstraint() {
        var forced = new FeatureSwitches(true, false, true, 0, 96_000, "auto");
        if (!forced.hqResample()) {
            throw new AssertionError("AutoMix + Exclusive must force hqResample=true");
        }
        var free1 = new FeatureSwitches(true, false, false, 0, 96_000, "auto");
        if (free1.hqResample()) {
            throw new AssertionError("AutoMix alone must allow hqResample=false");
        }
        var free2 = new FeatureSwitches(false, false, true, 0, 96_000, "auto");
        if (free2.hqResample()) {
            throw new AssertionError("Exclusive alone must allow hqResample=false");
        }
    }

    private static void verifyTailEncodingSafety() {
        int[] inputs = {
                TahoeResampler.ENC_PCM_16BIT,
                TahoeResampler.ENC_PCM_FLOAT,
                TahoeResampler.EXO_PCM_24BIT,
                TahoeResampler.EXO_PCM_32BIT
        };
        String[] bits = {null, "auto", "16", "24", "32", "float"};
        for (int inEnc : inputs) {
            for (String b : bits) {
                int outEnc = TahoeResampler.resolveSystemTailEncoding(inEnc, b);
                if (outEnc == TahoeResampler.EXO_PCM_24BIT || outEnc == TahoeResampler.EXO_PCM_32BIT) {
                    throw new AssertionError("System tail encoding leaked ExoPlayer-internal constant: in="
                            + inEnc + " bits=" + b + " out=" + outEnc);
                }
            }
        }
        if (TahoeResampler.resolveSystemTailEncoding(TahoeResampler.ENC_PCM_FLOAT, "24")
                != TahoeResampler.ENC_PCM_FLOAT) {
            throw new AssertionError("24-bit on system AudioTrack must map to ENC_PCM_FLOAT");
        }
        if (TahoeResampler.resolveSystemTailEncoding(TahoeResampler.ENC_PCM_FLOAT, "16")
                != TahoeResampler.ENC_PCM_16BIT) {
            throw new AssertionError("16-bit on system AudioTrack must map to ENC_PCM_16BIT");
        }
        // Regression (.292): PCM_16BIT enters ExoPlayer's toIntPcmAvailableAudioProcessors
        // BEFORE SonicAudioProcessor, which rejects ENC_PCM_FLOAT with UnhandledAudioFormatException.
        for (String b : bits) {
            if (TahoeResampler.resolveSystemTailEncoding(TahoeResampler.ENC_PCM_16BIT, b)
                    != TahoeResampler.ENC_PCM_16BIT) {
                throw new AssertionError("PCM_16BIT input must stay ENC_PCM_16BIT on system chain for bits=" + b);
            }
        }
    }

    private static void verifySameRateFormatConvert(int engine, int inEnc, int outEnc) {
        int rate = 48_000;
        int channels = 2;
        int frames = 1024;
        int inBytes = TahoeResampler.bytesPerSample(inEnc);
        int outBytes = TahoeResampler.bytesPerSample(outEnc);
        ByteBuffer inBuf = ByteBuffer.allocateDirect(frames * channels * inBytes).order(ByteOrder.nativeOrder());
        for (int f = 0; f < frames; f++) {
            float s = (float) (0.5 * Math.sin(2.0 * Math.PI * 1000.0 * f / rate));
            for (int c = 0; c < channels; c++) {
                if (inEnc == TahoeResampler.ENC_PCM_16BIT) inBuf.putShort((short) Math.round(s * 32767f));
                else inBuf.putFloat(s);
            }
        }
        inBuf.flip();
        try (var resampler = new TahoeResampler(engine, rate, rate, channels, TahoeResampler.QUALITY_VHQ)) {
            int maxOut = resampler.maxOutputFrames(frames);
            ByteBuffer outBuf = ByteBuffer.allocateDirect(maxOut * channels * outBytes).order(ByteOrder.nativeOrder());
            int total = 0;
            for (int i = 0; i < 4; i++) {
                inBuf.rewind();
                outBuf.clear();
                int produced = resampler.processBytes(inBuf, frames, inEnc, outBuf, outEnc);
                if (produced < 0) throw new AssertionError("Same-rate format conversion failed");
                total += produced;
            }
            if (total < frames * 3) {
                throw new AssertionError("Same-rate format conversion produced too few frames: " + total);
            }
        }
    }

    private static void verifySineResample(int engine, int inRate, int outRate) {
        int channels = 2;
        int blockFrames = 1024;
        int blocks = 12;
        double freq = 1000.0;
        double amp = 0.5;
        long totalOut = 0;
        double steadySumSq = 0.0;
        long steadyCount = 0;

        try (var resampler = new TahoeResampler(engine, inRate, outRate, channels, TahoeResampler.QUALITY_VHQ)) {
            float[] in = new float[blockFrames * channels];
            float[] out = new float[resampler.maxOutputFrames(blockFrames) * channels];
            long phase = 0;
            for (int b = 0; b < blocks; b++) {
                for (int f = 0; f < blockFrames; f++) {
                    float s = (float) (amp * Math.sin(2.0 * Math.PI * freq * (phase + f) / inRate));
                    in[f * 2] = s;
                    in[f * 2 + 1] = -s;
                }
                phase += blockFrames;
                int produced = resampler.processFloat(in, blockFrames, out, out.length / channels);
                if (produced < 0) throw new AssertionError("Negative output from " + TahoeResampler.engineName(engine));
                totalOut += produced;
                // Measure RMS in steady state (skip first 2 blocks of filter warmup)
                if (b >= 3) {
                    for (int f = 0; f < produced; f++) {
                        float l = out[f * 2];
                        float r = out[f * 2 + 1];
                        if (!Float.isFinite(l) || !Float.isFinite(r)) {
                            throw new AssertionError("Non-finite sample from " + TahoeResampler.engineName(engine));
                        }
                        steadySumSq += (double) l * l;
                        steadyCount++;
                    }
                }
            }
            // Drain remaining linear-phase filter lookahead at end-of-stream (SoXR VHQ).
            int drained = resampler.processFloat(null, 0, out, out.length / channels);
            if (drained > 0) totalOut += drained;
        }
        double expectedTotal = (double) (blockFrames * blocks) * outRate / inRate;
        if (Math.abs(totalOut - expectedTotal) > 128) {
            throw new AssertionError("Unexpected output frame count for " + TahoeResampler.engineName(engine)
                    + " " + inRate + "->" + outRate + ": got " + totalOut + " expected ~" + expectedTotal);
        }
        double rms = Math.sqrt(steadySumSq / Math.max(1, steadyCount));
        double expectedRms = amp / Math.sqrt(2.0);
        if (Math.abs(rms - expectedRms) > 0.01) {
            throw new AssertionError("Passband gain error for " + TahoeResampler.engineName(engine)
                    + " " + inRate + "->" + outRate + ": rms=" + rms + " expected=" + expectedRms);
        }
    }

    private static void verifyHiResBytePath(int engine, int inEnc, int outEnc) {
        int inRate = 44_100;
        int outRate = 96_000;
        int channels = 2;
        int frames = 1024;
        int inBytes = TahoeResampler.bytesPerSample(TahoeResampler.normalizeEncoding(inEnc));
        int outBytes = TahoeResampler.bytesPerSample(TahoeResampler.normalizeEncoding(outEnc));

        ByteBuffer inBuf = ByteBuffer.allocateDirect(frames * channels * inBytes).order(ByteOrder.nativeOrder());
        for (int f = 0; f < frames; f++) {
            double v = 0.4 * Math.sin(2.0 * Math.PI * 1000.0 * f / inRate);
            for (int c = 0; c < channels; c++) {
                if (inBytes == 3) {
                    int s = (int) Math.round(v * 8388607.0);
                    inBuf.put((byte) s).put((byte) (s >> 8)).put((byte) (s >> 16));
                } else if (inBytes == 4) {
                    inBuf.putInt((int) Math.round(v * 2147483647.0));
                }
            }
        }
        inBuf.flip();

        try (var resampler = new TahoeResampler(engine, inRate, outRate, channels, TahoeResampler.QUALITY_VHQ)) {
            int maxOut = resampler.maxOutputFrames(frames);
            ByteBuffer outBuf = ByteBuffer.allocateDirect(maxOut * channels * outBytes).order(ByteOrder.nativeOrder());
            int total = 0;
            for (int i = 0; i < 4; i++) {
                inBuf.rewind();
                outBuf.clear();
                int produced = resampler.processBytes(inBuf, frames, inEnc, outBuf, outEnc);
                if (produced < 0) throw new AssertionError("ByteBuffer process failed");
                total += produced;
            }
            if (total < frames * 4) {
                throw new AssertionError("Expected upsampled output frames, got " + total);
            }
        }
    }

    private static void verifyHotEngineSwitch() {
        int inRate = 44_100;
        int outRate = 48_000;
        int channels = 2;
        int blockFrames = 1024;
        float[] in = new float[blockFrames * channels];
        long phase = 0;
        float prev = 0f;
        float maxStep = 0f;

        try (var resampler = new TahoeResampler(TahoeResampler.ENGINE_SOXR, inRate, outRate, channels, TahoeResampler.QUALITY_VHQ)) {
            float[] out = new float[resampler.maxOutputFrames(blockFrames) * channels];
            for (int b = 0; b < 10; b++) {
                if (b == 4) resampler.requestEngineSwitch(TahoeResampler.ENGINE_KAISER_SINC);
                if (b == 7) resampler.requestEngineSwitch(TahoeResampler.ENGINE_SOXR);
                for (int f = 0; f < blockFrames; f++) {
                    float s = (float) (0.5 * Math.sin(2.0 * Math.PI * 440.0 * (phase + f) / inRate));
                    in[f * 2] = s;
                    in[f * 2 + 1] = s;
                }
                phase += blockFrames;
                int produced = resampler.processFloat(in, blockFrames, out, out.length / channels);
                if (produced <= 0 && b >= 2) {
                    throw new AssertionError("Hot switch produced 0 frames on block " + b);
                }
                if (b >= 2) {
                    for (int f = 0; f < produced; f++) {
                        float sample = out[f * 2];
                        if (!Float.isFinite(sample)) throw new AssertionError("NaN during hot switch");
                        if (b >= 3 && f > 0) {
                            float step = Math.abs(sample - prev);
                            if (step > maxStep) maxStep = step;
                        }
                        prev = sample;
                    }
                }
            }
            if (resampler.engine() != TahoeResampler.ENGINE_SOXR) {
                throw new AssertionError("Expected final engine SOXR after switch back");
            }
        }
        if (maxStep > 0.25f) {
            throw new AssertionError("Click/spike detected during hot engine switch: maxStep=" + maxStep);
        }
    }
}
