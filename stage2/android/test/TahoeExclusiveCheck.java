package dev.amautomix.diagnostics;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Host unit test for Phase 2 Exclusive Output building blocks:
 *  - Salt Player-style safe volume (safe initial cap, perceptual taper, smooth
 *    ramp without clicks, and 100% bit-perfect zero-modification bypass)
 *  - Exclusive PCM packing (16/24/32-bit int & float32) and dual-lane AutoMix
 *    float32 mixing with soft-clip protection. */
public final class TahoeExclusiveCheck {
    private static void require(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    public static void main(String[] args) {
        verifySafeVolumeDefaults();
        verifyPerceptualCurveAndBitPerfectBypass();
        verifySmoothVolumeRamp();
        verifyMixerDualLaneAndPacking();
        verifySecondaryDynamicAlignment();
        verifyDacVolumeAndModeStore();
        verifyUac2DescriptorParser();
        verifyUac1DescriptorParser();
        System.out.println("PASS: Exclusive safe volume, dual-lane mixer, and UAC2/UAC1 descriptor parser");
    }

    private static void verifySafeVolumeDefaults() {
        var vol = new TahoeExclusiveVolume();
        require(vol.targetRatio() < 0.5f, "default safe ratio must not blast full scale");
        require(vol.targetGain() < 0.15f, "default safe gain must be gentle (< -16 dB)");
        require(!vol.isBitPerfectUnity(), "default safe volume must not be unity");

        vol.snapToSystemVolume(0, 0); // invalid max -> safe fallback
        require(vol.currentGain() < 0.15f, "invalid max volume must fall back to safe gain");

        vol.snapToSystemVolume(0, 15);
        require(vol.currentGain() == 0.0f, "zero system volume must mute");
    }

    private static void verifyPerceptualCurveAndBitPerfectBypass() {
        require(TahoeExclusiveVolume.ratioToGain(0.0f) == 0.0f, "0 -> 0");
        require(TahoeExclusiveVolume.ratioToGain(1.0f) == 1.0f, "1 -> 1");
        float mid = TahoeExclusiveVolume.ratioToGain(0.5f);
        require(mid > 0.10f && mid < 0.25f, "50% perceptual curve should be ~-15 dB, got " + mid);

        var vol = new TahoeExclusiveVolume();
        vol.snapToSystemVolume(15, 15);
        require(vol.isBitPerfectUnity(), "100% snapped volume must enable bit-perfect bypass");
        require(TahoeExclusiveMixer.canBypassBitPerfect(
                TahoeExclusiveMixer.ENC_PCM_24BIT_PACKED,
                TahoeExclusiveMixer.ENC_PCM_24BIT_PACKED,
                1.0f, false, vol), "matching encoding at 100% volume must allow verbatim bypass");
        require(!TahoeExclusiveMixer.canBypassBitPerfect(
                TahoeExclusiveMixer.ENC_PCM_24BIT_PACKED,
                TahoeExclusiveMixer.ENC_PCM_24BIT_PACKED,
                1.0f, true, vol), "secondary AutoMix lane must disable verbatim bypass");

        float[] pcm = {0.123456f, -0.654321f, 0.5f, -0.5f};
        float[] copy = pcm.clone();
        boolean modified = vol.applyInPlace(pcm, 2, 2, 48_000);
        require(!modified, "unity volume must not modify samples");
        for (int i = 0; i < pcm.length; i++) {
            require(pcm[i] == copy[i], "unity bypass must keep samples bit-identical");
        }
    }

    private static void verifySmoothVolumeRamp() {
        var vol = new TahoeExclusiveVolume();
        vol.snapToSystemVolume(0, 15);
        vol.setSystemVolume(15, 15); // jump 0 -> 100%
        int frames = 1024;
        float[] pcm = new float[frames * 2];
        for (int i = 0; i < pcm.length; i++) pcm[i] = 1.0f;
        boolean modified = vol.applyInPlace(pcm, frames, 2, 48_000);
        require(modified, "ramp must modify samples");
        float maxStep = 0.0f;
        for (int f = 1; f < frames; f++) {
            float step = Math.abs(pcm[f * 2] - pcm[(f - 1) * 2]);
            if (step > maxStep) maxStep = step;
        }
        require(maxStep < 0.01f, "volume ramp must be click-free, maxStep=" + maxStep);
        require(vol.isBitPerfectUnity(), "after 1024 frames (>10ms), ramp must settle at unity");
    }

    private static void verifyMixerDualLaneAndPacking() {
        var mixer = new TahoeExclusiveMixer();
        var vol = new TahoeExclusiveVolume();
        vol.snapToSystemVolume(15, 15);

        int frames = 64;
        int channels = 2;
        float[] primary = new float[frames * channels];
        float[] secondary = new float[frames * channels];
        for (int i = 0; i < primary.length; i++) {
            primary[i] = 0.6f;
            secondary[i] = 0.8f;
        }
        mixer.pushSecondary(secondary, secondary.length, 0.5f); // 0.4
        mixer.mixPrimaryInPlace(primary, frames, channels, 48_000, 1.0f, vol);
        // 0.6 + 0.4 = 1.0 -> pure macOS 25G83 / CoreAudio linear float32 summation
        for (float s : primary) {
            require(Math.abs(s - 1.0f) < 1e-5f, "linear float32 sum must equal 1.0, got " + s);
        }
        require(mixer.secondaryBufferedSamples() == 0, "secondary ring should be drained");

        // Verify 24-bit packed LE round-trip precision
        float[] orig = {0.5f, -0.5f, 0.25f, -0.75f};
        ByteBuffer packed = ByteBuffer.allocateDirect(orig.length * 3).order(ByteOrder.LITTLE_ENDIAN);
        int written = mixer.encodeFloatToBytes(orig, orig.length,
                TahoeExclusiveMixer.ENC_PCM_24BIT_PACKED, packed, false);
        require(written == orig.length * 3, "24-bit packed byte count");
        float[] decoded = new float[orig.length];
        int count = TahoeExclusiveMixer.decodeBytesToFloat(packed, 0, written,
                TahoeExclusiveMixer.ENC_PCM_24BIT_PACKED, decoded);
        require(count == orig.length, "decoded count");
        for (int i = 0; i < orig.length; i++) {
            require(Math.abs(orig[i] - decoded[i]) < 1e-5f, "24-bit round-trip error at " + i);
        }
    }

    private static void verifyUac2DescriptorParser() {
        // Synthetic UAC2 USB DAC descriptor (modeled after CS43131/ESS USB-C dongles):
        // AC interface 0, Clock Source ID=41 (writable), USB Streaming Input Terminal ID=1 -> clock 41,
        // AS interface 1: alt 0 (zero-bw), alt 1 (24-bit/3-byte, EP 0x01 async + FB 0x81),
        // alt 2 (32-bit/4-byte, EP 0x01 async + FB 0x81).
        byte[] raw = {
                // Config descriptor (9 bytes)
                9, 0x02, 0x70, 0x00, 2, 1, 0, (byte) 0x80, 50,
                // AC Interface 0, alt 0, class=1, sub=1, proto=0x20 (UAC2)
                9, 0x04, 0, 0, 0, 1, 1, 0x20, 0,
                // AC HEADER (UAC2, bcdADC=0x0200)
                9, 0x24, 0x01, 0x00, 0x02, 0x01, 0x20, 0x00, 0x00,
                // UAC2 CLOCK_SOURCE: id=41, attr=0x01, bmControls=0x03 (RW freq)
                8, 0x24, 0x0A, 41, 0x01, 0x03, 0x00, 0x00,
                // UAC2 INPUT_TERMINAL: id=1, type=0x0101 (USB Streaming), assoc=0, clock=41
                17, 0x24, 0x02, 1, 0x01, 0x01, 0, 41, 2, 0x03, 0x00, 0x00, 0x00, 0, 0, 0, 0,
                // AS Interface 1, alt 0 (zero-bandwidth)
                9, 0x04, 1, 0, 0, 1, 2, 0x20, 0,
                // AS Interface 1, alt 1 (24-bit / 3-byte)
                9, 0x04, 1, 1, 2, 1, 2, 0x20, 0,
                // UAC2 AS_GENERAL: termLink=1, bmControls=0, formatType=1, bmFormats=1 (PCM), ch=2
                16, 0x24, 0x01, 1, 0, 1, 1, 0, 0, 0, 2, 3, 0, 0, 0, 0,
                // UAC2 FORMAT_TYPE: type=1, subslot=3, bitRes=24
                6, 0x24, 0x02, 1, 3, 24,
                // ISO OUT EP 0x01, async (0x05), maxPkt=288 (0x0120), interval=1
                7, 0x05, 0x01, 0x05, 0x20, 0x01, 1,
                // ISO IN Feedback EP 0x81, explicit feedback (0x11), maxPkt=4, interval=4
                7, 0x05, (byte) 0x81, 0x11, 0x04, 0x00, 4,
                // AS Interface 1, alt 2 (32-bit / 4-byte)
                9, 0x04, 1, 2, 2, 1, 2, 0x20, 0,
                16, 0x24, 0x01, 1, 0, 1, 1, 0, 0, 0, 2, 3, 0, 0, 0, 0,
                6, 0x24, 0x02, 1, 4, 32,
                7, 0x05, 0x01, 0x05, (byte) 0x80, 0x01, 1,
                7, 0x05, (byte) 0x81, 0x11, 0x04, 0x00, 4,
        };
        TahoeUacDescriptor.UacConfig cfg = TahoeUacDescriptor.parse(raw);
        require(cfg != null, "UAC2 config must parse");
        require(cfg.isUac2, "must detect UAC2");
        require(cfg.acInterfaceNumber == 0, "AC interface should be 0");
        require(cfg.defaultClockId == 41, "clock ID should be 41");
        require(cfg.playbackAlts.size() == 2, "should find 2 playback alts, got " + cfg.playbackAlts.size());

        TahoeUacDescriptor.StreamAlt alt32 = cfg.selectBestAlt(2, 96_000, TahoeExclusiveMixer.ENC_PCM_FLOAT, "auto");
        require(alt32 != null && alt32.altSetting == 2 && alt32.subslotSize == 4 && alt32.outEndpoint == 0x01
                && alt32.feedbackEndpoint == 0x81 && alt32.clockId == 41, "auto float32 should pick 32-bit alt 2");

        TahoeUacDescriptor.StreamAlt alt24 = cfg.selectBestAlt(2, 96_000, TahoeExclusiveMixer.ENC_PCM_FLOAT, "24");
        require(alt24 != null && alt24.altSetting == 1 && alt24.subslotSize == 3 && alt24.bitResolution == 24,
                "pref 24 should pick 24-bit alt 1");
    }

    private static void verifyUac1DescriptorParser() {
        byte[] raw = {
                9, 0x04, 0, 0, 0, 1, 1, 0x00, 0,
                9, 0x24, 0x01, 0x00, 0x01, 0x09, 0x00, 1, 1,
                9, 0x04, 1, 1, 1, 1, 2, 0x00, 0,
                7, 0x24, 0x01, 1, 1, 0x01, 0x00,
                // UAC1 FORMAT_TYPE I: 2ch, 2B/16bit, 2 discrete rates: 44100 (0x00AC44), 48000 (0x00BB80)
                14, 0x24, 0x02, 1, 2, 2, 16, 2,
                0x44, (byte) 0xAC, 0x00,
                (byte) 0x80, (byte) 0xBB, 0x00,
                7, 0x05, 0x02, 0x09, (byte) 0xC8, 0x00, 1,
        };
        TahoeUacDescriptor.UacConfig cfg = TahoeUacDescriptor.parse(raw);
        require(cfg != null && !cfg.isUac2, "UAC1 config must parse");
        TahoeUacDescriptor.StreamAlt alt48 = cfg.selectBestAlt(2, 48_000, TahoeExclusiveMixer.ENC_PCM_16BIT, "auto");
        require(alt48 != null && alt48.outEndpoint == 0x02 && alt48.subslotSize == 2, "UAC1 48k should match");
        require(cfg.selectBestAlt(2, 96_000, TahoeExclusiveMixer.ENC_PCM_16BIT, "auto") == null,
                "UAC1 discrete 44.1/48k must reject 96k");
    }

    private static void verifySecondaryDynamicAlignment() {
        // Reproduces Skydive -> Harumeku (48 kHz, preroll = 1167 frames, primary advances
        // while secondary drops across multiple blocks before pushing into mixer).
        long leadStart = 1_388_992L;
        int preroll = 1_167;
        int rate = 48_000;
        long primaryWritten = 1_410_243L;
        long dropped = 0L;

        // Block 1 (512 frames): drop entire block, do not lock yet
        long rem1 = TahoeExclusiveMixer.computeSecondaryAlignDelta(
                primaryWritten, leadStart, preroll, dropped, rate);
        require(rem1 == (1_410_243L - leadStart) + preroll, "block 1 delta must include preroll");
        dropped += 512;

        // Primary advances by +3380 frames (~70.4 ms) while blocks 2..7 are dropped
        primaryWritten += 3_380L;
        for (int b = 0; b < 7; b++) {
            long rem = TahoeExclusiveMixer.computeSecondaryAlignDelta(
                    primaryWritten, leadStart, preroll, dropped, rate);
            require(rem >= 3_584L, "blocks 2..8 should still drop, b=" + b + " rem=" + rem);
            dropped += 3_584L;
        }
        // Final partial block: remaining < 3584 -> drop exact remainder and lock
        long remFinal = TahoeExclusiveMixer.computeSecondaryAlignDelta(
                primaryWritten, leadStart, preroll, dropped, rate);
        require(remFinal > 0 && remFinal < 3_584L, "final partial drop expected, got " + remFinal);
        dropped += remFinal;

        // First kept secondary frame index = dropped; its transition offset = dropped - preroll.
        // Must equal primaryWritten - leadStart to the EXACT sample (0-frame error).
        long secTransitionFrame = dropped - preroll;
        long primTransitionFrame = primaryWritten - leadStart;
        require(secTransitionFrame == primTransitionFrame,
                "exclusive alignment must have 0-sample error: sec=" + secTransitionFrame
                        + " prim=" + primTransitionFrame);

        // Negative delta (secondary arrives before leadStart) -> silence pad
        long pad = TahoeExclusiveMixer.computeSecondaryAlignDelta(
                leadStart - 500L, leadStart, 0, 0L, rate);
        require(pad == -500L, "early secondary must request 500 frames silence pad, got " + pad);
    }

    private static void verifyDacVolumeAndModeStore() {
        try {
            java.io.File tmp = java.io.File.createTempFile("am_dac_store_", ".txt");
            tmp.deleteOnExit();
            // Seed legacy single-value format to test backward compatibility
            java.nio.file.Files.writeString(tmp.toPath(), "2fc6:f0e3=75\n");

            DacVolumeStore s1 = new DacVolumeStore(tmp);
            require(s1.getOrInitPercent("2fc6:f0e3") == 75, "legacy percent must be preserved");
            require(s1.getSavedMode("2fc6:f0e3") == null, "legacy entry has no saved mode yet");
            require("hardware".equals(s1.getOrInitMode("2fc6:f0e3", true)), "hw-capable legacy DAC defaults to hardware");

            // Brand new DAC without hardware volume -> 60% + digital
            require(s1.getOrInitPercent("1234:5678") == 60, "unseen DAC must default to 60%");
            require("digital".equals(s1.getOrInitMode("1234:5678", false)), "hw-unsupported DAC must default to digital");

            // Explicit per-DAC mode + volume changes
            s1.setPercent("1234:5678", 42);
            s1.setMode("1234:5678", "fixed0db");
            s1.setMode("2fc6:f0e3", "hardware");

            // Reload from disk (simulating app restart / reboot)
            DacVolumeStore s2 = new DacVolumeStore(tmp);
            require(s2.getOrInitPercent("2fc6:f0e3") == 75, "reloaded DAC A percent");
            require("hardware".equals(s2.getSavedMode("2fc6:f0e3")), "reloaded DAC A mode");
            require(s2.getOrInitPercent("1234:5678") == 42, "reloaded DAC B percent");
            require("fixed0db".equals(s2.getSavedMode("1234:5678")), "reloaded DAC B mode");

            // Saved hardware mode must auto-fallback to digital if DAC is probed unsupported
            require("digital".equals(s2.getOrInitMode("2fc6:f0e3", false)),
                    "hardware mode must downgrade to digital when hwVolSupported=false");
        } catch (java.io.IOException e) {
            throw new AssertionError("temp file error", e);
        }
    }
}
