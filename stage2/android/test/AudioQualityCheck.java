package dev.amautomix.diagnostics;

import android.media.AudioFormat;

/** Format admission for hi-res/lossless outputs: only 16-bit PCM at
 * 8k-192k with mono/stereo enters the ported DSP engines. */
public final class AudioQualityCheck {
    private static void require(boolean condition, String label) {
        if (!condition) throw new AssertionError(label);
    }
    public static void main(String[] args) {
        int pcm16 = AudioFormat.ENCODING_PCM_16BIT;
        require(TahoeAudioQuality.dspSupported(pcm16, 44_100, 2), "44.1k stereo");
        require(TahoeAudioQuality.dspSupported(pcm16, 48_000, 2), "48k stereo");
        require(TahoeAudioQuality.dspSupported(pcm16, 96_000, 2), "96k stereo");
        require(TahoeAudioQuality.dspSupported(pcm16, 192_000, 2), "192k stereo");
        require(TahoeAudioQuality.dspSupported(pcm16, 44_100, 1), "mono");
        require(TahoeAudioQuality.dspSupported(pcm16, 48_000, 6), "5.1 surround");
        require(TahoeAudioQuality.dspSupported(pcm16, 48_000, 12), "7.1.4 Atmos 12ch");
        require(!TahoeAudioQuality.dspSupported(pcm16, 48_000, 13), "13 channels rejected");
        require(!TahoeAudioQuality.dspSupported(pcm16, 7_000, 2), "too low rate");
        require(!TahoeAudioQuality.dspSupported(pcm16, 384_000, 2), "too high rate");
        require(!TahoeAudioQuality.dspSupported(AudioFormat.ENCODING_PCM_24BIT_PACKED, 48_000, 2), "24-bit");
        require(!TahoeAudioQuality.dspSupported(AudioFormat.ENCODING_PCM_FLOAT, 48_000, 2), "float");
        require(!TahoeAudioQuality.dspSupported(AudioFormat.ENCODING_PCM_32BIT, 48_000, 2), "32-bit");
        require("offloaded-output".equals(
                TahoeAudioQuality.bypassReason(pcm16, 44_100, 2, true)), "offload bypass");
        require("encoding-pcm24".equals(
                TahoeAudioQuality.bypassReason(AudioFormat.ENCODING_PCM_24BIT_PACKED, 48_000, 2, false)),
                "24-bit reason");
        require("hi-res".equals(
                TahoeAudioQuality.qualityName(AudioFormat.ENCODING_PCM_24BIT_PACKED, 96_000)), "hi-res label");
        require("high-rate".equals(TahoeAudioQuality.qualityName(pcm16, 96_000)), "high-rate label");
        require("standard".equals(TahoeAudioQuality.qualityName(pcm16, 44_100)), "standard label");
        require(TahoeAudioQuality.bypassReason(pcm16, 96_000, 2, false) == null, "96k 16-bit admits DSP");
        // Filter admission is wider than shared mixing: float is processed.
        require(FilterAdmission.supported(pcm16, 96_000, 2), "filter pcm16 96k");
        require(FilterAdmission.supported(AudioFormat.ENCODING_PCM_FLOAT, 96_000, 2), "filter float 96k");
        require(FilterAdmission.supported(AudioFormat.ENCODING_PCM_FLOAT, 44_100, 2), "filter float 44.1k");
        require(FilterAdmission.supported(AudioFormat.ENCODING_PCM_FLOAT, 48_000, 6), "filter 5.1 surround");
        require(FilterAdmission.supported(AudioFormat.ENCODING_PCM_FLOAT, 48_000, 12), "filter 7.1.4 Atmos 12ch");
        require(!FilterAdmission.supported(AudioFormat.ENCODING_PCM_FLOAT, 48_000, 13), "filter 13ch rejected");
        require(!FilterAdmission.supported(AudioFormat.ENCODING_PCM_24BIT_PACKED, 96_000, 2), "filter 24-bit");
        require(!FilterAdmission.supported(AudioFormat.ENCODING_PCM_FLOAT, 384_000, 2), "filter too high");
        System.out.println("PASS: hi-res format admission (pcm16 only, rate/channel bounds, bypass reasons)");
    }
}
