param(
    [string]$Python = "$PSScriptRoot\..\.venv\Scripts\python.exe",
    [string]$ISCC = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    [switch]$SkipYoutubeNetwork,
    [switch]$BuildOnly
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath "$PSScriptRoot\..").Path
Push-Location -LiteralPath $projectRoot
$previousOnefile = $env:SYNCPLAYER_ONEFILE
$previousExe = $env:SYNCPLAYER_EXE
$previousYoutubeSkip = $env:SYNCPLAYER_SKIP_YOUTUBE_NETWORK
try {
    $env:SYNCPLAYER_SKIP_YOUTUBE_NETWORK = if ($SkipYoutubeNetwork) { '1' } else { '0' }
    @{youtube_live_checks_skipped=[bool]$SkipYoutubeNetwork; reason=if ($SkipYoutubeNetwork) {'YouTube live work deferred by user after external playback error 150; no TLS verification bypassed.'} else {''}} | ConvertTo-Json | Set-Content -LiteralPath qa\build-network-validation.json -Encoding utf8
    if (!(Test-Path -LiteralPath $ISCC)) { throw 'Inno Setup compiler not found. Install Inno Setup or pass -ISCC.' }
    foreach ($runtime in @('libmpv-2.dll')) {
        if (!(Test-Path -LiteralPath "runtime\$runtime")) { throw "Missing runtime/$runtime; restore the pinned runtime before building." }
    }
    $releaseNames = & $Python scripts/release_names.py | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read release filenames.' }
    $version = $releaseNames.version
    if (!(Test-Path -LiteralPath 'qa/ویدئوی آزمایشی.avi')) {
        & $Python scripts\make_test_video.py
        if ($LASTEXITCODE -ne 0) { throw 'Media fixture generation failed.' }
    }
    & $Python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
    & $Python scripts\smoke_pointer_controls.py
    if ($LASTEXITCODE -ne 0) { throw 'Pointer-controls acceptance failed.' }
    & $Python scripts\verify_premium_ui.py
    if ($LASTEXITCODE -ne 0) { throw 'Premium UI and track-menu acceptance failed.' }
    & $Python scripts\verify_ui_regressions.py
    if ($LASTEXITCODE -ne 0) { throw 'Room menus, chat and overlay regression acceptance failed.' }
    & $Python scripts\verify_hover.py
    if ($LASTEXITCODE -ne 0) { throw 'Hover legibility acceptance failed.' }
    & $Python scripts\verify_subtitle_face.py
    if ($LASTEXITCODE -ne 0) { throw 'Lalezar stroke/fill acceptance failed.' }
    & $Python scripts\verify_subtitles.py
    if ($LASTEXITCODE -ne 0) { throw 'RTL subtitle and dragging acceptance failed.' }
    & $Python scripts\verify_subtitle_bounds.py
    if ($LASTEXITCODE -ne 0) { throw 'Picture bounds and subtitle/control exclusion acceptance failed.' }
    & $Python scripts\verify_ui_18.py
    if ($LASTEXITCODE -ne 0) { throw 'English UI, subtitle order and wheel acceptance failed.' }
    & $Python scripts\verify_clean_ui.py
    if ($LASTEXITCODE -ne 0) { throw 'Focused commands, themed room controls and bilingual layout acceptance failed.' }
    & $Python scripts\verify_ui_19.py
    if ($LASTEXITCODE -ne 0) { throw 'Bilingual UI, protected identity and native notification acceptance failed.' }
    & $Python scripts\verify_rtc_probe.py
    if ($LASTEXITCODE -ne 0) { throw 'Real WebRTC synthetic-audio acceptance failed.' }
    & $Python scripts\verify_notifications.py
    if ($LASTEXITCODE -ne 0) { throw 'Notification layout and pending-request cancellation failed.' }
    & $Python scripts\verify_settings_controls.py
    if ($LASTEXITCODE -ne 0) { throw 'Settings, mute slider, subtitle menu and rapid-click acceptance failed.' }
    & $Python scripts\verify_close.py
    if ($LASTEXITCODE -ne 0) { throw 'Native window close acceptance failed.' }
    & $Python scripts\verify_youtube_bridge.py
    if ($LASTEXITCODE -ne 0) { throw 'Offline WebChannel acceptance failed.' }
    if (!$SkipYoutubeNetwork) {
        & $Python scripts\smoke_youtube_room.py
        if ($LASTEXITCODE -ne 0) { throw 'Two-client YouTube streaming/sync acceptance failed.' }
    } else { Write-Host 'SKIP: external YouTube live test; see qa/build-network-validation.json' }
    & $Python scripts\verify_quality_variants.py
    if ($LASTEXITCODE -ne 0) { throw 'Different-quality duration matching acceptance failed.' }
    & $Python scripts\smoke_http_room.py
    if ($LASTEXITCODE -ne 0) { throw 'Two-client HTTP buffering/sync acceptance failed.' }
    & $Python scripts\collect_licenses.py
    if ($LASTEXITCODE -ne 0) { throw 'License collection failed.' }
    & $Python scripts\make_icon.py
    if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed.' }
    if (!(Get-ChildItem -LiteralPath qa -Filter '*.avi')) {
        & $Python scripts\make_test_video.py
        if ($LASTEXITCODE -ne 0) { throw 'Media fixture generation failed.' }
    }
    $releaseDirectory = Join-Path $projectRoot "dist\SyncPlayer-$version"
    $appDirectory = Join-Path $releaseDirectory 'SyncPlayer'
    $env:SYNCPLAYER_ONEFILE = '0'
    & $Python -m PyInstaller --noconfirm --distpath $releaseDirectory SyncPlayer.spec
    if ($LASTEXITCODE -ne 0) { throw 'Directory build failed.' }
    $env:SYNCPLAYER_EXE = Join-Path $appDirectory 'SyncPlayer.exe'
    if (Test-Path -LiteralPath (Join-Path $appDirectory '_internal\icuuc.dll')) { throw 'Incompatible ICU DLL was bundled.' }
    & $Python scripts\verify_tls_runtime.py
    if ($LASTEXITCODE -ne 0) { throw 'Packaged TLS runtime check failed.' }
    & $Python scripts\verify_voice_lan_package.py
    if ($LASTEXITCODE -ne 0) { throw 'Packaged voice/LAN check failed.' }
    if (!$SkipYoutubeNetwork) {
        & $Python scripts\verify_youtube_runtime.py
        if ($LASTEXITCODE -ne 0) { throw 'Packaged YouTube streaming check failed.' }
    }
    & $Python scripts\verify_http_runtime.py
    if ($LASTEXITCODE -ne 0) { throw 'Packaged HTTP streaming check failed.' }
    Copy-Item -LiteralPath README.fa.md -Destination (Join-Path $appDirectory 'README.fa.md')
    Copy-Item -LiteralPath LICENSE -Destination (Join-Path $appDirectory 'LICENSE')
    New-Item -ItemType Directory -Path (Join-Path $appDirectory 'qa') -Force | Out-Null
    Copy-Item -LiteralPath "qa/RELEASE-$version.fa.md" -Destination (Join-Path $appDirectory "qa/RELEASE-$version.fa.md")

    $distDirectory = Join-Path $projectRoot 'dist'
    $env:SYNCPLAYER_ONEFILE = '1'
    & $Python -m PyInstaller --noconfirm --workpath build\portable --distpath $distDirectory SyncPlayer.spec
    if ($LASTEXITCODE -ne 0) { throw 'Single-file build failed.' }
    $env:SYNCPLAYER_PORTABLE = Join-Path $distDirectory $releaseNames.portable
    & $Python scripts\verify_portable.py
    if ($LASTEXITCODE -ne 0) { throw 'Single-file acceptance failed; release not published.' }

    & $ISCC /Qp "/DAppVersion=$version" "/DPayloadDir=$appDirectory" "/DOutputPath=$distDirectory" "/DSetupName=$($releaseNames.setup)" scripts\installer.iss
    if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed.' }
    $env:SYNCPLAYER_SETUP = Join-Path $distDirectory ($releaseNames.setup + '.exe')
    & $Python scripts\verify_installer.py
    if ($LASTEXITCODE -ne 0) { throw 'Install/uninstall acceptance failed; release not published.' }

    if ($BuildOnly) {
        Write-Host 'Verified Windows artifacts are ready in dist.'
        return
    }
    & $Python scripts\package_source.py
    if ($LASTEXITCODE -ne 0) { throw 'Release packaging/publication failed.' }
    Write-Host 'Published versioned Sync Player clients and release archives.'
    Get-Content -LiteralPath deploy\UPDATE-COMMAND.txt
} finally {
    $env:SYNCPLAYER_ONEFILE = $previousOnefile
    $env:SYNCPLAYER_EXE = $previousExe
    $env:SYNCPLAYER_SKIP_YOUTUBE_NETWORK = $previousYoutubeSkip
    Pop-Location
}
