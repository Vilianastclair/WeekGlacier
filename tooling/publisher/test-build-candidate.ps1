$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'BuildCandidate.ps1') -Platform android-arm64 -Source $PSScriptRoot -CheckOnly

function Assert-Rejects {
    param([scriptblock]$Action, [string]$Message)
    try { & $Action }
    catch {
        if ($_.Exception.Message -like "*$Message*") { return }
        throw
    }
    throw "Expected rejection: $Message"
}

$badging = @'
package: name='com.viliana.weekglacier' versionCode='56' versionName='0.22.7' platformBuildVersionName='16'
sdkVersion:'24'
targetSdkVersion:'36'
launchable-activity: name='com.viliana.weekglacier.MainActivity'
'@
$manifest = @'
    A: android:allowBackup(0x01010280)=(type 0x12)0x0
    A: android:usesCleartextTraffic(0x010104ec)=false
'@
$permissions = "uses-permission: name='android.permission.REQUEST_INSTALL_PACKAGES'"
$libraries = @('lib/arm64-v8a/libapp.so', 'lib/arm64-v8a/libflutter.so')
Assert-AndroidMetadata $badging $manifest $permissions $libraries '0.22.7' 56
Assert-Rejects { Assert-AndroidMetadata $badging $manifest $permissions $libraries '0.22.7' 57 } 'Unexpected Android package'
Assert-Rejects { Assert-AndroidMetadata ($badging.Replace('com.viliana.weekglacier', 'com.example.test')) $manifest $permissions $libraries '0.22.7' 56 } 'Unexpected Android package'
Assert-Rejects { Assert-AndroidMetadata ($badging.Replace('com.viliana.weekglacier', 'com.viliana.weekglass')) $manifest $permissions $libraries '0.22.7' 56 } 'Unexpected Android package'
Assert-Rejects { Assert-AndroidMetadata ($badging.Replace("targetSdkVersion:'36'", "targetSdkVersion:'35'")) $manifest $permissions $libraries '0.22.7' 56 } 'Unexpected Android package'
Assert-Rejects { Assert-AndroidMetadata $badging ($manifest.Replace('=(type 0x12)0x0', '=true')) $permissions $libraries '0.22.7' 56 } 'disable allowBackup'
Assert-Rejects { Assert-AndroidMetadata $badging ($manifest + "`n    A: android:debuggable(0x0101000f)=(type 0x12)0xffffffff") $permissions $libraries '0.22.7' 56 } 'must not be debuggable'
Assert-Rejects { Assert-AndroidMetadata $badging $manifest '' $libraries '0.22.7' 56 } 'missing the permission'
Assert-Rejects { Assert-AndroidMetadata $badging $manifest $permissions @($libraries[0]) '0.22.7' 56 } 'ARM64 Flutter runtime'
Assert-Rejects { Assert-AndroidMetadata $badging $manifest $permissions ($libraries + 'lib/x86_64/libapp.so') '0.22.7' 56 } 'no other native ABI'

$scratchRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\', '/')
$scratch = [IO.Path]::GetFullPath((Join-Path $scratchRoot ('weekglacier-publisher-test-' + [guid]::NewGuid().ToString('N'))))
if ((Split-Path -Parent $scratch) -ne $scratchRoot) { throw 'Invalid candidate test directory.' }
try {
    $updates = Join-Path $scratch 'apps/client/lib/features/updates'
    $null = New-Item -ItemType Directory -Path $updates
    $pubspec = Join-Path $scratch 'apps/client/pubspec.yaml'
    $protocol = Join-Path $updates 'update_protocol.dart'
    Set-Content -LiteralPath $pubspec -Value "name: weekglacier`r`nversion: 0.22.7+56"
    Set-Content -LiteralPath $protocol -Value "defaultValue: '$ReleaseUpdateKey',"
    Assert-CandidateVersion $scratch 'windows-x64' '0.22.7' 56
    Assert-Rejects { Assert-CandidateVersion $scratch 'windows-x64' '0.22.7' 57 } 'must specify exactly 0.22.7+57'
    Set-Content -LiteralPath $pubspec -Value 'version: 0.22.7+65536'
    Assert-Rejects { Assert-CandidateVersion $scratch 'windows-x64' '0.22.7' 65536 } 'Windows PE version components'
    Set-Content -LiteralPath $protocol -Value "defaultValue: 'other',"
    Assert-Rejects { Assert-CandidateVersion $scratch 'android-arm64' '0.22.7' 65536 } 'retain the stable updater public key'
} finally {
    if (Test-Path -LiteralPath $scratch) { Remove-Item -LiteralPath $scratch -Recurse -Force }
}

Write-Host 'Candidate version and APK negative-path checks passed.'
