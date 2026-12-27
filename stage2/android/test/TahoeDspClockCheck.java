package dev.amautomix.diagnostics;

/** Host regression for the renderer -> per-song clock conversion. The values
 *  are the .245 device offsets (396.030 s and 735.460 s) from
 *  transition-period-time; without the subtraction the DSP window is missed. */
public final class TahoeDspClockCheck {
    public static void main(String[] args) {
        // 28>35 Beat 9: renderer 569.468755 s, offset 396.030 s -> song 173.438755.
        double beat9Song = TahoeDspClock.songSeconds(569_468_755L, 396_030_000L);
        require(close(beat9Song, 173.438755), "beat9 song " + beat9Song);
        long beat9Frame = TahoeDspClock.songFrame(569_468_755L, 396_030_000L, 48_000);
        require(beat9Frame == 8_325_060L, "beat9 frame " + beat9Frame);
        require(TahoeDspClock.inWindow(beat9Frame, 1_984, 8_324_640L, 9_049_920L),
                "beat9 must hit the outgoing window");
        long beat9NoOffset = TahoeDspClock.songFrame(569_468_755L, 0L, 48_000);
        require(!TahoeDspClock.inWindow(beat9NoOffset, 1_984, 8_324_640L, 9_049_920L),
                "beat9 without offset must miss");

        // 42>49 Beat 8: renderer 888.173771 s, offset 735.460 s -> song 152.713771.
        double beat8Song = TahoeDspClock.songSeconds(888_173_771L, 735_460_000L);
        require(close(beat8Song, 152.713771), "beat8 song " + beat8Song);
        long beat8Frame = TahoeDspClock.songFrame(888_173_771L, 735_460_000L, 44_100);
        require(beat8Frame == 6_734_677L, "beat8 frame " + beat8Frame);
        require(TahoeDspClock.inWindow(beat8Frame, 1_984, 6_734_511L, 7_735_141L),
                "beat8 must hit the outgoing window");

        // 28>35 incoming: entrance-seek 2.5 s uses its own period offset.
        double incomingSong = TahoeDspClock.songSeconds(569_477_000L, 566_960_000L);
        require(close(incomingSong, 2.517), "incoming song " + incomingSong);
        long incomingFrame = TahoeDspClock.songFrame(569_477_000L, 566_960_000L, 48_000);
        require(incomingFrame == 120_816L, "incoming frame " + incomingFrame);
        require(TahoeDspClock.inWindow(incomingFrame, 1_984, 120_000L, 700_800L),
                "incoming must hit its own window with its own offset");

        // 17>28 Smart 33: renderer 396.035993 s, offset 214.360 s -> song 181.675993.
        double smartSong = TahoeDspClock.songSeconds(396_035_993L, 214_360_000L);
        long smartFrame = TahoeDspClock.songFrame(396_035_993L, 214_360_000L, 44_100);
        require(smartFrame == 8_011_911L, "smart frame " + smartFrame);
        require(TahoeDspClock.inWindow(smartFrame, 4_096, 8_011_647L, 8_481_753L),
                "smart reverb must hit its window");

        // Boundary: a block that ends before the window or starts after it misses.
        require(TahoeDspClock.inWindow(100, 10, 110, 200), "overlap at window start");
        require(!TahoeDspClock.inWindow(100, 10, 111, 200), "before window");
        require(!TahoeDspClock.inWindow(201, 10, 110, 200), "after window");
        require(!TahoeDspClock.inWindow(150, 0, 110, 200), "zero frames");

        System.out.println("PASS: renderer offset -> song clock hits the lane window at +396s/+735s");
    }

    private static boolean close(double value, double expected) {
        return Math.abs(value - expected) < 1e-9;
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
