import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';

import 'app_identity.dart';

/// Synchronizes the external OS application icon with the active built-in skin.
///
/// - Windows: updates window titlebar, taskbar, system tray, and app shortcuts.
/// - Android: switches the active launcher `<activity-alias>` when changed.
/// - macOS: updates `NSApplication.applicationIconImage` (Dock & Cmd+Tab).
/// - iOS: updates the home-screen alternate icon via `setAlternateIconName`.
final class AppIconSync {
  AppIconSync._();

  static final instance = AppIconSync._();
  static const MethodChannel _channel = MethodChannel(
    AppIdentity.appIconChannel,
  );

  String? _lastAppliedSkinId;

  Future<bool> applySkin(WeekGlassSkin skin, {bool force = false}) async {
    if (kIsWeb) return false;
    if (!force && _lastAppliedSkinId == skin.id) return true;
    try {
      final applied =
          await _channel.invokeMethod<bool>('setSkinIcon', {
            'skin': skin.id,
          }) ??
          false;
      if (applied) _lastAppliedSkinId = skin.id;
      return applied;
    } on MissingPluginException {
      // Headless widget/unit tests have no native shell channel.
      return false;
    } on PlatformException {
      // Never block saving appearance or launching the planner on icon errors.
      return false;
    } catch (_) {
      return false;
    }
  }

  @visibleForTesting
  void resetForTesting() {
    _lastAppliedSkinId = null;
  }
}
