package dev.amautomix.diagnostics;
import java.nio.*;
import java.util.*;
public final class AllStylesCheck {
 public record KeyModel(String tonic,String mode) {
  public String getTonic(){return tonic;} public String getMode(){return mode;}
 }
 public record MainModel(Object main) {public Object getMain(){return main;}}
 public record AnalysisModel(MainModel key,MainModel melodicness,MainModel acousticness,MainModel danceability) {
  public AnalysisModel(MainModel key,MainModel melodicness){this(key,melodicness,null,null);}
  public MainModel getKey(){return key;} public MainModel getMelodicness(){return melodicness;}
  public MainModel getAcousticness(){return acousticness;} public MainModel getDanceability(){return danceability;}
 }
 private static void checkMusicalInput() {
  try {
   String[] notes={"aFlat","a","bFlat","b","c","dFlat","d","eFlat","e","f","gFlat","g"};
   for(int i=0;i<notes.length;i++) {
    if(TahoeTonality.fromNames(notes[i],"major")!=i
        || TahoeTonality.fromNames(notes[i],"minor")!=(256+i)) throw new AssertionError("original enum ordinal");
   }
   if(TahoeTonality.fromNames("unknown","major")!=null)throw new AssertionError("unknown pitch guessed");
   var observed= new AnalysisModel(new MainModel(new KeyModel("C","major")),new MainModel(0.5),
            new MainModel(0.9),new MainModel(0.5));
   var read=TahoeMusicalInput.read(observed);
   if(read.tonality()!=4 || read.melodicness()!=0.5 || TahoeMusicalInput.read(null)!=null)
       throw new AssertionError("main fields and unknown analysis");
   if(!read.acousticnessKnown() || read.acousticness()!=0.9
           || !read.danceabilityKnown() || read.danceability()!=0.5
           || TahoeMusicalInput.acousticnessPreference(true,0.9)
           || !TahoeMusicalInput.acousticnessPreference(true,0.84)
           || !TahoeMusicalInput.acousticnessPreference(true,1.01)
           || !TahoeMusicalInput.danceabilityPreference(true,0.5)
           || TahoeMusicalInput.danceabilityPreference(true,0.29)
           || !TahoeMusicalInput.danceabilityPreference(true,Double.NaN))
       throw new AssertionError("Beat acousticness/danceability inputs or original gates");
   var absent=TahoeMusicalInput.read(new AnalysisModel(null,null));
   if(absent.eligibleWith(absent) || absent.tonality()!=TahoeMusicalInput.ABSENT_TONALITY)
       throw new AssertionError("absent is not identical known tonality");
   if(TahoeMusicalInput.read(new AnalysisModel(new MainModel(new KeyModel("unknown","major")),null))!=null)
       throw new AssertionError("unknown encoding became absent");
   // D2-07 / D4-05 Core 26 vs Core 27 tonality isolation.
   var absentLowMel = TahoeMusicalInput.read(new AnalysisModel(null, new MainModel(0.1)));
   if (!absentLowMel.eligibleWith(absentLowMel)
           || absentLowMel.eligibleStyle9_27(absentLowMel)
           || absentLowMel.eligibleStyle17_27(absentLowMel))
       throw new AssertionError("Core 26 waives absent tonality on low melodicness; Core 27 rejects absent immediately");
   var cMaj = TahoeMusicalInput.read(new AnalysisModel(new MainModel(new KeyModel("C", "major")), new MainModel(0.8)));
   var aMin = TahoeMusicalInput.read(new AnalysisModel(new MainModel(new KeyModel("A", "minor")), new MainModel(0.8)));
   var aMinLow = TahoeMusicalInput.read(new AnalysisModel(new MainModel(new KeyModel("A", "minor")), new MainModel(0.1)));
   if (!cMaj.eligibleStyle9_27(cMaj) || !cMaj.eligibleStyle17_27(cMaj))
       throw new AssertionError("identical tonality must pass Core 27 Style 9 and Style 17");
   if (!cMaj.eligibleStyle9_27(aMin) || cMaj.eligibleStyle17_27(aMin))
       throw new AssertionError("related non-identical tonality passes Style 9 but rejects Style 17 at high melodicness");
   if (!cMaj.eligibleStyle17_27(aMinLow))
       throw new AssertionError("present tonalities waive Style 17 on low melodicness");
  } catch(ReflectiveOperationException failure){throw new AssertionError(failure);}
 }
 public static void main(String[] args) {
  checkMusicalInput();
  for(long style:new long[]{3,6,0,1,33,44,0x100000008L})
      if(TahoeBeatRecipeSupport.generates(style))throw new AssertionError("original nil recipe accepted");
  for(long style:new long[]{8,9,12})
      if(!TahoeBeatRecipeSupport.generates(style))throw new AssertionError("original recipe omitted");
  var regions=List.of(new TahoeClassificationOverlap.VocalRegion(1,2,3),
      new TahoeClassificationOverlap.VocalRegion(2,3,1));
  if(TahoeClassificationOverlap.activity(0,1,regions)!=3
      || TahoeClassificationOverlap.activity(2,2,regions)!=3
      || TahoeClassificationOverlap.activity(3.1,4,regions)!=5
      || TahoeClassificationOverlap.activity(0,4,List.of())!=5)
      throw new AssertionError("inclusive vocal activity projection and absent-region tag");
  if(TahoeClassificationOverlap.test(new byte[]{},new byte[]{1})
    || TahoeClassificationOverlap.test(new byte[]{5,0},new byte[]{2,4})
    || !TahoeClassificationOverlap.test(new byte[]{0,3},new byte[]{4,2})
    || !TahoeClassificationOverlap.test(new byte[]{(byte)255},new byte[]{(byte)254})
    || TahoeClassificationOverlap.test(new byte[]{0,4},new byte[]{0}))
    throw new AssertionError("original classification zip/min/max comparison");
  try { TahoeClassificationOverlap.test(null,new byte[0]);throw new AssertionError("unknown became empty"); }
  catch(IllegalArgumentException expected) {}
  if(TahoeClassificationOverlap.styleNineEligibility(3,null,null)
      || TahoeClassificationOverlap.styleNineEligibility(3,0.25,1.0)
      || !TahoeClassificationOverlap.styleNineEligibility(3,0.249,null)
      || !TahoeClassificationOverlap.styleNineEligibility(3,null,1.001)
      || !TahoeClassificationOverlap.styleNineEligibility(0,null,null)
      || TahoeClassificationOverlap.styleNineEligibility(3,Double.NaN,null))
      throw new AssertionError("original eligibility optional and floating boundaries");
  if(TahoeStyleCatalog.DEFAULTS.size()!=11 || new HashSet<>(TahoeStyleCatalog.DEFAULTS).size()!=11)
   throw new AssertionError("style identity collision");
  if(!TahoeStyleCatalog.contains(TahoePolicySelector.Algorithm.BEAT_MATCHED,3)
    || !TahoeStyleCatalog.contains(TahoePolicySelector.Algorithm.SMART,3)) throw new AssertionError("algorithm identity");
  for(int style:new int[]{3,4}) {
   var effect=new TahoeSmartPcm(style,44100,100,110,0,10);
   var pcm=ByteBuffer.allocateDirect(32).order(ByteOrder.nativeOrder());
   for(int i=0;i<16;i++)pcm.putShort((short)(i*129-1000)); pcm.flip();
   var expected=new byte[32];pcm.duplicate().get(expected);
   if(!effect.process(pcm,8,2,100*44100)) throw new AssertionError("dry smart failed");
   var actual=new byte[32];pcm.duplicate().get(actual);
   if(!Arrays.equals(actual,expected)||pcm.position()!=0)throw new AssertionError("dry outgoing modified");
   effect.reset();
  }
  var lane=new TahoeDuration.ScheduleLane(List.of(new TahoeDuration.ScheduleStep(0,1,0,1,0,1)));
  var faster=new TahoeDuration.ScheduleLane(List.of(new TahoeDuration.ScheduleStep(0,1,0,0.5,0,0.5)));
  var plan=new TahoeBeatMatchedPlan(8,1,2,0,0,1000000,lane,lane,List.of(),List.of());
  var changedRate=new TahoeBeatMatchedPlan(8,1,2,0,0,1000000,faster,lane,List.of(),List.of());
  if(plan.sameTiming(changedRate))throw new AssertionError("changed schedule reused old processing");
  for(int style:new int[]{3,6,8,9,12}) {
   var variant=new TahoeBeatMatchedPlan(style,1,2,0,0,1000000,lane,lane,List.of(),List.of());
   if(plan.sameTiming(variant)!=(style==8))throw new AssertionError("recipe identity lost");
  }
  var events=new ArrayList<TahoeFlexEvent>();
  for(int i=0;i<100;i++) events.add(new TahoeFlexEvent(i*0.125,i%2==0?0:2,1.0));
  var original=new TahoeDuration.Candidate(1,0.125,0,33,4.125,16);
  var boundaries=TahoeFlexEvent.downbeats(events);
  for(int relation=0;relation<3;relation++) {
   var prepared=TahoeDuration.prepareBeatPair(original,original,relation,8,boundaries,events);
   long expectedFirst=relation==0?1:relation==1?17:25;
   if(prepared==null || prepared.outgoing().firstBeat()!=17
       || prepared.outgoing().firstIndex()!=8 || prepared.incoming().firstBeat()!=expectedFirst)
    throw new AssertionError("recipe preparation must use distinct ordinal domains");
  }
  var eightPrepared=TahoeDuration.prepareBeatPairFromStructure(original,original,1,8,events,events);
  var twelvePrepared=TahoeDuration.prepareBeatPairFromStructure(original,original,1,16,events,events);
  var twelveShifted=TahoeDuration.styleTwelveIncoming(twelvePrepared.incoming(),1,events);
  if(eightPrepared.outgoing().firstBeat()!=17 || twelvePrepared.outgoing().firstBeat()!=1
      || twelvePrepared.incoming().firstBeat()!=1 || twelveShifted.firstBeat()!=17
      || twelveShifted.lastBeat()!=49 || twelvePrepared.incoming().lastBeat()!=33)
   throw new AssertionError("12 must prepare its own length16 before applying separate shift");
  if(TahoeDuration.prepareBeatPair(original,original,1,8,List.of(),events)!=null)
   throw new AssertionError("missing exact outgoing boundary must reject");
  var clamped=TahoeDuration.prepareBeatPair(original,original,1,100,boundaries,events);
  if(clamped==null || !clamped.outgoing().equals(original) || !clamped.incoming().equals(original))
   throw new AssertionError("recipe preparation must not extend original bounds");
  for(int relationship=0;relationship<3;relationship++) {
   int shift=relationship==0?32:relationship==1?16:8;
   var moved=TahoeDuration.styleTwelveIncoming(original,relationship,events);
   if(moved==null || moved.firstBeat()!=1+shift || moved.lastBeat()!=33+shift
       || moved.firstIndex()!=shift/2 || moved.lastIndex()!=16+shift/2)
     throw new AssertionError("12 must shift full event indices and recalculate non-short indices");
  }
  if(TahoeDuration.styleTwelveIncoming(original,3,events)!=null)throw new AssertionError("invalid relation");
  var moved=TahoeDuration.styleTwelveIncoming(original,1,events);
  var projection=List.of(new TahoeClassificationOverlap.VocalRegion(0,100,3));
  byte[] whole=TahoeClassificationOverlap.sequence(events,1,9,false,projection);
  byte[] halved=TahoeClassificationOverlap.sequence(events,1,9,true,projection);
  // C26-05 (25G83 0x27ecb4a78): beatEvents contains all beats (scale 0..3);
  // ordinals 1..9 have 9 beats -> 8 intervals (whole) and 5 alternating beats -> 4 intervals (halved).
  if(!Arrays.equals(whole,new byte[]{3,3,3,3,3,3,3,3}) || !Arrays.equals(halved,new byte[]{3,3,3,3})
      || TahoeClassificationOverlap.sequence(events,1,1,false,projection).length!=0
      || TahoeTonality.relationship(4,11)!=2
      || TahoeTonality.relationship(4,257)!=1
      || TahoeTonality.relationship(4,4)!=0
      || TahoeTonality.structuredRelationship(3L<<24,0)!=3)
      throw new AssertionError("original event filtering, alternating selection and tonality");
  // 25G83 0x27ecd1554 / 26B131 0x2b5eb3008: exact equality after scaling incoming bars.
  var bars32=new TahoeDuration.Candidate(1,0.125,0,65,8.125,32);
  var bars8=new TahoeDuration.Candidate(1,0.125,0,17,2.125,8);
  if(TahoeDuration.matchedBarCount(original,moved,1,events,events)!=16
      || TahoeDuration.matchedBarCount(original,moved,0,events,events)!=-1
      || TahoeDuration.matchedBarCount(original,moved,2,events,events)!=-1
      || TahoeDuration.matchedBarCount(original,bars32,0,events,events)!=16
      || TahoeDuration.matchedBarCount(original,bars8,2,events,events)!=16)
      throw new AssertionError("matched count requires scaledIncomingBars == outgoingBars");
  var tooLate=new TahoeDuration.Candidate(65,8.125,32,97,12.125,48);
  if(TahoeDuration.styleTwelveIncoming(tooLate,1,events)!=null)throw new AssertionError("missing shifted endpoint");
  var filtered=new TahoeBeatRanking<String>();
  var policyRequest=TahoePolicyRequest.naturalFullComplexity(40_000_000L,60_000_000L);
  if(filtered.acceptPlacement(8,policyRequest.outgoingAfter(39.0,60.0)))
   filtered.offer(8,100,"invalid-high-score");
  if(filtered.acceptPlacement(8,policyRequest.outgoingAfter(40.0,60.0)))
   filtered.offer(8,10,"valid-runner-up");
  for(int style:new int[]{3,6,8,9,12}) filtered.complete(style);
  if(filtered.select().pending() || !filtered.select().winner().value().equals("valid-runner-up"))
   throw new AssertionError("placement must filter before ranking to preserve runner-up");
  var unresolved=new TahoeBeatRanking<String>();
  unresolved.offer(8,10,"known");
  if(unresolved.acceptPlacement(12,TahoePolicySelector.Admission.UNKNOWN))
   throw new AssertionError("unresolved placement accepted");
  for(int style:new int[]{3,6,8,9,12}) unresolved.complete(style);
  if(!unresolved.select().pending() || unresolved.select().winner()!=null)
   throw new AssertionError("unknown placement lost while ranking other candidates");
  var ranking=new TahoeBeatRanking<String>();
  ranking.offer(12,50,"twelve-first"); ranking.offer(8,50,"eight-first");
  ranking.offer(8,50,"eight-tie"); ranking.offer(6,Double.NaN,"invalid");
  if(!ranking.select().pending() || ranking.select().winner()!=null)
      throw new AssertionError("partial recipes must not silently choose a known candidate");
  for(int style:new int[]{3,6,8,9,12}) ranking.complete(style);
  if(ranking.select().pending() || ranking.select().winner().style()!=8
      || !ranking.select().winner().value().equals("eight-first"))
      throw new AssertionError("stable candidate and recipe ties independent of arrival order");
  ranking.missing(9);
  if(!ranking.select().pending()) throw new AssertionError("unknown helper was treated as rejection");
  System.out.println("PASS: 11 composite style identities; Smart 3/4 original dry outgoing lanes");
 }
}
