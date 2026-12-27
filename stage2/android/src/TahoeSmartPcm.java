package dev.amautomix.diagnostics;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Native Smart outgoing effect for one continuous stereo PCM stream. */
final class TahoeSmartPcm {
    private final boolean dryOutgoing;
    private final int channels;
    private final int[][] channelGroups;
    private final TahoeSmartPcm[] groupEffects;
    private ByteBuffer groupBuf;
    private final ByteBuffer state;
    private final ByteBuffer storage;
    private final long startFrame;
    private final long endFrame;
    private final long tailEndFrame;
    private long nextEffectFrame = -1;
    private boolean tailEntered;
    private boolean tailFinished;

    /** Unit-rate unstructured timing only; does not describe the effect window. */
    static native double unstructuredPlaybackSeconds(double outgoingStart, double outgoingEnd,
                                                       double incomingStart, double incomingEnd);

    /** Explicit schedule query. Origins contain song/stretched/transition for each lane;
     * nullable ramps contain startRate/endRate/songStart/songEnd. Returns five synchronized
     * times, or null for invalid input. Call during planning, outside the PCM render loop. */
    static native double[] synchronizedPlaybackTimes(double[] origins, double[] outgoingRamp,
                                                       double[] incomingRamp, double transitionTime);

    /** Timing-only plan after both lanes are proven to have no rate automations.
     * Regions are outgoing start/end, incoming start/end. Previous states are
     * nullable song/stretched pairs. Returns six origin values followed by the
     * transition playback start/end; null means invalid input. Planning only. */
    static native double[] unstructuredClock(double[] regions, double[] outgoingPrevious,
                                               double[] incomingPrevious);

    /** Rate-aware clock. Regions are outgoing start/end, incoming start/end; a
     * ramp is {startRate, endRate, songStart, songEnd} or null; a previous state
     * is a nullable song/stretched pair. Returns six origin values followed by
     * the stretched playback start/end, or null for invalid input. Planning only. */
    static native double[] ratedClock(double[] regions, double[] outgoingRamp,
                                      double[] incomingRamp, double[] outgoingPrevious,
                                      double[] incomingPrevious);

    TahoeSmartPcm(int style, int sampleRate, double outgoingStart, double outgoingEnd,
                  double incomingStart, double incomingEnd) {
        this(style, sampleRate, 2, outgoingStart, outgoingEnd, incomingStart, incomingEnd);
    }

    TahoeSmartPcm(int style, int sampleRate, int channels, double outgoingStart, double outgoingEnd,
                  double incomingStart, double incomingEnd) {
        if (!TahoeStyleCatalog.smart(style) || sampleRate < 8000 || sampleRate > 192000
                || channels < 1 || channels > TahoeAudioQuality.MAX_CHANNELS
                || !Double.isFinite(outgoingStart) || !Double.isFinite(outgoingEnd)
                || !Double.isFinite(incomingStart) || !Double.isFinite(incomingEnd)
                || outgoingStart < 0 || outgoingEnd <= outgoingStart
                || incomingStart < 0 || incomingEnd < incomingStart)
            throw new IllegalArgumentException("Invalid Smart PCM recipe");
        this.channels = channels;
        // Original catalog: 3 has no effects; 4 only has incoming GAIN.
        // Neither has an outgoing reverb state, so do not instantiate one.
        dryOutgoing = style == 3 || style == 4;
        startFrame = (long) Math.ceil(outgoingStart * sampleRate);
        endFrame = (long) Math.ceil(outgoingEnd * sampleRate);
        if (dryOutgoing) {
            channelGroups = null;
            groupEffects = null;
            state = null;
            storage = null;
            tailEndFrame = endFrame;
            return;
        }
        if (channels != 2) {
            channelGroups = TahoeSpatialTiming.channelGroups(channels);
            groupEffects = new TahoeSmartPcm[channelGroups.length];
            for (int g = 0; g < channelGroups.length; g++) {
                groupEffects[g] = new TahoeSmartPcm(style, sampleRate, 2,
                        outgoingStart, outgoingEnd, incomingStart, incomingEnd);
            }
            state = null;
            storage = null;
            tailEndFrame = groupEffects[0].tailEndFrame;
            return;
        }
        channelGroups = null;
        groupEffects = null;
        state = ByteBuffer.allocateDirect(stateBytes());
        int bytes = prepare(state, style, sampleRate, outgoingStart, outgoingEnd,
                            incomingStart, incomingEnd);
        if (bytes <= 0 || outgoingStart < 0 || outgoingEnd <= outgoingStart) {
            throw new IllegalArgumentException("Invalid Smart outgoing effect");
        }
        storage = ByteBuffer.allocateDirect(bytes);
        long tail = tailFrames(state, sampleRate);
        tailEndFrame = tail > 0 && tail <= Long.MAX_VALUE - endFrame ? endFrame + tail : endFrame;
    }

    /** Renders only the part of the buffer that has not been rendered yet.
     *  ExoPlayer may re-submit the same buffer (retry) and some sinks deliver
     *  overlapping presentation timestamps; skipping the already-rendered
     *  prefix keeps the reverb state continuous instead of disabling the
     *  effect for the rest of the window. */
    boolean process(ByteBuffer pcm, int frames, int sampleBytes, long songFrame) {
        if (pcm == null || pcm.isReadOnly() || pcm.order() != ByteOrder.nativeOrder() ||
                (sampleBytes != Short.BYTES && sampleBytes != Float.BYTES && sampleBytes != 3) ||
                frames < 0 || songFrame < 0 || songFrame > Long.MAX_VALUE - frames ||
                (long) frames * channels * sampleBytes > pcm.remaining()) return false;
        if (dryOutgoing) return true;
        if (groupEffects != null) {
            return processMultichannel(pcm, frames, sampleBytes, songFrame);
        }
        long first = Math.max(songFrame, startFrame);
        long end = Math.min(songFrame + frames, tailEndFrame);
        if (first >= end) return true;
        if (nextEffectFrame >= 0) {
            if (nextEffectFrame >= end) return true;
            if (first < nextEffectFrame) first = nextEffectFrame;
        }
        int skip = (int) (first - songFrame);
        int count = (int) (end - first);
        int offset = pcm.position() + skip * 2 * sampleBytes;
        if (!render(state, storage, pcm, offset, count, sampleBytes,
                    first, startFrame, endFrame, tailEndFrame)) return false;
        nextEffectFrame = end;
        if (end > endFrame) tailEntered = true;
        if (end >= tailEndFrame) tailFinished = true;
        return true;
    }

    private boolean processMultichannel(ByteBuffer pcm, int frames, int sampleBytes, long songFrame) {
        long first = Math.max(songFrame, startFrame);
        long end = Math.min(songFrame + frames, tailEndFrame);
        if (first >= end) return true;
        if (nextEffectFrame >= 0) {
            if (nextEffectFrame >= end) return true;
            if (first < nextEffectFrame) first = nextEffectFrame;
        }
        int skip = (int) (first - songFrame);
        int count = (int) (end - first);
        int stereoBytes = count * 2 * sampleBytes;
        if (groupBuf == null || groupBuf.capacity() < stereoBytes) {
            groupBuf = ByteBuffer.allocateDirect(stereoBytes).order(ByteOrder.nativeOrder());
        }
        int basePos = pcm.position() + skip * channels * sampleBytes;
        int frameBytes = channels * sampleBytes;
        for (int g = 0; g < channelGroups.length; g++) {
            int chA = channelGroups[g][0];
            int chB = channelGroups[g][1];
            groupBuf.clear();
            groupBuf.limit(stereoBytes);
            for (int f = 0; f < count; f++) {
                int srcA = basePos + f * frameBytes + chA * sampleBytes;
                int srcB = chB >= 0 ? (basePos + f * frameBytes + chB * sampleBytes) : srcA;
                for (int b = 0; b < sampleBytes; b++) groupBuf.put(pcm.get(srcA + b));
                for (int b = 0; b < sampleBytes; b++) groupBuf.put(pcm.get(srcB + b));
            }
            groupBuf.flip();
            if (!groupEffects[g].process(groupBuf, count, sampleBytes, first)) return false;
            for (int f = 0; f < count; f++) {
                int dstA = basePos + f * frameBytes + chA * sampleBytes;
                int srcOff = f * 2 * sampleBytes;
                for (int b = 0; b < sampleBytes; b++) pcm.put(dstA + b, groupBuf.get(srcOff + b));
                if (chB >= 0) {
                    int dstB = basePos + f * frameBytes + chB * sampleBytes;
                    for (int b = 0; b < sampleBytes; b++) pcm.put(dstB + b, groupBuf.get(srcOff + sampleBytes + b));
                }
            }
        }
        nextEffectFrame = end;
        if (end > endFrame) tailEntered = true;
        if (end >= tailEndFrame) tailFinished = true;
        return true;
    }

    /** Absolute frame up to which the effect has already been rendered, or -1. */
    long processedThroughFrame() {
        return nextEffectFrame;
    }

    long startFrame() { return startFrame; }
    long endFrame() { return endFrame; }
    long tailEndFrame() { return tailEndFrame; }
    boolean hasTail() { return tailEndFrame > endFrame; }
    boolean tailEntered() { return tailEntered; }
    boolean tailFinished() { return tailFinished; }

    /** Begin a new PCM epoch after a seek or a sink reset on the owning audio thread. */
    void reset() {
        if (groupEffects != null) {
            for (TahoeSmartPcm g : groupEffects) g.reset();
        } else if (!dryOutgoing) {
            resetState(state);
        }
        nextEffectFrame = -1;
        tailEntered = false;
        tailFinished = false;
    }

    private static native int stateBytes();
    private static native void resetState(ByteBuffer state);
    private static native int prepare(ByteBuffer state, int style, int sampleRate,
                                      double outgoingStart, double outgoingEnd,
                                      double incomingStart, double incomingEnd);
    private static native long tailFrames(ByteBuffer state, int sampleRate);
    private static native boolean render(ByteBuffer state, ByteBuffer storage, ByteBuffer pcm,
                                         int offset, int frames, int sampleBytes, long songFrame,
                                         long startFrame, long endFrame, long tailEndFrame);
}
