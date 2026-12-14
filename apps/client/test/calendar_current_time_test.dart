import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:weekglass/app/windows_glass_visibility.dart';
import 'package:weekglass/features/planner/calendar_grid.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass_domain/weekglass_domain.dart';
import 'package:window_manager/window_manager.dart';

import 'whu_import_test.dart' show MemoryImportRepo;

class _Calendar extends PlannerController {
  _Calendar(this.sleep)
    : super(repository: MemoryImportRepo(), timeZoneId: 'Asia/Shanghai');

  @override
  final SleepSchedule sleep;
  int layoutReads = 0;

  @override
  List<CalendarEvent> timedEventsInWindow(DateTime date) {
    layoutReads++;
    return [
      CalendarEvent.timed(
        id: 'sample-${date.day}',
        title: 'Example',
        startLocal: DateTime(date.year, date.month, date.day, 10),
        endLocal: DateTime(date.year, date.month, date.day, 11),
        timeZoneId: 'Asia/Shanghai',
      ),
    ];
  }
}

void main() {
  setUp(() async {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
    await initializeDateFormatting('zh_CN');
  });
  final marker = find.byKey(const ValueKey('calendar-current-time'));
  Finder label(String value) =>
      find.descendant(of: marker, matching: find.text(value));
  Color? header(WidgetTester tester, int day) =>
      tester.widget<Text>(find.text(day.toString())).style?.color;

  late DateTime now;
  var clockReads = 0;

  Future<_Calendar> mount(
    WidgetTester tester, {
    bool touch = false,
    bool windowsHost = false,
    ValueNotifier<bool>? active,
    SleepSchedule sleep = const SleepSchedule(enabled: false),
  }) async {
    clockReads = 0;
    final calendar = _Calendar(sleep)..setAnchorDate(now);
    addTearDown(() async {
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpWidget(const SizedBox.shrink());
      calendar.dispose();
    });
    final grid = CalendarGrid(
      controller: calendar,
      touchMode: touch,
      now: () {
        clockReads++;
        return now;
      },
    );
    final body = active == null
        ? grid
        : ValueListenableBuilder<bool>(
            valueListenable: active,
            builder: (context, enabled, _) =>
                TickerMode(enabled: enabled, child: grid),
          );
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: windowsHost
              ? WindowsGlassVisibility(builder: (_) => body)
              : body,
        ),
      ),
    );
    await tester.pump();
    return calendar;
  }

  testWidgets(
    'Windows minimizes, restores and hides to tray even when Flutter stays inactive',
    (tester) async {
      Future<void> event(String name) async {
        const channel = MethodChannel('window_manager');
        await tester.runAsync(
          () => tester.binding.defaultBinaryMessenger.handlePlatformMessage(
            channel.name,
            channel.codec.encodeMethodCall(
              MethodCall('onEvent', {'eventName': name}),
            ),
            (_) {},
          ),
        );
        await tester.pump();
      }

      now = DateTime(2026, 12, 14, 10, 41, 59);
      final listeners = windowManager.listeners.length;
      await mount(tester, windowsHost: true);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await event(kWindowEventMinimize);
      final minimized = clockReads;
      now = DateTime(2026, 12, 14, 12, 31, 59);
      await event('show');
      await tester.pump(const Duration(minutes: 20));
      expect(clockReads, minimized);
      await event(kWindowEventMaximize);
      expect(label('12:31'), findsOneWidget);
      now = DateTime(2026, 12, 14, 12, 32);
      await tester.pump(const Duration(seconds: 1));
      expect(label('12:32'), findsOneWidget);
      await event('hide');
      final parked = clockReads;
      await event(kWindowEventRestore);
      now = DateTime(2026, 12, 14, 15, 15);
      await tester.pump(const Duration(hours: 2));
      expect(clockReads, parked);
      await event('show');
      expect(label('15:15'), findsOneWidget);
      await tester.pumpWidget(const SizedBox.shrink());
      expect(windowManager.listeners.length, listeners);
    },
  );

  testWidgets('an inert adjacent phone page does not run another timer', (
    tester,
  ) async {
    now = DateTime(2026, 12, 14, 9, 25);
    final active = ValueNotifier(false);
    addTearDown(active.dispose);
    await mount(tester, touch: true, active: active);
    final samples = clockReads;
    now = DateTime(2026, 12, 14, 9, 42);
    await tester.pump(const Duration(minutes: 17));
    expect(clockReads, samples);
    active.value = true;
    await tester.pump();
    expect(label('09:42'), findsOneWidget);
    active.value = false;
    await tester.pump();
    final paused = clockReads;
    await tester.pump(const Duration(minutes: 17));
    expect(clockReads, paused);
  });

  for (final touch in [false, true]) {
    testWidgets(
      'minute tick moves the ${touch ? 'touch' : 'desktop'} line without rebuilding cards',
      (tester) async {
        now = DateTime(2026, 12, 14, 10, 41, 59, 750);
        final calendar = await mount(tester, touch: touch);
        expect(label('10:41'), findsOneWidget);
        final start = tester.getTopLeft(marker);
        final reads = calendar.layoutReads;
        final samples = clockReads;
        final card = find.byKey(const ValueKey('event-sample-14'));
        final before = tester.widget(card);
        await tester.pump(const Duration(milliseconds: 249));
        expect(clockReads, samples);
        now = DateTime(2026, 12, 14, 10, 42);
        await tester.pump(const Duration(milliseconds: 1));
        expect(label('10:42'), findsOneWidget);
        expect(tester.getTopLeft(marker).dy, greaterThan(start.dy));
        now = DateTime(2026, 12, 14, 10, 43);
        await tester.pump(const Duration(minutes: 1));
        expect(label('10:43'), findsOneWidget);
        expect(clockReads, samples + 2);
        expect(calendar.layoutReads, reads);
        expect(tester.widget(card), same(before));
      },
    );
  }

  testWidgets(
    'focus, suspend, resume and disposal cancel and realign the timer',
    (tester) async {
      now = DateTime(2026, 12, 14, 10, 41, 51);
      await mount(tester);
      final binding = tester.binding;
      binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      now = DateTime(2026, 12, 14, 10, 42);
      await tester.pump(const Duration(seconds: 9));
      expect(label('10:42'), findsOneWidget);
      binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
      binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      final suspended = clockReads;
      now = DateTime(2026, 12, 14, 17, 55, 58);
      await tester.pump(const Duration(hours: 7));
      expect(clockReads, suspended);
      binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pump();
      expect(label('17:55'), findsOneWidget);
      now = DateTime(2026, 12, 14, 17, 56);
      await tester.pump(const Duration(seconds: 2));
      expect(label('17:56'), findsOneWidget);
      expect(clockReads, suspended + 2);
      await tester.pumpWidget(const SizedBox.shrink());
      final disposed = clockReads;
      binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      await tester.pump(const Duration(minutes: 2));
      expect(clockReads, disposed);
    },
  );

  testWidgets(
    'midnight changes the header and moves the line to the next column once',
    (tester) async {
      now = DateTime(2026, 12, 14, 23, 59, 59);
      await mount(tester);
      final before = tester.getTopLeft(marker);
      final today = header(tester, 14);
      expect(header(tester, 15), isNot(today));
      now = DateTime(2026, 12, 15);
      await tester.pump(const Duration(seconds: 1));
      expect(marker, findsOneWidget);
      expect(label('00:00'), findsOneWidget);
      expect(tester.getTopLeft(marker).dx, greaterThan(before.dx));
      expect(header(tester, 14), isNot(today));
      expect(header(tester, 15), today);
    },
  );

  testWidgets(
    'overnight wake window stays on yesterday and returns at the wake minute',
    (tester) async {
      now = DateTime(2026, 12, 14, 23, 59, 59);
      await mount(tester, sleep: const SleepSchedule(sleepMinute: 90));
      final before = tester.getTopLeft(marker);
      now = DateTime(2026, 12, 15);
      await tester.pump(const Duration(seconds: 1));
      expect(tester.getTopLeft(marker).dx, before.dx);
      now = DateTime(2026, 12, 15, 0, 1);
      await tester.pump(const Duration(minutes: 1));
      expect(label('00:01'), findsOneWidget);
      now = DateTime(2026, 12, 15, 1, 30);
      await tester.pump(const Duration(minutes: 1));
      expect(marker, findsNothing);
      now = DateTime(2026, 12, 15, 7);
      await tester.pump(const Duration(minutes: 1));
      expect(label('07:00'), findsOneWidget);
      expect(tester.getTopLeft(marker).dx, greaterThan(before.dx));
    },
  );
}
