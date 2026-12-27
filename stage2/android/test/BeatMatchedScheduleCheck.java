package dev.amautomix.diagnostics;

import java.util.List;

/** Device JNI transport checks for explicit resolved lanes, not recipe selection oracles. */
public final class BeatMatchedScheduleCheck {
    public static void main(String[] args) {
        System.load(args[0]);
        var outgoing = new TahoeDuration.BeatMatchedLane(15,19,4,15,0,null,List.of(0.0,2.0));
        var incoming = new TahoeDuration.BeatMatchedLane(1,3,4,1,0,null,List.of(0.0,2.0));
        var previous = new TahoeDuration.BeatMatchedLane(15,19,4,15,0,
                new TahoeSmartClockPlan.PlaybackEndState(12,11.5),List.of(0.0,2.0));
        for(int style=6;style<=12;style++) {
            var plain=TahoeDuration.beatMatchedSchedule(style,1,outgoing,incoming);
            var prior=TahoeDuration.beatMatchedSchedule(style,1,previous,incoming);
            if(plain.status()!=0 || prior.status()!=0)throw new AssertionError("style="+style);
            if(plain.outgoing().steps()==0 || plain.incoming().steps()==0)
                throw new AssertionError("empty lanes");
            double first=plain.outgoing().atSongTime(15).stretchedStart();
            double shifted=prior.outgoing().atSongTime(15).stretchedStart();
            if(Math.abs(shifted-first+0.5)>1e-9)throw new AssertionError("previous not transported");
        }
        if(TahoeDuration.beatMatchedSchedule(999,1,outgoing,incoming).status()==0)
            throw new AssertionError("unknown style admitted");
        var duplicate=new TahoeDuration.BeatMatchedLane(15,19,4,15,0,null,List.of(0.0,0.0));
        if(TahoeDuration.beatMatchedSchedule(8,1,duplicate,incoming).status()==0)
            throw new AssertionError("duplicate anchors admitted");
        compareLegacy();
        System.out.println("PASS: general JNI styles 6..12, explicit origins/anchors, previous states and invalid input rejection");
    }

    private static void compareLegacy() {
        int checked=0;
        for(int relation=0;relation<3;relation++)for(int n=1;n<=20;n++) {
            double leadStart=100+n*0.37, followStart=n*0.13;
            var lead=new TahoeDuration.Candidate(0,leadStart,0,16,leadStart+8+n*0.11,16);
            var follow=new TahoeDuration.Candidate(0,followStart,0,16,followStart+7+n*0.09,16);
            var legacy=TahoeDuration.styleEightSchedule(lead,follow,relation);
            if(legacy.status()!=0)throw new AssertionError("legacy fixture failed");
            double end=legacy.outgoing().stepValues().get(legacy.outgoing().steps()-1).transitionEnd();
            double entrance=legacy.incoming().transitionStart();
            double midpoint=entrance+(end-entrance)*0.5;
            var outAnchors=java.util.stream.DoubleStream.of(0,entrance,midpoint,end).distinct().sorted()
                    .boxed().toList();
            var inAnchors=java.util.stream.DoubleStream.of(entrance,midpoint,end).distinct().sorted()
                    .boxed().toList();
            var general=TahoeDuration.beatMatchedSchedule(8,relation,
                    new TahoeDuration.BeatMatchedLane(lead.start(),lead.end(),16,lead.start(),0,null,outAnchors),
                    new TahoeDuration.BeatMatchedLane(follow.start(),follow.end(),16,follow.start(),entrance,null,inAnchors));
            if(general.status()!=0)throw new AssertionError("general fixture failed");
            compare(legacy.outgoing(),general.outgoing());compare(legacy.incoming(),general.incoming());checked++;
        }
        System.out.println("PASS: "+checked+" style-8 legacy/general JNI schedule comparisons (known no previous)");
    }

    private static void compare(TahoeDuration.ScheduleLane expected,TahoeDuration.ScheduleLane actual) {
        if(expected.steps()!=actual.steps())throw new AssertionError("step count changed");
        for(int i=0;i<expected.steps();i++) {
            var a=expected.stepValues().get(i);var b=actual.stepValues().get(i);
            double[] x={a.songStart(),a.songEnd(),a.stretchedStart(),a.stretchedEnd(),a.transitionStart(),a.transitionEnd()};
            double[] y={b.songStart(),b.songEnd(),b.stretchedStart(),b.stretchedEnd(),b.transitionStart(),b.transitionEnd()};
            for(int k=0;k<x.length;k++)if(Math.abs(x[k]-y[k])>1e-9)
                throw new AssertionError("schedule field changed step="+i+" field="+k);
        }
    }
}

