param([string]$SdkRoot = "$env:LOCALAPPDATA\Android\Sdk", [switch]$WithEmulator,
      [string]$Python = "$PSScriptRoot\..\.venv\Scripts\python.exe")
$ErrorActionPreference='Stop'
$arguments=@("$PSScriptRoot\install_android_sdk.py", '--sdk-root', $SdkRoot)
if ($WithEmulator) { $arguments+='--emulator' }
& $Python @arguments
if ($LASTEXITCODE -ne 0) {throw 'Verified Android SDK installation failed'}
Write-Host "Android SDK ready: $SdkRoot"
