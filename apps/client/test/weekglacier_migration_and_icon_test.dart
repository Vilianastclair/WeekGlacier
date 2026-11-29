import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:path/path.dart' as p;
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:weekglass/app/app_icon_sync.dart';
import 'package:weekglass/app/app_identity.dart';
import 'package:weekglass/app/windows_data_migration.dart';
import 'package:weekglass/features/calendar_io/calendar_codec.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';
import 'package:weekglass_domain/weekglass_domain.dart';

import 'whu_import_test.dart' show MemoryImportRepo;

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('WindowsDataMigration', () {
    test(
      'migrates WeekGlass database, preferences, secure storage, and webview profile idempotently',
      () async {
        final root = await Directory.systemTemp.createTemp('wgl-migrate-');
        addTearDown(() => root.deleteSync(recursive: true));

        final legacy = Directory(p.join(root.path, 'WeekGlass'))..createSync();
        final target = Directory(p.join(root.path, 'WeekGlacier'));
        File(p.join(legacy.path, 'weekglass.sqlite3'))
            .writeAsStringSync('sqlite-bytes');
        File(p.join(legacy.path, 'weekglass.sqlite3-wal'))
            .writeAsStringSync('wal-bytes');
        File(p.join(legacy.path, 'shared_preferences.json'))
            .writeAsStringSync('{"theme_mode":"dark"}');
        File(p.join(legacy.path, 'flutter_secure_storage.dat'))
            .writeAsStringSync('dpapi-cipher');
        final webview = Directory(p.join(legacy.path, 'whu_webview'))
          ..createSync();
        File(p.join(webview.path, 'Cookies')).writeAsStringSync('cookie-data');

        final first = await WindowsDataMigration.migrateIfNeeded(
          targetSupportDir: target,
          legacySupportDir: legacy,
        );
        expect(first, isTrue);
        expect(
          File(p.join(target.path, 'weekglacier.sqlite3')).readAsStringSync(),
          'sqlite-bytes',
        );
        expect(
          File(
            p.join(target.path, 'weekglacier.sqlite3-wal'),
          ).readAsStringSync(),
          'wal-bytes',
        );
        expect(
          File(
            p.join(target.path, 'shared_preferences.json'),
          ).readAsStringSync(),
          '{"theme_mode":"dark"}',
        );
        expect(
          File(
            p.join(target.path, 'flutter_secure_storage.dat'),
          ).readAsStringSync(),
          'dpapi-cipher',
        );
        expect(
          File(p.join(target.path, 'whu_webview', 'Cookies')).readAsStringSync(),
          'cookie-data',
        );
        // Legacy data remains intact as crash-safe fallback.
        expect(File(p.join(legacy.path, 'weekglass.sqlite3')).existsSync(), isTrue);

        // Second run is a strict no-op and never overwrites new data.
        File(p.join(target.path, 'weekglacier.sqlite3'))
            .writeAsStringSync('newer-data');
        final second = await WindowsDataMigration.migrateIfNeeded(
          targetSupportDir: target,
          legacySupportDir: legacy,
        );
        expect(second, isFalse);
        expect(
          File(p.join(target.path, 'weekglacier.sqlite3')).readAsStringSync(),
          'newer-data',
        );
      },
    );

    test(
      'backfills missing legacy preferences without overwriting newer WeekGlacier settings',
      () async {
        final root = await Directory.systemTemp.createTemp('wgl-pref-merge-');
        addTearDown(() => root.deleteSync(recursive: true));

        final legacy = Directory(p.join(root.path, 'WeekGlass'))..createSync();
        final target = Directory(p.join(root.path, 'WeekGlacier'))
          ..createSync();
        File(p.join(legacy.path, 'shared_preferences.json')).writeAsStringSync(
          jsonEncode({
            'windows_window_motion_v1': 'liquidGlass',
            'sleep_schedule': '{"start":1380,"end":420}',
            'whu_teaching_terms': '[{"name":"2026秋"}]',
            'flutter.weekglass.migration_notice_seen_v1': true,
          }),
        );
        // Simulate early 1.0.0 where marker & partial prefs already existed.
        File(p.join(target.path, '.migrated-from-weekglass'))
            .writeAsStringSync('migrated_at=2026-11-29T00:00:00Z\n');
        File(p.join(target.path, 'shared_preferences.json')).writeAsStringSync(
          jsonEncode({'windows_window_motion_v1': 'gentle'}),
        );

        final merged = await WindowsDataMigration.migrateIfNeeded(
          targetSupportDir: target,
          legacySupportDir: legacy,
        );
        expect(merged, isTrue);
        final prefs = jsonDecode(
          File(p.join(target.path, 'shared_preferences.json'))
              .readAsStringSync(),
        ) as Map<String, dynamic>;
        expect(prefs['windows_window_motion_v1'], 'gentle');
        expect(prefs['sleep_schedule'], '{"start":1380,"end":420}');
        expect(prefs['whu_teaching_terms'], '[{"name":"2026秋"}]');
        expect(
          prefs.containsKey('flutter.weekglass.migration_notice_seen_v1'),
          isFalse,
        );

        // Subsequent launch is a strict no-op.
        expect(
          await WindowsDataMigration.migrateIfNeeded(
            targetSupportDir: target,
            legacySupportDir: legacy,
          ),
          isFalse,
        );
      },
    );
  });

  group('AppIconSync', () {
    test(
      'syncs external OS icon only on saveAppearance and deduplicates identical skins',
      () async {
        SharedPreferencesAsyncPlatform.instance =
            InMemorySharedPreferencesAsync.empty();
        AppIconSync.instance.resetForTesting();
        final calls = <String>[];
        const channel = MethodChannel(AppIdentity.appIconChannel);
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
            .setMockMethodCallHandler(channel, (call) async {
              if (call.method == 'setSkinIcon') {
                final map = Map<Object?, Object?>.from(call.arguments as Map);
                calls.add(map['skin'] as String);
                return true;
              }
              return null;
            });
        addTearDown(() {
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
              .setMockMethodCallHandler(channel, null);
          AppIconSync.instance.resetForTesting();
        });

        final controller = PlannerController(
          repository: MemoryImportRepo(),
          timeZoneId: 'Asia/Shanghai',
        );
        await controller.initialize();
        addTearDown(controller.dispose);

        // Previewing skins must not trigger native launcher icon churn.
        controller.previewAppearance(
          skin: WeekGlassSkin.amethyst,
          themeMode: ThemeMode.light,
        );
        expect(calls, isEmpty);

        // Saving commits and updates the external app icon.
        await controller.saveAppearance(
          skin: WeekGlassSkin.amethyst,
          themeMode: ThemeMode.light,
        );
        expect(calls, ['amethyst']);

        // Saving the same skin again is deduplicated.
        await controller.saveAppearance(
          skin: WeekGlassSkin.amethyst,
          themeMode: ThemeMode.dark,
        );
        expect(calls, ['amethyst']);

        // Switching to all remaining skins fires exact skin IDs.
        for (final skin in [
          WeekGlassSkin.roseQuartz,
          WeekGlassSkin.champagne,
          WeekGlassSkin.glacier,
          WeekGlassSkin.graphite,
          WeekGlassSkin.moonstone,
        ]) {
          await controller.saveAppearance(skin: skin, themeMode: ThemeMode.light);
        }
        expect(calls, [
          'amethyst',
          'rose_quartz',
          'champagne',
          'glacier',
          'graphite',
          'moonstone',
        ]);
      },
    );
  });

  group('CalendarCodec backward compatibility', () {
    test('reads legacy WeekGlass JSON/ICS exports and writes WeekGlacier format', () {
      final codec = CalendarCodec();
      final legacyJson = jsonEncode({
        'format': 'weekglass-calendar',
        'version': 1,
        'events': [
          {
            'id': 'evt-legacy-1',
            'title': '旧版日程',
            'start': '2026-11-24T01:00:00.000Z',
            'end': '2026-11-24T02:00:00.000Z',
            'timeZoneId': 'Asia/Shanghai',
            'notes': '迁移保留',
            'color': 'lavender',
          },
        ],
      });
      final decodedJson = codec.decode(
        text: legacyJson,
        format: CalendarFileFormat.json,
        timeZoneId: 'Asia/Shanghai',
        rangeStart: DateTime(2026, 11, 23),
        rangeEnd: DateTime(2026, 11, 30),
        existing: const [],
      );
      expect(decodedJson.events, hasLength(1));
      expect(decodedJson.events.single.title, '旧版日程');
      expect(decodedJson.events.single.color, EventColor.lavender);

      final exportedJson = codec.encode(
        decodedJson.events,
        CalendarFileFormat.json,
      );
      expect(jsonDecode(exportedJson)['format'], 'weekglacier-calendar');

      const legacyIcs = '''BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//WeekGlass//Calendar//ZH
BEGIN:VEVENT
UID:evt-legacy-2@weekglass
DTSTART:20261125T020000Z
DTEND:20261125T030000Z
SUMMARY:旧版 ICS 日程
X-WEEKGLASS-ID:evt-legacy-2
X-WEEKGLASS-COLOR:rose
X-WEEKGLASS-TIMEZONE:Asia/Shanghai
END:VEVENT
END:VCALENDAR''';
      final decodedIcs = codec.decode(
        text: legacyIcs,
        format: CalendarFileFormat.ics,
        timeZoneId: 'Asia/Shanghai',
        rangeStart: DateTime(2026, 11, 23),
        rangeEnd: DateTime(2026, 11, 30),
        existing: const [],
      );
      expect(decodedIcs.events, hasLength(1));
      expect(decodedIcs.events.single.color, EventColor.rose);

      final exportedIcs = codec.encode(
        decodedIcs.events,
        CalendarFileFormat.ics,
      );
      expect(exportedIcs, contains('PRODID:-//WeekGlacier//Calendar//ZH'));
      expect(exportedIcs, contains('X-WEEKGLACIER-COLOR:rose'));
    });
  });
}
