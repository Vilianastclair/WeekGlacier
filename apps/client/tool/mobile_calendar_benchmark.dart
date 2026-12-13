// Android preview profile only. Drive the real mobile planner with synthetic
// events and touch gestures, without opening a database or signing in.
// flutter build apk --profile --target-platform android-arm64 --dart-define=WEEKGLACIER_ANDROID_PREVIEW=true -t tool/mobile_calendar_benchmark.dart
// adb logcat -s flutter | grep WGFrame
import 'dart:async';
import 'dart:developer' show Timeline;
import 'dart:ui' show FramePhase, FrameTiming;

import 'package:flutter/material.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass/main.dart' show WeekGlassApp;
import 'package:weekglass_data/weekglass_data.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';
import 'package:weekglass_domain/weekglass_domain.dart';

class _CalendarFixture implements EventRepository {
  @override
  Future<List<CalendarEvent>> getAllEvents() async => [
    for (int d = 2; d <= 8; d++)
      for (int i = 0; i < 18; i++)
        CalendarEvent.timed(
          id: 'day-$d-$i',
          title: '第${i + 1}节 线性代数练习',
          startLocal: DateTime(2026, 11, d, 8, i * 45),
          endLocal: DateTime(2026, 11, d, 8, i * 45 + 40),
          timeZoneId: 'Asia/Shanghai',
        ),
  ];

  @override
  Future<List<CalendarEvent>> getEventsForRange({
    required DateTime startLocal,
    required DateTime endLocal,
  }) => getAllEvents();
  @override
  Future<void> save(CalendarEvent event) => throw UnsupportedError('read only');
  @override
  Future<void> saveBatch(List<CalendarEvent> events) =>
      throw UnsupportedError('read only');
  @override
  Future<void> deleteBatch(List<String> ids) =>
      throw UnsupportedError('read only');
  @override
  Future<void> delete(String id) => throw UnsupportedError('read only');
  @override
  Future<void> close() async {}
}

final _binding = WidgetsBinding.instance;
final _frames = <FrameTiming>[];
int _pointer = 10;

Future<void> _measure(String label, Future<void> Function() action) async {
  final start = Timeline.now;
  await action();
  final end = Timeline.now;
  await Future<void>.delayed(const Duration(milliseconds: 750));
  final frames = _frames.where((frame) {
    final t = frame.timestampInMicroseconds(FramePhase.buildStart);
    return start <= t && t <= end;
  }).toList();
  if (frames.isEmpty) {
    debugPrint('WGFrame $label no frame timings');
    return;
  }
  String stats(Duration Function(FrameTiming) field) {
    final x = frames.map((f) => field(f).inMicroseconds).toList()..sort();
    String at(double q) =>
        (x[((x.length - 1) * q).round()] / 1000).toStringAsFixed(2);
    return '${at(.5)}/${at(.9)}/${at(.99)}ms (over 16.67: ${x.where((us) => us > 16667).length})';
  }

  debugPrint(
    'WGFrame $label time=${(end - start) ~/ 1000}ms n=${frames.length} median/p90/p99 UI=${stats((f) => f.buildDuration)} raster=${stats((f) => f.rasterDuration)}',
  );
  _frames.clear();
}

Future<void> _gesture(
  Offset start,
  Offset end,
  int steps, {
  bool pinch = false,
}) async {
  final id = _pointer;
  _pointer += 2;
  Duration now() => Duration(microseconds: Timeline.now);
  void send(PointerEvent e) => _binding.handlePointerEvent(e);
  final count = pinch ? 2 : 1;
  final points = [start, start + const Offset(0, 76)];
  for (int i = 0; i < count; i++) {
    send(
      PointerDownEvent(pointer: id + i, timeStamp: now(), position: points[i]),
    );
  }
  for (int step = 1; step <= steps; step++) {
    for (int i = 0; i < count; i++) {
      final delta = (end - start) * ((i == 0 ? 1 : -1) / steps);
      points[i] += delta;
      send(
        PointerMoveEvent(
          pointer: id + i,
          timeStamp: now(),
          position: points[i],
          delta: delta,
        ),
      );
    }
    await _binding.endOfFrame;
  }
  for (int i = 0; i < count; i++) {
    send(
      PointerUpEvent(pointer: id + i, timeStamp: now(), position: points[i]),
    );
  }
  await Future<void>.delayed(const Duration(milliseconds: 320));
}

Future<void> main() async {
  if (!const bool.fromEnvironment('WEEKGLACIER_ANDROID_PREVIEW')) {
    throw StateError('Use the preview package.');
  }
  WidgetsFlutterBinding.ensureInitialized();
  SharedPreferencesAsyncPlatform.instance =
      InMemorySharedPreferencesAsync.empty();
  await initializeDateFormatting('zh_CN');
  await LiquidGlass.load();
  final planner = PlannerController(
    repository: _CalendarFixture(),
    timeZoneId: 'Asia/Shanghai',
  );
  await planner.initialize();
  planner.setView(PlannerView.week);
  planner.setAnchorDate(DateTime(2026, 11, 2));
  _binding.addTimingsCallback(_frames.addAll);
  runApp(WeekGlassApp(controller: planner));
  await Future<void>.delayed(const Duration(seconds: 2));
  final view = _binding.platformDispatcher.views.first;
  final size = view.physicalSize / view.devicePixelRatio;
  debugPrint('WGFrame start $size ${planner.view} ${planner.events.length}');
  final center = size.center(Offset.zero);
  final low = center + Offset(0, size.height * .26);
  final high = center - Offset(0, size.height * .18);
  final left = center - Offset(size.width * .27, 0);
  final right = center + Offset(size.width * .29, 0);
  await _measure(
    'idle',
    () => Future<void>.delayed(const Duration(seconds: 2)),
  );
  await _measure('scroll', () async {
    for (int i = 0; i < 3; i++) {
      await _gesture(low, high, 25);
      await _gesture(high, low, 25);
    }
  });
  await _measure('pinch', () async {
    final base = center - const Offset(0, 24);
    await _gesture(base, base - const Offset(0, 26), 21, pinch: true);
    await _gesture(base, base + const Offset(0, 16), 21, pinch: true);
  });
  debugPrint('WGFrame zoom=${planner.mobileTimeZoom}');
  planner.setView(PlannerView.threeDays);
  await Future<void>.delayed(const Duration(milliseconds: 800));
  await _measure('pager', () async {
    for (int i = 0; i < 2; i++) {
      await _gesture(right, left, 20);
      debugPrint('WGFrame forward ${planner.anchorDate}');
      await _gesture(left, right, 20);
      debugPrint('WGFrame back ${planner.anchorDate}');
    }
  });
  debugPrint('WGFrame finished');
}
