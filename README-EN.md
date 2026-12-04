# WeekGlacier

**Plan every day with clarity**

WeekGlacier is a local-first weekly calendar for Windows, macOS, Android, and iPhone. Keep classes, appointments, and focus blocks in one calm weekly grid. Plan offline without an account.

![WeekGlacier desktop interface](docs/assets/weekglacier-preview.webp)

- [Download the Windows x64 installer](https://cloud.viliana.cn/download/windows)
- [Download for macOS (Apple silicon or Intel)](https://cloud.viliana.cn/download/macos)
- [Download the Android ARM64 APK](https://cloud.viliana.cn/download/WeekGlacier-Android-arm64.apk)
- [Download the iPhone preview (personal signing required)](https://cloud.viliana.cn/download/ios)

[GitHub releases](https://github.com/Vilianastclair/WeekGlacier/releases) | [Website](https://cloud.viliana.cn/) | [简体中文](README.md)

**Windows:** Run the EXE installer. Check for updates under Settings → Software and notifications. When the download is ready, choose whether to restart.

**macOS:** Open the DMG and drag WeekGlacier to Applications. Future updates install from the app. This release is not notarized by Apple. If macOS cannot verify the developer on first launch, use [Apple’s instructions](https://support.apple.com/en-us/102445) to allow WeekGlacier.

**Android:** Open the APK to install. Get updates under Settings → Software Update. After verification, WeekGlacier opens the system installer in the foreground so you can confirm installation.

**iPhone preview:** Sign and install the IPA with your Apple Account on a computer. Free signatures last seven days. It supports cloud sync for events, imported courses, and teaching weeks with your desktop and Android devices.

## Plan your week

- **Make time by dragging on the calendar:** Drag directly on the grid to create or resize events, view overlapping blocks in parallel lanes, create weekly/biweekly/monthly series with batch editing, and undo or redo changes with keyboard shortcuts.
- **Liquid glass with six cohesive themes:** Switch between Moonstone, Glacier Teal, Amethyst, Rose Quartz, Graphite, and Champagne in light or dark mode, with matching system app icons synced automatically.
- **Pinch the time axis on your phone:** Pinch inward to fit the day or spread vertically for detail. Your display scale is remembered on this device.
- **Set your visible hours:** Changing wake and sleep times clips the calendar view without modifying saved events. Both times sync across devices on a compatible server.
- **Bring in your timetable and calendars:** Choose your school, sign in to its academic portal, open your personal timetable, and confirm before importing. Wuhan University has a dedicated flow, alongside 700+ university portals including Zhengfang, Qiangzhi, and URP. Windows and macOS also support on-device timetable image OCR. Import or export ICS, CSV, and JSON, or export an ink-saving A4 weekly PDF.
- **Keep your calendar on your device:** Local planning is completely free and offline-first. To sync across devices, choose the paid WeekGlacier Cloud service or [use your own server for free](server/README.md).

## Use WeekGlacier Cloud

Open **Settings → Cloud services → Subscribe to cloud** to buy a plan in your browser. Then return to Cloud services and sign in with the same account. Sync starts after you confirm the calendar merge. Plans cost ¥1.00 for 30 days or ¥9.99 for 365 days, paid once with WeChat Pay. Neither plan renews automatically.

Visit [your cloud account](https://cloud.viliana.cn/account) to manage orders, devices, and account security. When your subscription ends, cloud sync pauses and your local calendar keeps working. You can export your cloud calendar from the account site.

## Build from source

Check out the source tag for the release you want to build: [Windows 1.0.2](https://github.com/Vilianastclair/WeekGlacier/tree/v1.0.2), [macOS 1.0.0](https://github.com/Vilianastclair/WeekGlacier/tree/v1.0.0), [Android 1.0.0](https://github.com/Vilianastclair/WeekGlacier/tree/v1.0.0), or the [iPhone preview 1.0.0](https://github.com/Vilianastclair/WeekGlacier/tree/v1.0.0).

Use Flutter 3.47.9 (Dart 3.13.7). From the repository root:

```sh
cd apps/client
flutter pub get
flutter test
```

- **Windows:** Install Python 3.9 or later, the [pinned JDK 17](docs/product/wakeup-engine-runtime.md), and Visual Studio's Desktop development with C++ tools, including ATL, CMake, and the Windows SDK. Enable Developer Mode and run `flutter build windows --release`. [Build the EXE installer](tooling/windows-installer/README.md).
- **Android:** Install JDK 17, Android SDK 36, and NDK 28.2.13676358. Run `flutter build apk --release --target-platform android-arm64`.
- **macOS:** See [macOS development and verification](docs/macos.md).
- **iPhone preview:** See [iPhone development and verification](docs/qa/iphone.md).

## Support WeekGlacier

If WeekGlacier works well for you, star the repository, [support it via WeChat](https://cloud.viliana.cn/support), or [tell me what could be better](https://github.com/Vilianastclair/WeekGlacier/issues/new).

## License

Original WeekGlacier code is available under [AGPL-3.0-only](LICENSE). For a separate commercial license, email [support@viliana.cn](mailto:support@viliana.cn?subject=WeekGlacier%20Commercial%20Licensing). [Third-party notices](THIRD_PARTY_NOTICES.md)
