package dev.amautomix.diagnostics;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public final class TahoePcmStreamSmoke {
    private static ByteBuffer direct(int size) {
        return ByteBuffer.allocateDirect(size).order(ByteOrder.nativeOrder());
    }

    private static void require(boolean condition) {
        if (!condition) throw new AssertionError("PCM stream contract");
    }

    private static void verifyClock() {
        TahoePcmClock clock = new TahoePcmClock(8000);
        require(clock.sourceDurationUs(2_000) == 2_000);
        clock.append(120, 128);
        clock.append(120, 128);
        require(clock.sourceDurationUs(16_000) == 15_000);
        clock.append(144, 128);
        clock.append(144, 128);
        clock.append(66, 59);
        require(clock.sourceDurationUs(16_000) == 15_000);
        require(clock.sourceDurationUs(32_000) == 30_000);
        require(clock.sourceDurationUs(40_000) == 39_000);
        require(clock.sourceDurationUs(64_000) == 66_000);
        require(clock.sourceDurationUs(71_375) == 74_250);
        System.out.println("PASS: PCM clock preserves earlier positions across variable hops and a short tail");
    }

    private static void verifyProcessorEntry() {
        int hz = 44100;
        int prefixFrames = 3584;
        int liveFrames = 8192 - prefixFrames;
        ByteBuffer signal = direct(8192 * Short.BYTES);
        for (int frame = 0; frame < 8192; frame++) {
            signal.putShort((short) Math.round(10000 * Math.sin(frame * 0.061)));
        }
        signal.flip();
        TahoePcmHistory history = new TahoePcmHistory(hz, Short.BYTES);
        ByteBuffer prior = signal.duplicate().order(ByteOrder.nativeOrder());
        prior.limit(2048 * Short.BYTES);
        history.stage(prior, 0);
        history.observe(0, 1024 * Short.BYTES);
        history.observe(1024 * Short.BYTES, prior.limit());
        prior = signal.duplicate().order(ByteOrder.nativeOrder());
        prior.position(2048 * Short.BYTES).limit(prefixFrames * Short.BYTES);
        history.stage(prior, 2048 * 1_000_000L / hz);
        history.observe(prior.position(), prior.limit());
        long liveUs = prefixFrames * 1_000_000L / hz;
        require(history.prefix(liveUs + 20_000, hz, Short.BYTES) == null);
        TahoePcmProcessor warm = new TahoePcmProcessor(hz, 1);
        warm.prime(history.prefix(liveUs, hz, Short.BYTES));
        require(warm.primedFrames() == prefixFrames);
        ByteBuffer live = signal.duplicate().order(ByteOrder.nativeOrder());
        live.position(prefixFrames * Short.BYTES);
        warm.queue(live, 1.0);
        require(!live.hasRemaining());
        warm.finish();
        int compared = 0;
        while (!warm.isEnded()) {
            ByteBuffer output = warm.output();
            while (output.hasRemaining()) {
                short expected = signal.getShort((prefixFrames + compared) * Short.BYTES);
                require(Math.abs(output.getShort() - expected) <= 1);
                compared++;
            }
        }
        require(compared == liveFrames && warm.inputFrames() == liveFrames
                && warm.outputFrames() == liveFrames);
        require(warm.clock.sourceDurationUs(35_000) == 35_000);

        TahoePcmProcessor cold = new TahoePcmProcessor(hz, 1);
        TahoePcmProcessor stretched = new TahoePcmProcessor(hz, 1);
        stretched.prime(history.prefix(liveUs, hz, Short.BYTES));
        live.position(prefixFrames * Short.BYTES);
        cold.queue(live.duplicate().order(ByteOrder.nativeOrder()), 1.0032911483163869);
        stretched.queue(live, 1.0032911483163869);
        ByteBuffer coldOutput = cold.output();
        ByteBuffer warmOutput = stretched.output();
        long coldEnergy = 0;
        long warmEnergy = 0;
        for (int frame = 0; frame < 256; frame++) {
            int coldSample = coldOutput.getShort();
            int warmSample = warmOutput.getShort();
            coldEnergy += coldSample * coldSample;
            warmEnergy += warmSample * warmSample;
        }
        require(warmEnergy > 10 * coldEnergy);
        history.clear();
        require(history.prefix(liveUs, hz, Short.BYTES) == null);
        System.out.println("PASS: warm entry preserves source frames and removes cold-window energy dip");
    }

    private static void verifyNativeClock() {
        TahoePcmProcessor processor = new TahoePcmProcessor(8000, 1);
        processor.queue(direct(240 * Short.BYTES), 0.9375);
        require(!processor.output().hasRemaining());
        processor.queue(direct(354 * Short.BYTES), 1.125);
        ByteBuffer output = processor.output();
        require(output.remaining() == 128 * Short.BYTES);
        require(processor.clock.sourceDurationUs(16_000) == 15_000);
        processor.finish();
        int remaining = 0;
        while (!processor.isEnded()) {
            remaining += processor.output().remaining() / Short.BYTES;
        }
        require(remaining == 443 && processor.inputFrames() == 594 && processor.outputFrames() == 571);
        require(processor.clock.sourceDurationUs(16_000) == 15_000);
        require(processor.clock.sourceDurationUs(71_375) == 74_250);
        System.out.println("PASS: JNI native advance and rendered frames drive the PCM clock");
    }

    public static void main(String[] args) {
        verifyClock();
        if (args.length == 0) return;
        System.load(args[0]);
        TahoePcmStream stream = new TahoePcmStream(8000, 2);
        ByteBuffer input = direct(4 + 210 * 4);
        input.putInt(0x12345678);
        for (int frame = 0; frame < 210; frame++) {
            input.putShort((short) (2000 * Math.sin(frame * 0.3)));
            input.putShort((short) (1000 * Math.sin(frame * 0.7)));
        }
        input.flip().position(4);
        require(stream.queue(input) == 210 && !input.hasRemaining());
        require(input.getInt(0) == 0x12345678);
        require(stream.process(1.125) == 0);
        stream.finish();
        require(stream.queue(direct(4)) == 0);
        require(stream.process(1.125) == 72);
        require(stream.process(1.125) == 72);
        require(stream.process(1.125) == 66);
        require(stream.process(1.125) == 0);

        ByteBuffer output = direct(4 + 200 * 4);
        output.putInt(0x23456789);
        require(stream.drain(output) == 187 && output.position() == 4 + 187 * 4);
        require(output.getInt(0) == 0x23456789);
        require(stream.drain(output) == 0);
        try {
            stream.drain(ByteBuffer.allocate(4).order(ByteOrder.nativeOrder()));
            throw new AssertionError("Heap PCM buffer was accepted");
        } catch (IllegalArgumentException expected) {
            System.out.println("PASS: Android Java/JNI PCM16 tail, offsets, and buffer validation");
        }
        verifyProcessorEntry();
        verifyNativeClock();
    }
}
