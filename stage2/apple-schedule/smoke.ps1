param(
    [Parameter(Mandatory = $true)]
    [string] $Transport
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$stage = Split-Path -Parent $PSScriptRoot
$project = Split-Path -Parent $stage
$adb = Join-Path $project 'materials/tools/android/platform-tools/adb.exe'
$target = Get-Content (Join-Path $stage 'android/test-device.json') -Raw | ConvertFrom-Json
$select = @('-P', [string]$target.host_adb_server_port, '-s', $Transport)
if ((& $adb @select shell getprop ro.serialno).Trim() -ne $target.hardware_serial) {
    throw 'The connected transport is not the configured test device'
}

$build = Join-Path $stage 'build/apple-schedule'
$loader = Join-Path $build 'apple-schedule-smoke'
$library = Join-Path $build 'libam_apple_schedule.so'
if (!(Test-Path -LiteralPath $loader -PathType Leaf) -or
    !(Test-Path -LiteralPath $library -PathType Leaf)) {
    throw 'Build the native library and smoke executable first'
}

$tmp = (& $adb @select shell mktemp -d /data/local/tmp/am-apple-schedule.XXXXXX).Trim()
if ($tmp -notmatch '^/data/local/tmp/am-apple-schedule\.[a-zA-Z0-9]{6}$') {
    throw 'Unexpected device test directory'
}
try {
    & $adb @select push $library $loader "$tmp/"
    & $adb @select shell chmod 0755 "$tmp/apple-schedule-smoke"
    $result = & $adb @select shell "$tmp/apple-schedule-smoke"
    if (-not ($result -match '^PASS:')) { throw 'Unexpected smoke-test output' }
    @("Verified test device: $($target.hardware_serial)", $result) |
        Tee-Object -FilePath (Join-Path $stage 'evidence/apple-schedule-smoke.txt')
} finally {
    & $adb @select shell rm -f "$tmp/apple-schedule-smoke" "$tmp/libam_apple_schedule.so"
    & $adb @select shell rmdir $tmp
}
