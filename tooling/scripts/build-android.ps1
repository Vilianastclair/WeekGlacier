param(
    [ValidateSet('Development', 'Bridge', 'Production')]
    [string]$SigningMode = 'Development',
    [string]$OutputApk,
    [string]$SigningDirectory,
    [switch]$Preview
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
. (Join-Path $ProjectRoot 'tooling\env.ps1')
. (Join-Path $PSScriptRoot 'android-apk-signing.ps1')
if (-not $SigningDirectory) {
    $glacierSigningDir = Join-Path $HOME '.weekglacier-secure/android-signing'
    $legacySigningDir = Join-Path $HOME '.weekglass-secure/android-signing'
    $SigningDirectory = if ((Test-Path -LiteralPath $glacierSigningDir -PathType Container) -or
        -not (Test-Path -LiteralPath $legacySigningDir -PathType Container)) {
        $glacierSigningDir
    } else {
        $legacySigningDir
    }
}
$client = Join-Path $ProjectRoot 'apps/client'
$builtApk = Join-Path $client 'build/app/outputs/flutter-apk/app-release.apk'
$signed = $SigningMode -ne 'Development'
if ($Preview -and $signed) { throw '-Preview uses the development signer and cannot be combined with Bridge or Production.' }
if ($signed -or $Preview) {
    if (-not $OutputApk) { throw 'Signed and preview builds require an explicit -OutputApk.' }
    $OutputApk = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputApk)
    if ($OutputApk -eq $builtApk -or [IO.Path]::GetExtension($OutputApk) -ne '.apk' -or
        -not (Test-Path -LiteralPath (Split-Path -Parent $OutputApk) -PathType Container) -or
        (Test-Path -LiteralPath $OutputApk)) {
        throw 'Choose a new APK file in an existing directory, separate from Flutter build outputs.'
    }
} elseif ($OutputApk) {
    throw '-OutputApk applies to Bridge, Production or Preview builds; development builds keep the Flutter output path.'
}
if ($signed) {
    $SigningDirectory = (Resolve-Path -LiteralPath $SigningDirectory).Path
    if ($SigningDirectory -eq $ProjectRoot -or
        $SigningDirectory.StartsWith("$ProjectRoot\", [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Keep Android signing inputs outside the source tree.'
    }
    $signingFiles = Get-WeekGlacierAndroidSigningFiles $SigningDirectory $SigningMode
}

Push-Location -LiteralPath $client
try {
    & flutter test test/update_version_test.dart
    if ($LASTEXITCODE -ne 0) { throw 'The updater version must match pubspec before packaging.' }
    $flutterArgs = @('build', 'apk', '--release')
    if ($signed) { $flutterArgs += @('--android-project-arg', 'weekglacierUnsignedRelease=true') }
    if ($Preview) { $flutterArgs += @('--target-platform', 'android-arm64', '--dart-define=WEEKGLACIER_ANDROID_PREVIEW=true') }
    & flutter @flutterArgs
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $builtApk -PathType Leaf)) {
        throw 'Flutter did not complete the Android APK build.'
    }
    if ($signed) {
        $verified = New-WeekGlacierSignedApk $builtApk $OutputApk $SigningMode $signingFiles
        Write-Host "$SigningMode APK: $OutputApk (verified signer SHA-256: $($verified.currentCertificateSha256))" -ForegroundColor Green
    } elseif ($Preview) {
        $buildTools = Join-Path $env:ANDROID_HOME "build-tools/$($VersionConfig.android.buildTools)"
        $badging = (& (Join-Path $buildTools 'aapt.exe') dump badging $builtApk) -join "`n"
        if ($LASTEXITCODE -ne 0 -or $badging -notmatch "(?m)^package: name='com\.viliana\.weekglacier\.preview' " -or
            $badging -notmatch "(?m)^native-code: 'arm64-v8a'\s*$") {
            throw 'The APK must use the preview package ID and contain only ARM64 native code.'
        }
        Copy-Item -LiteralPath $builtApk -Destination $OutputApk
        Write-Host "Preview APK: $OutputApk" -ForegroundColor Green
    } else {
        Write-Host "Development APK: $builtApk" -ForegroundColor Green
    }
} finally {
    Pop-Location
}
