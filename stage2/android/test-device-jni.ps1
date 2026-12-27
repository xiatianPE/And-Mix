param([Parameter(Mandatory=$true)][string] $Transport)
$ErrorActionPreference='Stop'
$stage=Split-Path -Parent $PSScriptRoot
$project=Split-Path -Parent $stage
$adb=Join-Path $project 'materials/tools/android/platform-tools/adb.exe'
$target=Get-Content (Join-Path $PSScriptRoot 'test-device.json') -Raw | ConvertFrom-Json
$select=@('-P',[string]$target.host_adb_server_port,'-s',$Transport)
if ((& $adb @select shell getprop ro.serialno).Trim() -ne $target.hardware_serial) {
    throw 'Transport is not the configured test device'
}
$native=Join-Path $stage 'build/apple-schedule'
python (Join-Path $PSScriptRoot 'verify_native_build.py') (Join-Path $native 'native-build.json')
if ($LASTEXITCODE -ne 0) { throw 'Native inputs do not match' }
$run=Join-Path $stage ('build/jni-checks/'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -Force | Out-Null
$jdk=Join-Path $stage 'build/deps/zulu21.54.201-ca-jdk21.0.13.1-win_x64/bin'
$androidJar=Join-Path $stage 'build/deps/android-36/android.jar'
$names=@('TahoeSongTimingBounds','TahoePredecodeOutputBridge','TahoePredecodeWrite','TahoePredecodedPcm','TahoeDuration','TahoeFlexEvent','TahoeSmartCrossFade','TahoePcmHistory','TahoeSharedPcmQueue','TahoeSharedPcmOutput','TahoePcmClock','TahoePcmStream','TahoePcmProcessor','TahoeSmartPcm','TahoePreparedSmartPlan','TahoePlaybackContexts','TahoeSmartClockPlan','TahoeSmartOutputPlan')
$sources=@($names | ForEach-Object { Join-Path $PSScriptRoot ('src/'+$_+'.java') })
$tests=@('BeatMatchedScheduleCheck','SmartOutputPlanCheck','StagedSmartGainCheck','SynchronizedClockCheck')
$sources+=@($tests | ForEach-Object { Join-Path $PSScriptRoot ('test/'+$_+'.java') })
$fixture=Join-Path $run 'FallbackPlaybackFixture.java'
'package dev.amautomix.diagnostics; final class FallbackPlaybackFixture { static final boolean ENABLED=false; }' | Set-Content $fixture -Encoding ascii
$sources+=$fixture
& (Join-Path $jdk 'javac.exe') --release 17 -encoding UTF-8 -cp $androidJar -d $run @sources
if ($LASTEXITCODE -ne 0) { throw 'JNI tests javac failed' }
python -m zipfile -c (Join-Path $run 'classes.jar') (Join-Path $run 'dev')
if ($LASTEXITCODE -ne 0) { throw 'JNI tests class archive failed' }
& (Join-Path $jdk 'java.exe') -cp (Join-Path $stage 'build/deps/android-16/lib/d8.jar') com.android.tools.r8.D8 --release --min-api 30 --lib $androidJar --output (Join-Path $run 'dex.zip') (Join-Path $run 'classes.jar')
if ($LASTEXITCODE -ne 0) { throw 'JNI tests D8 failed' }
$remote=(& $adb @select shell mktemp -d /data/local/tmp/am-jni.XXXXXX).Trim()
if ($remote -notmatch '^/data/local/tmp/am-jni\.[a-zA-Z0-9]{6}$') { throw 'Unexpected remote test directory' }
try {
    & $adb @select push (Join-Path $run 'dex.zip') (Join-Path $native 'libam_apple_schedule.so') "$remote/"
    if ($LASTEXITCODE -ne 0) { throw 'JNI test push failed' }
    $results=@()
    foreach ($test in $tests) {
        $result=& $adb @select shell "CLASSPATH=$remote/dex.zip app_process /system/bin dev.amautomix.diagnostics.$test $remote/libam_apple_schedule.so"
        if ($LASTEXITCODE -ne 0 -or -not ($result -match '^PASS:')) { throw "Device JNI test failed: $test`n$result" }
        $results+=$result
    }
    $hashes=[ordered]@{}
    foreach ($source in $sources) { $hashes[$source]=(Get-FileHash -LiteralPath $source).Hash }
    [ordered]@{device=$target.hardware_serial;transport=$Transport;utc=[DateTime]::UtcNow.ToString('o');
        nativeSha256=(Get-FileHash (Join-Path $native 'libam_apple_schedule.so')).Hash;
        dexSha256=(Get-FileHash (Join-Path $run 'dex.zip')).Hash;sources=$hashes;results=$results} |
        ConvertTo-Json -Depth 6 | Set-Content (Join-Path $run 'result.json') -Encoding utf8
    $results
    "JNI evidence: $run/result.json"
} finally {
    & $adb @select shell rm -rf $remote
}
