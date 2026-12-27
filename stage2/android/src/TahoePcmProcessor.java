package dev.amautomix.diagnostics;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayDeque;
import java.util.Arrays;

/** PCM processor state for one transition lane. All methods run on the sink thread. */
final class TahoePcmProcessor {
    private static final int MIN_OUTPUT_BYTES = 32768;
    private static final float[] EMPTY_FLOATS = new float[0];

    private static final class RateRange {
        final double rate;
        int frames;
        RateRange(double rate, int frames) {
            this.rate = rate;
            this.frames = frames;
        }
    }

    private final TahoePcmStream stream;
    private final int[][] channelGroups;
    private final TahoePcmProcessor[] groupProcessors;
    private float[][] groupScratch;
    private final float[][] groupCarry;
    final TahoePcmClock clock;
    private final ArrayDeque<RateRange> ranges = new ArrayDeque<>();
    private final int channels;
    private ByteBuffer output;
    private ByteBuffer input;
    private final int frameBytes;
    private final boolean floatPcm;
    private long consumed;
    private long produced;
    private int primingFrames;
    private int floatPrimingFrames;
    private int primedFrames;
    private double minRate = Double.POSITIVE_INFINITY;
    private double maxRate = Double.NEGATIVE_INFINITY;
    private boolean finishing;
    private boolean ended;

    TahoePcmProcessor(int sampleRate, int channels) {
        this(sampleRate, channels, false);
    }

    TahoePcmProcessor(int sampleRate, int channels, boolean floatPcm) {
        this.channels = channels;
        this.floatPcm = floatPcm;
        frameBytes = channels * (floatPcm ? Float.BYTES : Short.BYTES);
        if (channels > 2) {
            if (channels > TahoeAudioQuality.MAX_CHANNELS) {
                throw new IllegalArgumentException("Unsupported channel count: " + channels);
            }
            this.channelGroups = TahoeSpatialTiming.channelGroups(channels);
            this.groupProcessors = new TahoePcmProcessor[channelGroups.length];
            for (int g = 0; g < channelGroups.length; g++) {
                int groupCh = channelGroups[g][1] >= 0 ? 2 : 1;
                this.groupProcessors[g] = new TahoePcmProcessor(sampleRate, groupCh, floatPcm);
            }
            this.groupScratch = new float[channelGroups.length][];
            this.groupCarry = new float[channelGroups.length][];
            this.stream = null;
            this.clock = this.groupProcessors[0].clock;
            this.output = null;
        } else {
            this.channelGroups = null;
            this.groupProcessors = null;
            this.groupScratch = null;
            this.groupCarry = null;
            this.stream = new TahoePcmStream(sampleRate, channels);
            this.clock = new TahoePcmClock(sampleRate);
            this.output = ByteBuffer.allocateDirect(Math.max(MIN_OUTPUT_BYTES,
                    stream.windowFrames * 2 * frameBytes)).order(ByteOrder.nativeOrder());
        }
    }

    void prime(ByteBuffer history) {
        if (groupProcessors != null) throw new UnsupportedOperationException("Multichannel requires float API");
        if (floatPcm) return;
        int prefixFrames = stream.windowFrames * 7 / 8;
        if (history == null || history.remaining() != prefixFrames * frameBytes) return;
        primingFrames = stream.queue(history);
        primedFrames = primingFrames;
    }

    /** Primes a float stream with audio that has already been rendered. The
     *  overlap output is skipped instead of the input being consumed early, so
     *  the first live block produces output immediately. */
    void prime(float[] pcm, int frames) {
        prime(pcm, frames, 1.0);
    }

    void prime(float[] pcm, int frames, double rate) {
        if (frames <= 0 || finishing) return;
        if (groupProcessors != null) {
            for (int g = 0; g < channelGroups.length; g++) {
                float[] sub = deinterleaveGroup(pcm, frames, g);
                groupProcessors[g].prime(sub, frames, rate);
            }
            return;
        }
        ByteBuffer source = inputBuffer(frames * channels);
        source.clear();
        source.asFloatBuffer().put(pcm, 0, frames * channels);
        source.position(0);
        source.limit(frames * channels * Float.BYTES);
        int queued = 0;
        for (int guard = 0; guard < 128 && source.hasRemaining(); guard++) {
            int before = source.remaining();
            int accepted = floatPcm ? stream.queueFloat(source) : stream.queue(source);
            if (accepted > 0) queued += accepted;
            if (accepted == 0) {
                // No drain here: the input must stay queued so the first live
                // block has a full window available.
                if (source.remaining() == before) break;
            }
        }
        if (queued > 0) {
            RateRange last = ranges.peekLast();
            if (last != null && last.rate == 1.0) last.frames += queued;
            else ranges.addLast(new RateRange(1.0, queued));
            // Drop the history's own output so the first live block starts at
            // the current song position instead of replaying the pre-roll.
            floatPrimingFrames += TahoePitchWarmup.dropOutputFrames(queued, rate);
        }
    }

    void queue(ByteBuffer input, double rate) {
        if (groupProcessors != null) throw new UnsupportedOperationException("Multichannel requires float API");
        if (finishing || !input.hasRemaining()) return;
        int frames = floatPcm ? stream.queueFloat(input) : stream.queue(input);
        if (frames == 0) return;
        record(frames, rate);
    }

    private void record(int frames, double rate) {
        minRate = Math.min(minRate, rate);
        maxRate = Math.max(maxRate, rate);
        RateRange last = ranges.peekLast();
        if (last != null && last.rate == rate) last.frames += frames;
        else ranges.addLast(new RateRange(rate, frames));
    }

    /** Queues a whole interleaved float chunk and returns every frame it unlocks.
     *  The result is a new array owned by the caller. */
    float[] stretch(float[] pcm, int frames, double rate) {
        if (finishing || frames <= 0) return EMPTY_FLOATS;
        if (groupProcessors != null) {
            float[][] outs = new float[channelGroups.length][];
            int minFrames = Integer.MAX_VALUE;
            for (int g = 0; g < channelGroups.length; g++) {
                float[] sub = deinterleaveGroup(pcm, frames, g);
                float[] fresh = groupProcessors[g].stretch(sub, frames, rate);
                float[] carry = groupCarry[g];
                if (carry != null && carry.length > 0) {
                    float[] combined = new float[carry.length + fresh.length];
                    System.arraycopy(carry, 0, combined, 0, carry.length);
                    System.arraycopy(fresh, 0, combined, carry.length, fresh.length);
                    outs[g] = combined;
                } else {
                    outs[g] = fresh;
                }
                int gCh = channelGroups[g][1] >= 0 ? 2 : 1;
                int gFrames = outs[g].length / gCh;
                if (gFrames < minFrames) minFrames = gFrames;
            }
            if (minFrames <= 0 || minFrames == Integer.MAX_VALUE) {
                for (int g = 0; g < channelGroups.length; g++) {
                    groupCarry[g] = (outs[g] != null && outs[g].length > 0) ? outs[g] : null;
                }
                return EMPTY_FLOATS;
            }
            float[] merged = new float[minFrames * channels];
            for (int g = 0; g < channelGroups.length; g++) {
                int chA = channelGroups[g][0];
                int chB = channelGroups[g][1];
                float[] src = outs[g];
                int gCh = chB >= 0 ? 2 : 1;
                if (chB >= 0) {
                    for (int f = 0; f < minFrames; f++) {
                        merged[f * channels + chA] = src[f * 2];
                        merged[f * channels + chB] = src[f * 2 + 1];
                    }
                } else {
                    for (int f = 0; f < minFrames; f++) {
                        merged[f * channels + chA] = src[f];
                    }
                }
                int used = minFrames * gCh;
                groupCarry[g] = src.length > used ? java.util.Arrays.copyOfRange(src, used, src.length) : null;
            }
            produced += minFrames;
            return merged;
        }
        ByteBuffer source = inputBuffer(frames * channels);
        source.clear();
        source.asFloatBuffer().put(pcm, 0, frames * channels);
        source.position(0);
        source.limit(frames * channels * Float.BYTES);

        float[] result = new float[frames * channels * 3
                + stream.windowFrames * channels * 2 + channels * 64];
        int outFrames = 0;
        for (int guard = 0; guard < 256 && source.hasRemaining(); guard++) {
            int before = source.remaining();
            int accepted = floatPcm ? stream.queueFloat(source) : stream.queue(source);
            if (accepted > 0) record(accepted, rate);
            int drained;
            while ((drained = drainInto(result, outFrames)) > 0) {
                outFrames += drained;
            }
            if (source.remaining() == before && accepted == 0) break;
        }
        int drained;
        while ((drained = drainInto(result, outFrames)) > 0) outFrames += drained;
        if (outFrames == 0) return EMPTY_FLOATS;
        int samples = outFrames * channels;
        return samples == result.length ? result : Arrays.copyOf(result, samples);
    }

    private ByteBuffer inputBuffer(int samples) {
        int bytes = samples * Float.BYTES;
        if (input == null || input.capacity() < bytes) {
            input = ByteBuffer.allocateDirect(Math.max(bytes, 65536))
                    .order(ByteOrder.nativeOrder());
        }
        return input;
    }

    private int drainInto(float[] dest, int offset) {
        output.clear();
        while (output.remaining() >= 2048 * frameBytes && !ranges.isEmpty()) {
            int advance = stream.process(ranges.getFirst().rate);
            if (advance <= 0) break;
            consumed += advance;
            int remaining = advance;
            while (remaining > 0 && !ranges.isEmpty()) {
                RateRange first = ranges.getFirst();
                int count = Math.min(first.frames, remaining);
                first.frames -= count;
                remaining -= count;
                if (first.frames == 0) ranges.removeFirst();
            }
            int rendered = drainOutput();
            produced += rendered;
            clock.append(advance, rendered);
        }
        output.flip();
        int frames = output.remaining() / frameBytes;
        if (frames <= 0) {
            output.clear();
            return 0;
        }
        if (floatPrimingFrames > 0) {
            int drop = Math.min(frames, floatPrimingFrames);
            floatPrimingFrames -= drop;
            output.position(output.position() + drop * frameBytes);
            frames -= drop;
            if (frames <= 0) {
                output.clear();
                return 0;
            }
        }
        int room = dest.length / channels - offset;
        int count = Math.min(frames, room);
        if (count > 0) output.asFloatBuffer().get(dest, offset * channels, count * channels);
        output.clear();
        return count;
    }

    private int drainOutput() {
        return floatPcm ? stream.drainFloat(output) : stream.drain(output);
    }

    ByteBuffer output() {
        if (groupProcessors != null) throw new UnsupportedOperationException("Multichannel requires float API");
        output.clear();
        while (primingFrames > 0) {
            int advance = stream.process(1.0);
            if (advance == 0) return (ByteBuffer) output.flip();
            primingFrames -= advance;
            drainOutput();
            output.clear();
        }
        while (output.remaining() >= 2048 * frameBytes && !ranges.isEmpty()) {
            int advance = stream.process(ranges.getFirst().rate);
            if (advance <= 0) break;
            consumed += advance;
            int remaining = advance;
            while (remaining > 0 && !ranges.isEmpty()) {
                RateRange first = ranges.getFirst();
                int count = Math.min(first.frames, remaining);
                first.frames -= count;
                remaining -= count;
                if (first.frames == 0) ranges.removeFirst();
            }
            int rendered = drainOutput();
            produced += rendered;
            clock.append(advance, rendered);
        }
        if (finishing && ranges.isEmpty() && output.position() == 0) ended = true;
        return (ByteBuffer) output.flip();
    }

    private float[] deinterleaveGroup(float[] pcm, int frames, int g) {
        int chA = channelGroups[g][0];
        int chB = channelGroups[g][1];
        int gCh = chB >= 0 ? 2 : 1;
        int needed = frames * gCh;
        float[] sub = groupScratch[g];
        if (sub == null || sub.length < needed) {
            sub = new float[needed];
            groupScratch[g] = sub;
        }
        if (chB >= 0) {
            for (int f = 0; f < frames; f++) {
                sub[f * 2] = pcm[f * channels + chA];
                sub[f * 2 + 1] = pcm[f * channels + chB];
            }
        } else {
            for (int f = 0; f < frames; f++) {
                sub[f] = pcm[f * channels + chA];
            }
        }
        return sub;
    }

    void finish() {
        finishing = true;
        if (groupProcessors != null) {
            for (var gp : groupProcessors) gp.finish();
            if (groupCarry != null) java.util.Arrays.fill(groupCarry, null);
        } else {
            stream.finish();
        }
    }

    boolean isEnded() {
        return groupProcessors != null ? groupProcessors[0].isEnded() : ended;
    }

    long inputFrames() { return groupProcessors != null ? groupProcessors[0].inputFrames() : consumed; }
    long outputFrames() { return groupProcessors != null ? produced : produced; }
    int primedFrames() { return groupProcessors != null ? groupProcessors[0].primedFrames() : primedFrames; }
    double minRate() { return groupProcessors != null ? groupProcessors[0].minRate() : minRate; }
    double maxRate() { return groupProcessors != null ? groupProcessors[0].maxRate() : maxRate; }
}
