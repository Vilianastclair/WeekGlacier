# WeekGlacier client

The Flutter app shares its calendar, sync and update workflows across Windows, macOS, Android, and iPhone. The native runners in `windows`, `macos`, `android`, and `ios` provide platform integrations.

For the Flutter version, platform tools and build commands, see [Build from source](../../README-EN.md#build-from-source). For the Windows EXE, see [Build the Windows x64 installer](../../tooling/windows-installer/README.md).

## Android preview

Build an ARM64 preview from the repository root in PowerShell. Choose a new APK path in an existing folder.

```powershell
.\tooling\scripts\build-android.ps1 -Preview -OutputApk 'C:\WG\work\WeekGlacier Android 体验版.apk'
```

Open the APK on Android 7 or later with ARM64 support. The launcher shows `WeekGlacier 体验版`. The preview has its own local data and sign-in state, runs alongside the regular app, and has no in-app updater.
