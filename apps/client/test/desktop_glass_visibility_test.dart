import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:weekglass/app/windows_glass_visibility.dart';
import 'package:weekglass/app/windows_vortex.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass/main.dart';
import 'package:weekglass_data/weekglass_data.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';
import 'package:weekglass_domain/weekglass_domain.dart';
import 'package:window_manager/window_manager.dart';

const _card = ValueKey('event-glass');
const _content = ValueKey('calendar-content');

class _EmptyCalendar extends Fake implements EventRepository {
  @override
  Future<List<CalendarEvent>> getAllEvents() async => const [];

  @override
  Future<void> close() async {}
}

Widget _host({bool mobile = false, bool motion = true}) {
  Widget glass(bool visible) => LiquidGlassScope(
    mobile: mobile,
    motion: visible && motion,
    child: const Center(
      child: SizedBox(
        width: 160,
        height: 100,
        child: LiquidGlassSurface.event(
          key: _card,
          colorKey: 'mist_blue',
          child: RepaintBoundary(
            key: _content,
            child: Center(child: Text('Planner')),
          ),
        ),
      ),
    ),
  );
  return MaterialApp(
    home: mobile ? glass(true) : WindowsGlassVisibility(builder: glass),
  );
}

Future<void> _windowEvent(WidgetTester tester, String name) async {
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

Future<void> _lifecycle(WidgetTester tester, AppLifecycleState state) async {
  tester.binding.handleAppLifecycleStateChanged(state);
  await tester.pump();
}

Future<void> _second(WidgetTester tester) async {
  final hz = tester.view.display.refreshRate.round();
  final frame = Duration(microseconds: (1000000 / hz).round());
  for (var i = 0; i < hz; i++) {
    await tester.pump(frame);
  }
}

// Count real optical repaints, not timers, and verify that steady-state
// frames never repaint calendar content.
Future<int> _paints(WidgetTester tester) async {
  final optics = tester.renderObject<RenderRepaintBoundary>(
    find
        .descendant(
          of: find.byKey(_card),
          matching: find.byType(RepaintBoundary),
        )
        .first,
  )..debugResetMetrics();
  final content = tester.renderObject<RenderRepaintBoundary>(
    find.byKey(_content),
  )..debugResetMetrics();
  await _second(tester);
  expect(content.debugAsymmetricPaintCount, 0);
  expect(content.debugSymmetricPaintCount, 0);
  return optics.debugAsymmetricPaintCount;
}

void main() {
  testWidgets('visible desktop loses focus without freezing or boosting', (
    tester,
  ) async {
    tester.view.display.refreshRate = 120;
    addTearDown(tester.view.display.resetRefreshRate);
    await tester.runAsync(LiquidGlass.load);
    await tester.pumpWidget(_host());
    await _lifecycle(tester, AppLifecycleState.resumed);
    final foreground = await _paints(tester);
    await _windowEvent(tester, kWindowEventBlur);
    await _lifecycle(tester, AppLifecycleState.inactive);
    final touch = await tester.startGesture(
      tester.getCenter(find.byKey(_card)),
    );
    final unfocused = await _paints(tester);
    expect(unfocused, inInclusiveRange(12, 17));
    expect(unfocused, lessThan(foreground));
    await touch.cancel();

    await _lifecycle(tester, AppLifecycleState.hidden);
    expect(await _paints(tester), 0);
    await _lifecycle(tester, AppLifecycleState.inactive);
    expect(await _paints(tester), inInclusiveRange(12, 17));
    await _windowEvent(tester, kWindowEventFocus);
    await _lifecycle(tester, AppLifecycleState.resumed);
    expect(await _paints(tester), closeTo(foreground, 1));
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets(
    'tray and minimize guard stale inactive lifecycle independently',
    (tester) async {
      tester.view.display.refreshRate = 60;
      addTearDown(tester.view.display.resetRefreshRate);
      await tester.runAsync(LiquidGlass.load);
      final initialListeners = windowManager.listeners.length;
      await tester.pumpWidget(_host());
      await _lifecycle(tester, AppLifecycleState.inactive);
      expect(windowManager.listeners, hasLength(initialListeners + 1));

      await _windowEvent(tester, kWindowEventMinimize);
      await _windowEvent(tester, 'show');
      expect(await _paints(tester), 0);
      expect(tester.binding.hasScheduledFrame, isFalse);
      await _windowEvent(tester, kWindowEventMaximize);
      expect(await _paints(tester), inInclusiveRange(12, 17));

      await _windowEvent(tester, 'hide');
      await _windowEvent(tester, kWindowEventRestore);
      expect(await _paints(tester), 0);
      await _windowEvent(tester, 'show');
      expect(await _paints(tester), inInclusiveRange(12, 17));

      await _windowEvent(tester, kWindowEventMinimize);
      await _windowEvent(tester, kWindowEventRestore);
      expect(await _paints(tester), inInclusiveRange(12, 17));
      await tester.pumpWidget(_host(motion: false));
      await _lifecycle(tester, AppLifecycleState.resumed);
      expect(await _paints(tester), 0);
      await tester.pumpWidget(const SizedBox.shrink());
      expect(windowManager.listeners, hasLength(initialListeners));
    },
  );

  testWidgets('mobile inactivity still mutes the glass clock', (tester) async {
    tester.view.display.refreshRate = 90;
    addTearDown(tester.view.display.resetRefreshRate);
    await tester.runAsync(LiquidGlass.load);
    await tester.pumpWidget(_host(mobile: true));
    await _lifecycle(tester, AppLifecycleState.inactive);
    expect(await _paints(tester), 0);
    await _lifecycle(tester, AppLifecycleState.hidden);
    await _lifecycle(tester, AppLifecycleState.paused);
    expect(await _paints(tester), 0);
    await _lifecycle(tester, AppLifecycleState.hidden);
    await _lifecycle(tester, AppLifecycleState.inactive);
    await _lifecycle(tester, AppLifecycleState.resumed);
    expect(await _paints(tester), greaterThan(0));
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets(
    'empty Windows planner keeps only the optical layer moving on blur',
    (tester) async {
      SharedPreferencesAsyncPlatform.instance =
          InMemorySharedPreferencesAsync.empty();
      await tester.runAsync(LiquidGlass.load);
      final controller = PlannerController(
        repository: _EmptyCalendar(),
        timeZoneId: 'Asia/Shanghai',
      );
      addTearDown(controller.dispose);
      await controller.initialize();
      tester.view.display.refreshRate = 90;
      addTearDown(tester.view.display.resetRefreshRate);
      await tester.pumpWidget(WeekGlassApp(controller: controller));
      await _lifecycle(tester, AppLifecycleState.inactive);
      await _second(tester);
      final planner = tester.renderObject<RenderRepaintBoundary>(
        find.byKey(WindowsVortex.instance.frameKey),
      )..debugResetMetrics();
      final field = tester.renderObject<RenderRepaintBoundary>(
        find
            .descendant(
              of: find.byWidgetPredicate(
                (w) => w is LiquidGlassSurface && w.background,
              ),
              matching: find.byType(RepaintBoundary),
            )
            .first,
      )..debugResetMetrics();
      await _second(tester);
      expect(field.debugAsymmetricPaintCount, inInclusiveRange(12, 17));
      expect(planner.debugAsymmetricPaintCount, 0);
      expect(planner.debugSymmetricPaintCount, 0);
      await _windowEvent(tester, 'hide');
      field.debugResetMetrics();
      await _second(tester);
      expect(field.debugAsymmetricPaintCount, 0);
      await _windowEvent(tester, 'show');
      await _second(tester);
      expect(field.debugAsymmetricPaintCount, greaterThan(0));
      await _lifecycle(tester, AppLifecycleState.resumed);
      await tester.pumpWidget(const SizedBox.shrink());
    },
    skip: !Platform.isWindows,
  );
}
