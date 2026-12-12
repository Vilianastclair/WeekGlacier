import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:weekglass/app/windows_window_motion.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass/features/planner/planner_settings_dialog.dart';
import 'package:weekglass/features/planner/sidebar_action.dart';
import 'package:weekglass/features/planner/skin_picker_dialog.dart';
import 'package:weekglass/main.dart';
import 'package:weekglass_data/weekglass_data.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';
import 'package:weekglass_domain/weekglass_domain.dart';

void main() {
  setUp(() {
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
  });

  testWidgets(
    'Windows window motion starts off and preserves explicit choices',
    (tester) async {
      const channel = MethodChannel('weekglacier/desktop');
      const key = 'windows_window_motion_v1';
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      final applied = <String>[];
      messenger.setMockMethodCallHandler(channel, (call) async {
        expect(call.method, 'setWindowMotion');
        applied.add(call.arguments as String);
        return null;
      });
      addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
      final preferences = SharedPreferencesAsync();
      final motion = WindowsWindowMotion.instance;
      for (final (stored, expected) in [
        (null, 'system'),
        ('future', 'system'),
        ('liquidGlass', 'liquidGlass'),
        ('gentle', 'gentle'),
        ('system', 'system'),
      ]) {
        if (stored == null) {
          await preferences.remove(key);
        } else {
          await preferences.setString(key, stored);
        }
        await motion.initialize();
        expect(motion.mode.name, expected);
        expect(applied.last, expected);
      }
      await preferences.remove(key);
      await motion.initialize();

      _size(tester, const Size(1000, 820));
      final controller = await _controller();
      await tester.pumpWidget(_host(controller));
      await tester.tap(find.text('打开皮肤'));
      await tester.pumpAndSettle();
      final off = find.byKey(const ValueKey('window-motion-system'));
      final gentle = find.byKey(const ValueKey('window-motion-gentle'));
      expect(tester.widget<ChoiceChip>(off).selected, isTrue);
      expect(
        find.descendant(of: off, matching: find.text('关闭')),
        findsOneWidget,
      );
      await tester.ensureVisible(gentle);
      await tester.tap(gentle);
      await tester.pumpAndSettle();
      expect(applied.last, 'gentle');
      expect(await preferences.getString(key), 'gentle');
      expect(tester.widget<ChoiceChip>(gentle).selected, isTrue);

      await tester.tap(off);
      await tester.pumpAndSettle();
      expect(applied.last, 'system');
      expect(await preferences.getString(key), 'system');
      expect(tester.widget<ChoiceChip>(off).selected, isTrue);
      await tester.pumpWidget(const SizedBox.shrink());
      controller.dispose();
    },
    variant: const TargetPlatformVariant({TargetPlatform.windows}),
  );

  testWidgets('macOS appearance has no window motion control', (tester) async {
    _size(tester, const Size(1000, 820));
    final controller = await _controller();
    await tester.pumpWidget(_host(controller));
    await tester.tap(find.text('打开皮肤'));
    await tester.pumpAndSettle();
    expect(find.text('窗口动效'), findsNothing);
    expect(find.byKey(const ValueKey('glass-motion')), findsOneWidget);
    await tester.pumpWidget(const SizedBox.shrink());
    controller.dispose();
  }, variant: const TargetPlatformVariant({TargetPlatform.macOS}));

  testWidgets('week navigation preserves the shell theme targets', (
    tester,
  ) async {
    _size(tester, const Size(1000, 820));
    final c = await _controller();
    c.previewAppearance(
      skin: WeekGlassSkin.amethyst,
      themeMode: ThemeMode.dark,
      glassMotion: false,
    );
    await tester.pumpWidget(WeekGlassApp(controller: c));
    addTearDown(() async {
      await tester.pumpWidget(const SizedBox.shrink());
      c.dispose();
    });
    final shell = find.byType(MaterialApp);
    final before = tester.widget<MaterialApp>(shell);
    c.setAnchorDate(DateTime(2026, 11, 2));
    await tester.pump();
    final after = tester.widget<MaterialApp>(shell);
    expect(after.theme, same(before.theme));
    expect(after.darkTheme, same(before.darkTheme));
  });

  testWidgets('strength previews preserve the gallery theme transition', (
    tester,
  ) async {
    _size(tester, const Size(1000, 820));
    final c = await _controller();
    c.previewAppearance(
      skin: WeekGlassSkin.amethyst,
      themeMode: ThemeMode.dark,
      glassMotion: false,
    );
    await tester.pumpWidget(_host(c));
    addTearDown(() async {
      await tester.pumpWidget(const SizedBox.shrink());
      c.dispose();
    });
    await tester.tap(find.text('打开皮肤'));
    await tester.pumpAndSettle();

    final gallery = find.byKey(const ValueKey('skin-gallery'));
    ThemeData target() => tester
        .element(gallery)
        .findAncestorWidgetOfExactType<AnimatedTheme>()!
        .data;
    Color canvas() => WeekGlassPalette.of(tester.element(gallery)).canvas;
    void setStrength(String key, double value) {
      tester.widget<Slider>(find.byKey(ValueKey(key))).onChanged!(value);
    }

    final initial = target();
    final initialCanvas = canvas();
    setStrength('glass-strength', 1.05);
    await tester.pump();
    expect(c.glassStrength, 1.05);
    expect(target(), same(initial));
    expect(canvas(), initialCanvas);

    await tester.tap(find.byKey(const ValueKey('skin-rose_quartz')));
    await tester.pump();
    final next = target();
    final nextCanvas = next.extension<WeekGlassPalette>()!.canvas;
    expect(next, isNot(same(initial)));
    await tester.pump(const Duration(milliseconds: 80));
    expect(canvas(), isNot(anyOf(initialCanvas, nextCanvas)));
    setStrength('backdrop-strength', 1.15);
    await tester.pump();
    expect(c.backdropStrength, 1.15);
    expect(target(), same(next));
    await tester.pump(const Duration(milliseconds: 160));
    expect(canvas(), nextCanvas);
  });

  test('appearance commits one pair, keeps legacy mode and falls back on unknown skin', () async {
    final preferences = SharedPreferencesAsync();
    await preferences.setString('theme_mode', 'light');
    final controller = await _controller();
    expect(controller.skin, WeekGlassSkin.moonstone);
    expect(controller.themeMode, ThemeMode.light);
    controller.previewAppearance(
      skin: WeekGlassSkin.roseQuartz,
      themeMode: ThemeMode.dark,
    );
    expect(await preferences.getString('appearance_v1'), isNull);
    await controller.saveAppearance(
      skin: WeekGlassSkin.glacier,
      themeMode: ThemeMode.system,
    );
    final restored = await _controller();
    expect(restored.skin, WeekGlassSkin.glacier);
    expect(restored.themeMode, ThemeMode.system);
    await preferences.setString(
      'appearance_v1',
      jsonEncode({'skin': 'future-skin', 'mode': 'dark'}),
    );
    final unknown = await _controller();
    expect(unknown.skin, WeekGlassSkin.moonstone);
    expect(unknown.themeMode, ThemeMode.dark);
    expect(unknown.glassMotion, isTrue);
    expect(unknown.glassStrength, .72);
    expect(unknown.cardStyle, LiquidGlassCardStyle.crystal);
    expect(unknown.backdropStyle, BackdropStyle.gradient);
    expect(unknown.backdropStrength, WeekGlassBackdrop.defaultStrength);
    controller.dispose();
    restored.dispose();
    unknown.dispose();
  });

  for (final dismissal in ['cancel', 'escape', 'barrier']) {
    testWidgets('preview rolls back on $dismissal without storing it', (
      tester,
    ) async {
      _size(tester, const Size(1000, 820));
      final c = await _controller();
      await tester.pumpWidget(_host(c));
      await tester.tap(find.text('打开皮肤'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('skin-amethyst')));
      await tester.tap(find.byKey(const ValueKey('appearance-mode-light')));
      await tester.pumpAndSettle();
      c.previewAppearance(
        skin: c.skin,
        themeMode: c.themeMode,
        glassStrength: 1.1,
        glassMotion: false,
        cardStyle: LiquidGlassCardStyle.vibrant,
        backdropStyle: BackdropStyle.solid,
        backdropStrength: 1.2,
      );
      expect(c.skin, WeekGlassSkin.amethyst);
      expect(c.themeMode, ThemeMode.light);
      expect(c.cardStyle, LiquidGlassCardStyle.vibrant);
      expect(c.backdropStyle, BackdropStyle.solid);
      expect(c.backdropStrength, 1.2);
      expect(await SharedPreferencesAsync().getString('appearance_v1'), isNull);
      switch (dismissal) {
        case 'cancel':
          await tester.tap(find.text('取消'));
        case 'escape':
          await tester.sendKeyEvent(LogicalKeyboardKey.escape);
        case 'barrier':
          await tester.tapAt(const Offset(4, 4));
      }
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('skin-gallery')), findsNothing);
      expect(c.skin, WeekGlassSkin.moonstone);
      expect(c.themeMode, ThemeMode.dark);
      expect(c.glassStrength, LiquidGlass.defaultStrength);
      expect(c.glassMotion, isTrue);
      expect(c.cardStyle, LiquidGlassCardStyle.crystal);
      expect(c.backdropStyle, BackdropStyle.gradient);
      expect(c.backdropStrength, WeekGlassBackdrop.defaultStrength);
      expect(await SharedPreferencesAsync().getString('appearance_v1'), isNull);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      c.dispose();
    });
  }

  testWidgets('use skin commits the preview and persists across restart', (
    tester,
  ) async {
    _size(tester, const Size(1000, 820));
    final c = await _controller();
    await tester.pumpWidget(_host(c));
    await tester.tap(find.text('打开皮肤'));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('skin-rose_quartz')));
    await tester.tap(find.byKey(const ValueKey('appearance-mode-system')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(
      find.byKey(const ValueKey('backdrop-style-solid')),
    );
    await tester.tap(find.byKey(const ValueKey('backdrop-style-solid')));
    await tester.ensureVisible(
      find.byKey(const ValueKey('backdrop-strength')),
    );
    final backdropSlider = tester.widget<Slider>(
      find.byKey(const ValueKey('backdrop-strength')),
    );
    backdropSlider.onChanged!(1.15);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('card-style-vibrant')));
    await tester.tap(find.byKey(const ValueKey('card-style-vibrant')));
    await tester.ensureVisible(find.byKey(const ValueKey('glass-motion')));
    await tester.tap(find.byKey(const ValueKey('glass-motion')));
    final slider = tester.widget<Slider>(
      find.byKey(const ValueKey('glass-strength')),
    );
    slider.onChanged!(1.05);
    await tester.pumpAndSettle();
    await tester.tap(find.text('保存外观'));
    await tester.pumpAndSettle();
    final restored = await _controller();
    expect(restored.glassMotion, isFalse);
    expect(restored.glassStrength, 1.05);
    expect(restored.cardStyle, LiquidGlassCardStyle.vibrant);
    expect(restored.backdropStyle, BackdropStyle.solid);
    expect(restored.backdropStrength, 1.15);
    expect(restored.skin, WeekGlassSkin.roseQuartz);
    expect(restored.themeMode, ThemeMode.system);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox.shrink());
    c.dispose();
    restored.dispose();
  });

  for (final size in [const Size(800, 560), const Size(390, 760)]) {
    testWidgets(
      'gallery fits $size at 1.3 text and last skin stays reachable',
      (tester) async {
        _size(tester, size);
        final c = await _controller();
        await tester.pumpWidget(_host(c, textScale: 1.3));
        await tester.tap(find.text('打开皮肤'));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        final last = find.byKey(const ValueKey('skin-graphite'));
        await tester.ensureVisible(last);
        await tester.pumpAndSettle();
        await tester.tap(last);
        await tester.pumpAndSettle();
        expect(c.skin, WeekGlassSkin.graphite);
        expect(tester.getRect(find.text('保存外观')).bottom, lessThan(size.height));
        expect(tester.takeException(), isNull);
        await tester.tap(find.text('取消'));
        await tester.pumpAndSettle();
        await tester.pumpWidget(const SizedBox.shrink());
        c.dispose();
      },
    );
  }

  testWidgets(
    'appearance layout lists skin and shortcuts as parallel entries',
    (tester) async {
      _size(tester, const Size(1000, 900));
      final c = await _controller();
      await tester.pumpWidget(_host(c));
      await tester.tap(find.text('打开设置'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('外观与布局'));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('appearance-settings')), findsOneWidget);
      expect(find.byKey(const ValueKey('shortcuts-settings')), findsOneWidget);
      expect(find.byKey(const ValueKey('sidebar-importEvents')), findsNothing);
      final initial = c.sidebarActions.contains(SidebarAction.importEvents);
      await tester.tap(find.byKey(const ValueKey('appearance-settings')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('skin-amethyst')));
      await tester.tap(find.text('保存外观'));
      await tester.pumpAndSettle();
      expect(c.skin, WeekGlassSkin.amethyst);
      expect(c.sidebarActions.contains(SidebarAction.importEvents), initial);
      await tester.tap(find.byKey(const ValueKey('shortcuts-settings')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('sidebar-importEvents')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('保存'));
      await tester.pumpAndSettle();
      expect(c.sidebarActions.contains(SidebarAction.importEvents), !initial);
      expect(find.byKey(const ValueKey('shortcuts-settings')), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      c.dispose();
    },
  );
}

Future<PlannerController> _controller() async {
  final c = PlannerController(
    repository: _EmptyRepository(),
    timeZoneId: 'Asia/Shanghai',
  );
  await c.initialize();
  return c;
}

void _size(WidgetTester tester, Size size) {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
}

Widget _host(PlannerController c, {double textScale = 1}) => AnimatedBuilder(
  animation: c,
  builder: (context, _) => MaterialApp(
    theme: WeekGlassTheme.light(skin: c.skin),
    darkTheme: WeekGlassTheme.dark(skin: c.skin),
    themeMode: c.themeMode,
    builder: (context, child) => MediaQuery(
      data: MediaQuery.of(context)
          .copyWith(textScaler: TextScaler.linear(textScale)),
      child: child!,
    ),
    home: Scaffold(
      body: Builder(
        builder: (context) => Column(
          children: [
            TextButton(
              onPressed: () => openSkinPicker(context, c),
              child: const Text('打开皮肤'),
            ),
            TextButton(
              onPressed: () => openPlannerSettings(context, c),
              child: const Text('打开设置'),
            ),
          ],
        ),
      ),
    ),
  ),
);

class _EmptyRepository implements EventRepository {
  @override
  Future<List<CalendarEvent>> getAllEvents() async => [];
  @override
  Future<List<CalendarEvent>> getEventsForRange({
    required DateTime startLocal,
    required DateTime endLocal,
  }) async => [];
  @override
  Future<void> save(CalendarEvent event) async {}
  @override
  Future<void> saveBatch(List<CalendarEvent> events) async {}
  @override
  Future<void> delete(String id) async {}
  @override
  Future<void> deleteBatch(List<String> ids) async {}
  @override
  Future<void> close() async {}
}
