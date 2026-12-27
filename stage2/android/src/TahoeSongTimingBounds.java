package dev.amautomix.diagnostics;

/** Original MusicKitStructuredSong scalar bounds from an already resolved
 * planning duration. Duration-map resolution and request placement are separate. */
record TahoeSongTimingBounds(double minimumOutgoingStart, double minimumOutgoingEnd,
                              double maximumIncomingEnd) {
    static TahoeSongTimingBounds fromPlanningDuration(double duration) {
        return fromPlanningDuration(duration, 60.0);
    }

    /** 26B131 0x2b5ea9008-070: Dance Style 17 overrides the incoming cap to 90.0s;
     *  all other styles use the default 60.0s cap. */
    static TahoeSongTimingBounds fromPlanningDuration(double duration, double maxIncomingCap) {
        double preferred = duration < 60.0 ? Math.min(duration, 2.0)
                : Math.max(duration + -30.0, 0.0) * 0.5;
        return new TahoeSongTimingBounds(duration - preferred,
                duration - Math.min(duration, 60.0), Math.min(preferred, maxIncomingCap));
    }
}
