param()
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$jdk = Join-Path $project 'stage2/build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
$run = Join-Path $project ('stage2/build/test-runs/' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -Force | Out-Null
$names = @('TahoeBeatCandidate','TahoeBeatRanking','TahoeBeatMatchedPlan','TahoeStyleCatalog','TahoePolicySelector','TahoeDuration','TahoeFlexEvent','TahoeSmartCrossFade','TahoePcmHistory','TahoeLogPolicy','TahoePolicyReplacement','TahoePcmClock','TahoePcmStream','TahoePcmProcessor','TahoeSmartPcm','TahoePlaybackContexts','TahoeSmartClockPlan','TahoeBeatRatePlan','TahoeTimeMapping','TahoeTransitionPlan','TahoeNativeWindowBridge','TahoeDspClock','TahoePitchWarmup','TahoeStepSchedule','TahoeSkippedFrames','TahoeStartAlignment','TahoeVocalActivity','TahoeVocalInterval','TahoeAssetComplexity','TahoeGraphBypass')
$names += 'TahoeTransitionFrames','TahoePreRoll','TahoeSongTimingBounds','TahoePolicyRequest','TahoeGenreRule','TahoePolicyQualification','TahoeLowerPolicyScore','TahoePolicyLedger','TahoePolicyPublication','TahoeClassificationOverlap','TahoeTonality','TahoeBeatRecipeSupport','TahoeBeatRecipeScoring','TahoeMusicalInput','TahoeBeatCompatibility','PlacementRequest','TahoeGenreHierarchy','TahoeTransitionPlans','TahoeAudioQuality','TahoeBiquad','TahoeLaneDsp','TahoeLaneTimeline','TahoeLanePlanBuilder','TahoeBeatContextPolicy','AudioFormatInfo','FeatureSwitches','OutputRatePlan','FeatureDecision','ConflictMatrix','FeaturePreflight','AutoMixGate','AutoMixAnalyzer','FilterAdmission','TransitionFilter','TahoeTransitionComplexity','TahoeTransitionStrategy','TahoeRegionTransform','TahoeBeatRegionAlignment','TahoeResampler','TahoeExclusiveVolume','TahoeExclusiveMixer','TahoeUacDescriptor','DacVolumeStore','ModuleSettings','TahoeStyleCatalog27','TahoeDsp27','TahoePlanner27','TahoeSpatialTiming'
$sources = @($names | ForEach-Object { Join-Path $PSScriptRoot ('src/' + $_ + '.java') })
$tests = @('PolicyLedgerCheck','PolicyPublicationCheck','PlacementRequestCheck','GenreHierarchyCheck','TransitionPlansCheck','AllStylesCheck','BeatPreferenceCheck','BeatCompatibilityCheck','FallbackGateCheck','FirstTimeSignatureCheck','AudioQualityCheck','LaneDspCheck','LaneTimelineCheck','LanePlanBuilderCheck','BeatContextPolicyCheck','FeaturePreflightCheck','TransitionFilterCheck','TahoeLogPolicyCheck','TahoePolicyReplacementCheck','AutoMixAnalyzerCheck','PolicySelectorCheck','TahoePcmStreamSmoke','TransitionPlanCheck','TahoeNativeWindowBridgeCheck','StyleEightGainProjectionCheck','TahoeDspClockCheck','TahoePitchWarmupCheck','TahoeReplayCheck','CandidateBarDomainCheck','SmartRegionCheck','AssetDurationFallbackCheck','TransitionFramesCheck','PreRollRateCheck','BeatRecipeScoringCheck','TahoeTransitionComplexityCheck','TahoeTransitionStrategyCheck','TahoeRegionTransformCheck','TahoeBeatRegionAlignmentCheck','TahoePrerollCheck','TahoeStepScheduleCheck','TahoeClockSyncCheck','TahoeVocalActivityCheck','TahoeAssetComplexityCheck','TahoeGraphBypassCheck','TahoeStartAlignmentCheck','TahoeResamplerCheck','TahoeExclusiveCheck','Core27Check','SpatialAtmosCheck')
$sources += @($tests | ForEach-Object { Join-Path $PSScriptRoot ('test/' + $_ + '.java') })
$fixture = Join-Path $run 'FallbackPlaybackFixture.java'
'package dev.amautomix.diagnostics; final class FallbackPlaybackFixture { static final boolean ENABLED = false; static final boolean ALL_STYLES = true; }' | Set-Content -LiteralPath $fixture -Encoding ascii
$audioStub = Join-Path $run 'TahoeAudioProcessor.java'
'package dev.amautomix.diagnostics; final class TahoeAudioProcessor { static final int EXO_PCM_24BIT = 21; }' | Set-Content -LiteralPath $audioStub -Encoding ascii
$diagnosticsStub = Join-Path $run 'TransitionDiagnostics.java'
'package dev.amautomix.diagnostics; final class TransitionDiagnostics { static void emit(String line) {} }' | Set-Content -LiteralPath $diagnosticsStub -Encoding ascii
$sources += $fixture, $audioStub, $diagnosticsStub
& (Join-Path $jdk 'javac.exe') -encoding UTF-8 --release 17 -cp (Join-Path $project 'stage2/build/deps/android-36/android.jar') -d $run @sources
if ($LASTEXITCODE -ne 0) { throw 'Host test compilation failed' }

# Native host gate: compile the portable C DSP and the two JNI shims with zig.
$zigCommand = Get-Command zig -ErrorAction SilentlyContinue
if ($zigCommand -eq $null) {
    throw 'zig is required for the native host gate (winget install zig.zig)'
}
$zig = $zigCommand.Source
$apple = Join-Path $project 'stage2/apple-schedule'
$generated = Join-Path $project 'stage2/build/apple-schedule'
$native = Join-Path $project 'stage2/android/test/native'
$jdkHome = Split-Path -Parent $jdk
$jdkInclude = Join-Path $jdkHome 'include'
$jdkWinInclude = Join-Path $jdkHome 'include/win32'
$pitchSources = @(
    'new_time_pitch_stream.c','new_time_pitch_render.c','new_time_pitch_fft.c',
    'new_time_pitch_spectrum.c','new_time_pitch_phase_lock.c',
    'new_time_pitch_output.c','new_time_pitch_timing.c'
) | ForEach-Object { Join-Path $apple $_ }
$dspSources = @(
    'smart_reverb_return.c','reverb_stereo.c','fallback_style.c','style8_filter.c',
    'tempo_relationship.c','step_schedule.c'
) | ForEach-Object { Join-Path $apple $_ }

$nativeCheck = Join-Path $run 'native-host-check.exe'
& $zig cc -ffunction-sections -I $apple -I $generated -o $nativeCheck `
    (Join-Path $native 'host_native_check.c') @dspSources @pitchSources '-Wl,--gc-sections' -lm
if ($LASTEXITCODE -ne 0) { throw 'Native host check build failed' }

$streamDll = Join-Path $run 'amautomix_stream.dll'
& $zig cc -shared -I $apple -I $jdkInclude -I $jdkWinInclude -o $streamDll `
    (Join-Path $native 'host_stream_jni.c') @pitchSources -lm
if ($LASTEXITCODE -ne 0) { throw 'Native stream JNI build failed' }

$scoreDll = Join-Path $run 'amautomix_score.dll'
& $zig cc -shared -ffunction-sections -I $apple -I $jdkInclude -I $jdkWinInclude -o $scoreDll `
    (Join-Path $native 'host_score_jni.c') (Join-Path $native 'host_score_stubs.c') `
    (Join-Path $apple 'tempo_relationship.c') '-Wl,--gc-sections' -lm
if ($LASTEXITCODE -ne 0) { throw 'Native score JNI build failed' }

& $nativeCheck
if ($LASTEXITCODE -ne 0) { throw 'Native host check failed' }

$hqResampleDll = Join-Path $project 'stage2/build/hq-resample/am_hq_resample.dll'
if (!(Test-Path -LiteralPath $hqResampleDll)) {
    python (Join-Path $project 'stage2/hq-resample/build_hq_resample.py')
    if ($LASTEXITCODE -ne 0) { throw 'HQ resampler native build failed' }
}

foreach ($test in $tests) {
    $arguments = @()
    if ($test -eq 'TahoePcmStreamSmoke' -or $test -eq 'SpatialAtmosCheck') { $arguments = @($streamDll) }
    elseif ($test -eq 'BeatRecipeScoringCheck' -or $test -eq 'LanePlanBuilderCheck' -or $test -eq 'Core27Check') { $arguments = @($scoreDll) }
    elseif ($test -eq 'TahoeResamplerCheck') { $arguments = @($hqResampleDll) }
    $cp = $run + ';' + (Join-Path $PSScriptRoot 'resources')
    & (Join-Path $jdk 'java.exe') -cp $cp ('dev.amautomix.diagnostics.' + $test) @arguments
    if ($LASTEXITCODE -ne 0) { throw "Host test failed: $test" }
}






