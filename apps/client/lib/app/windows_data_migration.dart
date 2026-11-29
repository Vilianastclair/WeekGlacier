import 'dart:io';

import 'package:path/path.dart' as p;

import 'app_identity.dart';

/// Migrates local Windows user data from `%APPDATA%\Viliana\WeekGlass` to
/// `%APPDATA%\Viliana\WeekGlacier` on first launch after upgrading.
///
/// Runs idempotently before SQLite, SharedPreferences, or SecureStorage opens.
/// Legacy files are copied (never deleted in-place) so interruption leaves a
/// complete fallback state.
abstract final class WindowsDataMigration {
  static const _markerFileName = '.migrated-from-weekglass';

  static Future<bool> migrateIfNeeded({
    required Directory targetSupportDir,
    Directory? legacySupportDir,
  }) async {
    final legacyDir =
        legacySupportDir ??
        Directory(
          p.join(
            targetSupportDir.parent.path,
            AppIdentity.windowsLegacyDataFolderName,
          ),
        );
    if (p.equals(
      p.normalize(legacyDir.path).toLowerCase(),
      p.normalize(targetSupportDir.path).toLowerCase(),
    )) {
      return false;
    }
    if (!await legacyDir.exists()) return false;

    await targetSupportDir.create(recursive: true);
    final marker = File(p.join(targetSupportDir.path, _markerFileName));
    final targetDb = File(
      p.join(targetSupportDir.path, AppIdentity.databaseFileName),
    );
    if (await marker.exists() || await targetDb.exists()) {
      return false;
    }

    var copiedAny = false;

    // 1. Copy SQLite database and optional WAL/SHM sidecars cleanly.
    final legacyDb = File(
      p.join(legacyDir.path, AppIdentity.legacyDatabaseFileName),
    );
    if (await legacyDb.exists()) {
      await _copyFileAtomically(legacyDb, targetDb);
      copiedAny = true;
      for (final suffix in const ['-wal', '-shm']) {
        final sidecar = File('${legacyDb.path}$suffix');
        if (await sidecar.exists()) {
          await _copyFileAtomically(sidecar, File('${targetDb.path}$suffix'));
        }
      }
    }

    // 2. Copy SharedPreferences and DPAPI-encrypted FlutterSecureStorage files.
    for (final name in const [
      'shared_preferences.json',
      'flutter_secure_storage.dat',
    ]) {
      final source = File(p.join(legacyDir.path, name));
      final destination = File(p.join(targetSupportDir.path, name));
      if (await source.exists() && !await destination.exists()) {
        await _copyFileAtomically(source, destination);
        copiedAny = true;
      }
    }

    // 3. Copy WebView2 school-portal profile directory if present.
    final legacyWebView = Directory(p.join(legacyDir.path, 'whu_webview'));
    final targetWebView = Directory(
      p.join(targetSupportDir.path, 'whu_webview'),
    );
    if (await legacyWebView.exists() && !await targetWebView.exists()) {
      await _copyDirectory(legacyWebView, targetWebView);
      copiedAny = true;
    }

    if (copiedAny) {
      await marker.writeAsString(
        'migrated_at=${DateTime.now().toUtc().toIso8601String()}\n',
        flush: true,
      );
    }
    return copiedAny;
  }

  static Future<void> _copyFileAtomically(File source, File destination) async {
    final tmp = File('${destination.path}.migrating');
    await source.copy(tmp.path);
    if (await destination.exists()) {
      await destination.delete();
    }
    await tmp.rename(destination.path);
  }

  static Future<void> _copyDirectory(
    Directory source,
    Directory destination,
  ) async {
    await destination.create(recursive: true);
    await for (final entity in source.list(followLinks: false)) {
      final name = p.basename(entity.path);
      if (entity is File) {
        try {
          await entity.copy(p.join(destination.path, name));
        } on FileSystemException {
          // Skip transient lock files inside WebView2 cache.
        }
      } else if (entity is Directory) {
        await _copyDirectory(entity, Directory(p.join(destination.path, name)));
      }
    }
  }
}
