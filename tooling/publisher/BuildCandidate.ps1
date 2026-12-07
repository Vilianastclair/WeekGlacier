[CmdletBinding(DefaultParameterSetName = 'Build')]
param(
    [Parameter(Mandatory)][ValidateSet('windows-x64', 'android-arm64')][string]$Platform,
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory, ParameterSetName = 'Build')][string]$Output,
    [Parameter(Mandatory, ParameterSetName = 'Build')][ValidatePattern('^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')][string]$Version,
    [Parameter(Mandatory, ParameterSetName = 'Build')][ValidateRange(1, 2100000000)][int]$Build,
    [Parameter(Mandatory, ParameterSetName = 'Check')][switch]$CheckOnly,
    [string]$CourseAsset,
    [string]$SigningDirectory = $(
        $preferred = Join-Path $HOME '.weekglacier-secure/android-signing'
        $legacy = Join-Path $HOME '.weekglass-secure/android-signing'
        if ((Test-Path -LiteralPath $preferred) -or -not (Test-Path -LiteralPath $legacy)) { $preferred } else { $legacy }
    ),
    [Parameter(ParameterSetName = 'Build')][string]$LegacyInstaller,
    [Parameter(ParameterSetName = 'Build')][string]$SmokeEvidenceDirectory
)

$ErrorActionPreference = 'Stop'
$ReleaseCertificate = '278101b09e72862971fb85fd8dbb560a8639db3d2d4b5d6d2edff688fb9585a1'
$ReleaseUpdateKey = 'vukSlMLxWC+lZjX2higLCnPrgI1u9+Y5DIa6cS7PDLE='

function Invoke-BuildTool {
    param([string]$Tool, [string[]]$Arguments)
    & $Tool @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$([IO.Path]::GetFileName($Tool)) exited with code $LASTEXITCODE." }
}

function Assert-CandidateVersion {
    param([string]$Source, [string]$Platform, [string]$Version, [int]$Build)
    $expected = "$Version+$Build"
    $pubspec = Get-Content -LiteralPath (Join-Path $Source 'apps/client/pubspec.yaml') -Raw
    $versions = [regex]::Matches($pubspec, '(?m)^version:[ \t]*(\S+)[ \t]*\r?$')
    if ($versions.Count -ne 1 -or $versions[0].Groups[1].Value -cne $expected) {
        throw "The candidate source pubspec must specify exactly $expected."
    }
    if ($Platform -eq 'windows-x64') {
        foreach ($component in ($Version.Split('.') + @([string]$Build))) {
            if ($component.Length -gt 5 -or [int]$component -gt 65535) {
                throw 'Windows PE version components must be no greater than 65535.'
            }
        }
    }
    $protocol = Get-Content -LiteralPath (Join-Path $Source 'apps/client/lib/features/updates/update_protocol.dart') -Raw
    if ($protocol -cnotmatch "defaultValue:\s*'$([regex]::Escape($ReleaseUpdateKey))'") {
        throw 'The candidate source must retain the stable updater public key.'
    }
}

function Get-WindowsRuntimeTools {
    $pf86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
    $vswhere = Join-Path $pf86 'Microsoft Visual Studio/Installer/vswhere.exe'
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if (-not (Test-Path -LiteralPath $vswhere -PathType Leaf) -or
        -not (Test-Path -LiteralPath $compiler -PathType Leaf)) {
        throw 'Visual Studio Installer and the Windows x64 .NET Framework compiler are required.'
    }
    $components = @('Microsoft.VisualStudio.Component.VC.Tools.x86.x64', 'Microsoft.VisualStudio.Component.VC.ATL',
        'Microsoft.VisualStudio.Component.VC.CMake.Project')
    $installations = @(Invoke-BuildTool $vswhere (@('-products', '*', '-requires') + $components + @('-property', 'installationPath')))
    if ($installations.Count -eq 0) { throw 'Install the Visual Studio x64 C++ tools, ATL and CMake in the same installation.' }
    $crt = foreach ($installation in $installations) {
        $redist = Join-Path $installation 'VC/Redist/MSVC'
        if (-not (Test-Path -LiteralPath $redist -PathType Container)) { continue }
        $folder = Get-ChildItem -LiteralPath $redist -Directory | Where-Object Name -Match '^\d+\.\d+\.\d+$' |
            Sort-Object { [version]$_.Name } -Descending | ForEach-Object { Join-Path $_.FullName 'x64/Microsoft.VC143.CRT' } |
            Where-Object { Test-Path -LiteralPath (Join-Path $_ 'vcruntime140.dll') -PathType Leaf } | Select-Object -First 1
        if ($folder) { $folder; break }
    }
    if (-not $crt) { throw 'The Visual Studio x64 Microsoft VC143 redistributable DLLs are missing.' }
    $windowsSdk = Join-Path $pf86 'Windows Kits/10/Include/10.0.26100.0/um/Windows.h'
    if (-not (Test-Path -LiteralPath $windowsSdk -PathType Leaf)) { throw 'Windows SDK 10.0.26100.0 is required.' }
    if (-not (Test-Path -LiteralPath (Join-Path $env:JAVA_HOME 'bin/jlink.exe') -PathType Leaf)) {
        throw 'The pinned JDK jlink tool is required to bundle the Windows offline timetable parser.'
    }
    $nuget = Get-Command nuget.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
    $toolchainHome = if ($env:WEEKGLACIER_TOOLCHAIN_HOME) { $env:WEEKGLACIER_TOOLCHAIN_HOME }
        elseif ($env:WEEKGLASS_TOOLCHAIN_HOME) { $env:WEEKGLASS_TOOLCHAIN_HOME }
        elseif (Test-Path -LiteralPath 'C:\WeekGlacierToolchain') { 'C:\WeekGlacierToolchain' }
        elseif (Test-Path -LiteralPath 'C:\WeekGlassToolchain') { 'C:\WeekGlassToolchain' }
        else { 'C:\WeekGlacierToolchain' }
    if (-not $nuget) { $nuget = Join-Path $toolchainHome 'nuget/5.10.0/nuget.exe' }
    if (-not (Test-Path -LiteralPath $nuget -PathType Leaf)) {
        throw 'NuGet CLI is required by the Windows WebView plugin. Install the pinned 5.10.0 executable under the WeekGlacier toolchain or provide NuGet on PATH.'
    }
    return @{ Crt = $crt; NuGet = $nuget }
}

function Get-SourceCourseAsset {
    param([string]$Source, [string]$CourseAsset)
    $parser = Join-Path $Source 'tooling/course_adapter_engine'
    $prepare = Get-Content -LiteralPath (Join-Path $parser 'prepare.py') -Raw
    $pin = [regex]::Match($prepare, '(?m)^PIN\s*=\s*"([a-f0-9]{40})"')
    if (-not $pin.Success) { throw 'The source timetable parser has no pinned CourseAdapter revision.' }
    $revision = $pin.Groups[1].Value
    $name = 'CourseAdapter-' + $revision.Substring(0, 7) + '.zip'
    $target = Join-Path $parser $name
    if (Test-Path -LiteralPath $target -PathType Leaf) { return @{ Path = $target; Destination = $null } }
    if (-not $CourseAsset) {
        $local = Join-Path $PSScriptRoot "../../../tooling/course_adapter_engine/$name"
        $cache = Join-Path $HOME ".cache/weekglacier-courseadapter/upstream/$revision.zip"
        $legacyCache = Join-Path $HOME ".cache/weekglass-courseadapter/upstream/$revision.zip"
        if (Test-Path -LiteralPath $local -PathType Leaf) { $CourseAsset = $local }
        elseif (Test-Path -LiteralPath $cache -PathType Leaf) { return @{ Path = $cache; Destination = $null } }
        elseif (Test-Path -LiteralPath $legacyCache -PathType Leaf) { return @{ Path = $legacyCache; Destination = $null } }
        else { throw "Provide the pinned timetable parser archive $name with -CourseAsset." }
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $file = (Get-Item -LiteralPath $CourseAsset -ErrorAction Stop).FullName
    $archive = [IO.Compression.ZipFile]::OpenRead($file)
    try {
        if (-not $archive.GetEntry("CourseAdapter-$revision/LICENSE")) {
            throw "The timetable parser archive must contain the pinned CourseAdapter revision $revision."
        }
    } finally { $archive.Dispose() }
    return @{ Path = $file; Destination = $target }
}

function Assert-WindowsBinary {
    param([string]$Path, [string]$Version, [int]$Build)
    $info = [Diagnostics.FileVersionInfo]::GetVersionInfo($Path)
    $numeric = '{0}.{1}.{2}.{3}' -f $info.FileMajorPart, $info.FileMinorPart, $info.FileBuildPart, $info.FilePrivatePart
    if ($info.ProductName -cne 'WeekGlacier' -or $info.ProductVersion -cne "$Version+$Build" -or $numeric -cne "$Version.$Build") {
        throw "Incorrect WeekGlacier product or embedded version in $([IO.Path]::GetFileName($Path))."
    }
    $reader = [IO.BinaryReader]::new([IO.File]::OpenRead($Path))
    try {
        $reader.BaseStream.Position = 0x3c
        $reader.BaseStream.Position = $reader.ReadInt32()
        if ($reader.ReadUInt32() -ne 0x00004550 -or $reader.ReadUInt16() -ne 0x8664) {
            throw "Expected a Windows x64 executable: $([IO.Path]::GetFileName($Path))."
        }
    } finally { $reader.Dispose() }
}

function Assert-AndroidMetadata {
    param([string]$Badging, [string]$Manifest, [string]$Permissions, [string[]]$LibraryNames, [string]$Version, [int]$Build)
    $package = [regex]::Match($Badging, "(?m)^package: name='com\.viliana\.weekglacier' versionCode='(\d+)' versionName='([^']+)'")
    $hasLauncher = ($Badging -match '(?m)^launchable-activity:') -or ($Manifest -match 'android\.intent\.category\.LAUNCHER')
    if (-not $package.Success -or $package.Groups[1].Value -cne "$Build" -or $package.Groups[2].Value -cne $Version -or
        $Badging -notmatch "(?m)^sdkVersion:'24'" -or $Badging -notmatch "(?m)^targetSdkVersion:'36'" -or
        -not $hasLauncher) {
        throw "Unexpected Android package, version, SDK or launch activity; expected com.viliana.weekglacier $Version+$Build, minimum API 24 and target API 36."
    }
    foreach ($attribute in @('allowBackup', 'usesCleartextTraffic')) {
        if ($Manifest -notmatch "(?m)^[ \t]*A: android:$attribute\([^)]*\)=(?:false\b|\(type 0x12\)0x0\b)") {
            throw "The Android release manifest must explicitly disable $attribute."
        }
    }
    $debuggable = [regex]::Match($Manifest, '(?m)^[ \t]*A: android:debuggable\([^)]*\)=([^\r\n]+)')
    if ($debuggable.Success -and $debuggable.Groups[1].Value -notmatch '^(?:false\b|\(type 0x12\)0x0\b)') {
        throw 'The Android release APK must not be debuggable.'
    }
    if ($Permissions -notmatch "(?m)^uses-permission: name='android\.permission\.REQUEST_INSTALL_PACKAGES'") {
        throw 'The Android package is missing the permission used to hand off app updates to the installer.'
    }
    if ($LibraryNames -cnotcontains 'lib/arm64-v8a/libapp.so' -or $LibraryNames -cnotcontains 'lib/arm64-v8a/libflutter.so' -or
        @($LibraryNames | Where-Object { $_ -cnotmatch '^lib/arm64-v8a/' }).Count -ne 0) {
        throw 'The Android APK must contain the ARM64 Flutter runtime and no other native ABI.'
    }
}

function Test-AndroidArtifact {
    param([string]$Apk, [string]$BuildTools, [string]$Version, [int]$Build)
    $signer = Join-Path $BuildTools 'apksigner.bat'
    $aapt = Join-Path $BuildTools 'aapt.exe'
    $signed = Assert-WeekGlacierApkSigning $signer $Apk Bridge
    if ($signed.currentCertificateSha256 -cne $ReleaseCertificate) { throw 'The Android bridge signer differs from the released certificate.' }
    foreach ($sdkRange in @(@('--min-sdk-version', '24', '--max-sdk-version', '32'), @('--min-sdk-version', '33'))) {
        $result = Invoke-WeekGlacierAndroidSigningTool $signer (@('verify', '--verbose', '--print-certs') + $sdkRange + @($Apk))
        if ((Get-WeekGlacierApkSignerDigest $result.text) -cne $ReleaseCertificate) {
            throw 'The Android APK uses a different signer on a supported OS range.'
        }
    }
    $null = Invoke-BuildTool (Join-Path $BuildTools 'zipalign.exe') @('-c', '-P', '16', '4', $Apk)
    $badging = (Invoke-BuildTool $aapt @('dump', 'badging', $Apk)) -join "`n"
    $manifest = (Invoke-BuildTool $aapt @('dump', 'xmltree', $Apk, 'AndroidManifest.xml')) -join "`n"
    $permissions = (Invoke-BuildTool $aapt @('dump', 'permissions', $Apk)) -join "`n"
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($Apk)
    try { $libraries = @($zip.Entries.FullName | Where-Object { $_ -cmatch '^lib/[^/]+/[^/]+\.so$' }) }
    finally { $zip.Dispose() }
    Assert-AndroidMetadata $badging $manifest $permissions $libraries $Version $Build
    Write-Host "Verified Android $Version+$Build, ARM64, 16 KB alignment and unchanged Bridge certificate on API 24 and later."
}

function Invoke-CandidateBuild {
    $sourceRoot = (Resolve-Path -LiteralPath $Source).Path
    . (Join-Path $sourceRoot 'tooling/env.ps1')
    $pythonVersion = (Invoke-BuildTool 'python' @('--version')) -join ' '
    $pythonMatch = [regex]::Match($pythonVersion, 'Python (\d+\.\d+(?:\.\d+)?)')
    if (-not $pythonMatch.Success -or [version]$pythonMatch.Groups[1].Value -lt [version]'3.9') { throw 'Python 3.9 or later is required.' }
    $flutterInfo = Get-Content -LiteralPath (Join-Path $env:FLUTTER_ROOT 'bin/cache/flutter.version.json') -Raw | ConvertFrom-Json
    if ($flutterInfo.frameworkVersion -cne $VersionConfig.flutter.version -or $flutterInfo.dartSdkVersion -cne $VersionConfig.flutter.dart) {
        throw "The source requires Flutter $($VersionConfig.flutter.version) and Dart $($VersionConfig.flutter.dart)."
    }
    $jdkRelease = Get-Content -LiteralPath (Join-Path $env:JAVA_HOME 'release') -Raw
    if ($jdkRelease -cnotmatch "(?m)^JAVA_VERSION=`"$([regex]::Escape($VersionConfig.java.version))`"\r?$") {
        throw "The source requires JDK $($VersionConfig.java.version)."
    }
    $asset = Get-SourceCourseAsset $sourceRoot $CourseAsset
    if ($Platform -eq 'windows-x64') {
        $windowsTools = Get-WindowsRuntimeTools
        foreach ($tool in @('build-windows.ps1', 'package-windows-installer.ps1')) {
            $null = Get-Item -LiteralPath (Join-Path $sourceRoot "tooling/scripts/$tool")
        }
    } else {
        $tools = Join-Path $env:ANDROID_HOME "build-tools/$($VersionConfig.android.buildTools)"
        foreach ($file in @("build-tools/$($VersionConfig.android.buildTools)/aapt.exe", "build-tools/$($VersionConfig.android.buildTools)/apksigner.bat",
            "build-tools/$($VersionConfig.android.buildTools)/zipalign.exe", 'platforms/android-35/android.jar',
            "platforms/$($VersionConfig.android.platform)/android.jar", 'ndk/28.2.13676358/source.properties')) {
            if (-not (Test-Path -LiteralPath (Join-Path $env:ANDROID_HOME $file) -PathType Leaf)) {
                throw "Missing Android toolchain file: $file"
            }
        }
        $null = Get-Item -LiteralPath (Join-Path $sourceRoot 'tooling/scripts/build-android.ps1')
        . (Join-Path $sourceRoot 'tooling/scripts/android-apk-signing.ps1')
        if ((Get-WeekGlacierAndroidSigningPolicy).legacyCertificateSha256 -cne $ReleaseCertificate) {
            throw 'The source Android Bridge identity differs from the released certificate.'
        }
        $signingPath = (Resolve-Path -LiteralPath $SigningDirectory).Path
        if ($signingPath -eq $sourceRoot -or $signingPath.StartsWith("$sourceRoot\", [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Keep Android signing inputs outside the source worktree.'
        }
        $null = Get-WeekGlacierAndroidSigningFiles $signingPath Bridge
    }
    if ($CheckOnly) {
        Write-Host "$Platform toolchain and configured inputs are available."
        return
    }

    Assert-CandidateVersion $sourceRoot $Platform $Version $Build
    $outputFolder = Get-Item -LiteralPath $Output
    if (-not $outputFolder.PSIsContainer -or ($outputFolder.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        @(Get-ChildItem -LiteralPath $outputFolder.FullName -Force).Count -ne 0) {
        throw 'Provide an existing empty output directory.'
    }
    $stage = Join-Path $outputFolder.FullName ('.weekglacier-build-' + [guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $stage
    $assetCopied = $false
    Push-Location -LiteralPath $sourceRoot
    try {
        if ($asset.Destination) {
            [IO.File]::Copy($asset.Path, $asset.Destination, $false)
            $assetCopied = $true
        }
        $windowsPowerShell = Join-Path $env:WINDIR 'System32/WindowsPowerShell/v1.0/powershell.exe'
        $scriptArgs = @('-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File')
        if ($Platform -eq 'windows-x64') {
            $env:PATH = "$([IO.Path]::GetDirectoryName($windowsTools.NuGet));$env:PATH"
            Invoke-BuildTool $windowsPowerShell ($scriptArgs + @((Join-Path $sourceRoot 'tooling/scripts/build-windows.ps1')))
            $built = Join-Path $sourceRoot 'apps/client/build/windows/x64/runner/Release'
            $runtime = Join-Path $stage "WeekGlacier-Windows-x64-$Version"
            [void](New-Item -ItemType Directory -Path $runtime)
            foreach ($file in (Get-ChildItem -LiteralPath $built -Force)) {
                Copy-Item -LiteralPath $file.FullName -Destination $runtime -Recurse
            }
            Copy-Item -Path (Join-Path $windowsTools.Crt '*.dll') -Destination $runtime
            Push-Location -LiteralPath (Join-Path $sourceRoot 'apps/client')
            try { Invoke-BuildTool 'dart' @('compile', 'exe', 'tool/update_helper.dart', '-o', (Join-Path $runtime 'weekglacier_updater.exe')) }
            finally { Pop-Location }

            Assert-WindowsBinary (Join-Path $runtime 'weekglacier.exe') $Version $Build
            foreach ($file in @('engine.jar', 'runtime/bin/java.exe', 'runtime/lib/modules', 'parser.policy', 'OpenJDK.txt')) {
                if (-not (Test-Path -LiteralPath (Join-Path $runtime "data/course_adapter/$file") -PathType Leaf)) {
                    throw "The Windows offline timetable parser is incomplete: $file"
                }
            }
            $smokeDirectory = Join-Path $stage 'smoke'
            if ($SmokeEvidenceDirectory) {
                $smokeDirectory = (Get-Item -LiteralPath $SmokeEvidenceDirectory).FullName
                if (-not (Test-Path -LiteralPath $smokeDirectory -PathType Container) -or
                    @(Get-ChildItem -LiteralPath $smokeDirectory -Force).Count -ne 0) {
                    throw 'Provide an existing empty directory for Windows installer smoke evidence.'
                }
            }
            $installerArgs = $scriptArgs + @((Join-Path $sourceRoot 'tooling/scripts/package-windows-installer.ps1'),
                '-PackageDirectory', $runtime, '-OutputDirectory', $stage, '-SmokeArtifactDirectory', $smokeDirectory)
            if ($LegacyInstaller) {
                $installerArgs += @('-LegacyInstaller', (Resolve-Path -LiteralPath $LegacyInstaller).Path)
            }
            Invoke-BuildTool $windowsPowerShell $installerArgs
            $installer = Join-Path $stage "WeekGlacier-Setup-$Version-Windows-x64.exe"
            Assert-WindowsBinary $installer $Version $Build
            if ((Get-AuthenticodeSignature -LiteralPath $installer).Status -ne 'NotSigned') {
                throw 'The final Windows installer does not match the current unsigned Authenticode policy.'
            }
            Write-Host "Verified Windows x64 installer $Version+$Build, package smoke test and unchanged Authenticode status."
            Move-Item -LiteralPath $runtime, $installer -Destination $outputFolder.FullName
        } else {
            $apk = Join-Path $stage "WeekGlacier-Android-$Version-arm64.apk"
            Invoke-BuildTool $windowsPowerShell ($scriptArgs + @((Join-Path $sourceRoot 'tooling/scripts/build-android.ps1'),
                '-SigningMode', 'Bridge', '-SigningDirectory', $signingPath, '-OutputApk', $apk))
            Test-AndroidArtifact $apk $tools $Version $Build
            Move-Item -LiteralPath $apk -Destination $outputFolder.FullName
        }
    } finally {
        Pop-Location
        if ($assetCopied) { Remove-Item -LiteralPath $asset.Destination }
        if ((Split-Path -Parent ([IO.Path]::GetFullPath($stage))) -eq $outputFolder.FullName) {
            Remove-Item -LiteralPath $stage -Recurse -Force
        }
    }
}

if ($MyInvocation.InvocationName -ne '.') { Invoke-CandidateBuild }
