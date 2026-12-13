import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:weekglass_design_system/weekglass_design_system.dart';

const _frame = Duration(microseconds: 16667);
const _surfaceKeys = [ValueKey('material-a'), ValueKey('material-b')];

Widget _host({
  required List<GlobalKey> captures,
  required List<bool> active,
  VoidCallback? onContentBuild,
  VoidCallback? onTap,
  bool mobile = false,
}) => MaterialApp(
  theme: ThemeData.light(),
  home: LiquidGlassScope(
    mobile: mobile,
    child: Center(
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (var i = 0; i < captures.length; i++)
            RepaintBoundary(
              key: captures[i],
              child: ColoredBox(
                color: const Color(0xffdce5f4),
                child: SizedBox(
                  width: 220,
                  height: 160,
                  child: LiquidGlassSurface.event(
                    key: _surfaceKeys[i],
                    active: active[i],
                    colorKey: 'mist_blue',
                    child: Builder(
                      builder: (_) {
                        onContentBuild?.call();
                        return GestureDetector(
                          behavior: HitTestBehavior.opaque,
                          onTap: onTap,
                          child: const SizedBox.expand(),
                        );
                      },
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    ),
  ),
);

RenderRepaintBoundary _opticalBoundary(WidgetTester tester, int index) =>
    tester.renderObject<RenderRepaintBoundary>(
      find.descendant(
        of: find.byKey(_surfaceKeys[index]),
        matching: find.byType(RepaintBoundary),
      ),
    );

Future<List<int>> _pixels(WidgetTester tester, GlobalKey key) async =>
    (await tester.runAsync(() async {
      final boundary =
          key.currentContext!.findRenderObject()! as RenderRepaintBoundary;
      final image = await boundary.toImage();
      final bytes = await image.toByteData(format: ui.ImageByteFormat.rawRgba);
      image.dispose();
      return bytes!.buffer.asUint8List();
    }))!;

Future<void> _advance(WidgetTester tester, int frames) async {
  for (var i = 0; i < frames; i++) {
    await tester.pump(_frame);
  }
}

void main() {
  for (final hz in [60, 90, 120]) {
    testWidgets('steady card and backdrop cadence at $hz Hz', (tester) async {
      tester.view.display.refreshRate = hz.toDouble();
      addTearDown(tester.view.display.resetRefreshRate);
      await tester.runAsync(LiquidGlass.load);
      var builds = 0;
      await tester.pumpWidget(
        MaterialApp(
          home: LiquidGlassScope(
            mobile: hz != 60,
            child: LiquidGlassSurface(
              background: true,
              colorKey: 'mist_blue',
              child: Center(
                child: SizedBox(
                  width: 200,
                  height: 120,
                  child: LiquidGlassSurface.event(
                    key: _surfaceKeys.first,
                    colorKey: 'rose',
                    child: Builder(
                      builder: (_) {
                        builds++;
                        return const ColoredBox(color: Colors.transparent);
                      },
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pump();
      final card = _opticalBoundary(tester, 0);
      final field = tester.renderObject<RenderRepaintBoundary>(
        find
            .descendant(
              of: find.byType(LiquidGlassSurface).first,
              matching: find.byType(RepaintBoundary),
            )
            .first,
      );
      expect(identical(card, field), isFalse);
      final initialBuilds = builds;
      final step = Duration(microseconds: (1e6 / hz).round());
      final cardFrames = <int>[], fieldFrames = <int>[];
      Future<void> sample(int frames) async {
        card.debugResetMetrics();
        field.debugResetMetrics();
        cardFrames.clear();
        fieldFrames.clear();
        for (var i = 1; i <= frames; i++) {
          await tester.pump(step);
          if (card.debugAsymmetricPaintCount > cardFrames.length) {
            cardFrames.add(i);
          }
          if (field.debugAsymmetricPaintCount > fieldFrames.length) {
            fieldFrames.add(i);
          }
        }
      }

      await sample(hz);
      expect(cardFrames, [for (var i = 1; i <= 30; i++) i * (hz ~/ 30)]);
      expect(fieldFrames, [for (var i = 1; i <= 15; i++) i * (hz ~/ 15)]);
      final touch = await tester.startGesture(
        tester.getCenter(find.byKey(_surfaceKeys.first)),
      );
      await sample(hz ~/ 2);
      expect(cardFrames, [for (var i = 1; i <= hz ~/ 2; i++) i]);
      expect(fieldFrames, [for (var i = 1; i <= 7; i++) i * (hz ~/ 15)]);
      await touch.cancel();
      await sample(hz ~/ 2);
      // One delayed card presentation must not permanently split the backdrop
      // into a second series of wakes in between the card presentations.
      await tester.pump(step * (hz ~/ 30 + 1));
      await sample(hz);
      expect(cardFrames, [for (var i = 1; i <= 30; i++) i * (hz ~/ 30)]);
      expect(fieldFrames, [
        for (var i = 1; i <= 15; i++) (2 * i - 1) * (hz ~/ 30),
      ]);
      expect(builds, initialBuilds);
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.pump(const Duration(milliseconds: 100));
      expect(tester.binding.hasScheduledFrame, isFalse);
    });
  }

  testWidgets(
    'inactive material stops painting, keeps content, and rejoins shared phase',
    (tester) async {
      await tester.runAsync(LiquidGlass.load);
      final captures = [GlobalKey(), GlobalKey()];
      final active = [true, true];
      var contentBuilds = 0;
      var taps = 0;
      Widget host() => _host(
        captures: captures,
        active: active,
        onContentBuild: () => contentBuilds++,
        onTap: () => taps++,
      );
      await tester.pumpWidget(host());
      await tester.pump();
      final bounds = tester.getRect(find.byKey(captures.first));
      expect(
        await _pixels(tester, captures.first),
        orderedEquals(await _pixels(tester, captures.last)),
      );

      active[0] = false;
      await tester.pumpWidget(host());
      await tester.pump();
      final frozen = await _pixels(tester, captures.first);
      final moving = await _pixels(tester, captures.last);
      final firstBoundary = _opticalBoundary(tester, 0);
      final lastBoundary = _opticalBoundary(tester, 1);
      firstBoundary.debugResetMetrics();
      lastBoundary.debugResetMetrics();
      final buildsBeforeFrames = contentBuilds;
      await _advance(tester, 120);
      expect(firstBoundary.debugAsymmetricPaintCount, 0);
      expect(firstBoundary.debugSymmetricPaintCount, 0);
      expect(lastBoundary.debugAsymmetricPaintCount, greaterThan(0));
      expect(contentBuilds, buildsBeforeFrames);
      expect(await _pixels(tester, captures.first), orderedEquals(frozen));
      expect(
        await _pixels(tester, captures.last),
        isNot(orderedEquals(moving)),
        reason: 'Another visible surface must keep the shared lake moving.',
      );

      // Even unrelated repaint work must not advance a frozen surface's phase.
      firstBoundary.markNeedsPaint();
      await tester.pump(_frame);
      expect(await _pixels(tester, captures.first), orderedEquals(frozen));
      await tester.tap(find.byKey(captures.first));
      expect(
        taps,
        1,
        reason: 'Visibility controls optics, not child gestures.',
      );

      active[0] = true;
      await tester.pumpWidget(host());
      await tester.pump();
      expect(
        await _pixels(tester, captures.first),
        orderedEquals(await _pixels(tester, captures.last)),
        reason: 'Reactivation must use the current shared phase.',
      );
      expect(tester.getRect(find.byKey(captures.first)), bounds);

      active[0] = active[1] = false;
      await tester.pumpWidget(host());
      await tester.pump();
      final allFrozen = await _pixels(tester, captures.first);
      await _advance(tester, 30);
      expect(tester.binding.hasScheduledFrame, isFalse);
      expect(await _pixels(tester, captures.first), orderedEquals(allFrozen));
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );

  testWidgets('pinch resizes optics in place; touch uses the new card bounds', (
    tester,
  ) async {
    await tester.runAsync(LiquidGlass.load);
    final height = ValueNotifier<double>(64);
    addTearDown(height.dispose);
    final captures = [GlobalKey(), GlobalKey()];
    await tester.pumpWidget(
      MaterialApp(
        home: LiquidGlassScope(
          mobile: true,
          child: Center(
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (var i = 0; i < 2; i++)
                  ValueListenableBuilder(
                    valueListenable: height,
                    builder: (_, h, child) =>
                        SizedBox(width: 160, height: h, child: child),
                    child: RepaintBoundary(
                      key: captures[i],
                      child: LiquidGlassSurface.event(
                        key: _surfaceKeys[i],
                        colorKey: 'rose',
                        child: const ColoredBox(color: Colors.transparent),
                      ),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pump();
    final paint = find.descendant(
      of: find.byKey(_surfaceKeys.first),
      matching: find.byType(CustomPaint),
    );
    final painter = tester.widget<CustomPaint>(paint).painter;
    for (var i = 1; i <= 24; i++) {
      height.value = 64 + 4.0 * i;
      await tester.pump(_frame);
      expect(tester.widget<CustomPaint>(paint).painter, same(painter));
    }
    final bounds = tester.getRect(find.byKey(_surfaceKeys.first));
    expect(bounds.size, const Size(160, 160));
    expect(
      await _pixels(tester, captures.first),
      orderedEquals(await _pixels(tester, captures.last)),
    );
    // Contact in the area exposed by the resize should distort only this card.
    final touch = await tester.startGesture(
      bounds.topLeft + const Offset(100, 105),
    );
    await _advance(tester, 8);
    expect(
      await _pixels(tester, captures.first),
      isNot(orderedEquals(await _pixels(tester, captures.last))),
    );
    await touch.cancel();
    await tester.pumpWidget(const SizedBox.shrink());
    expect(tester.takeException(), isNull);
  });

  for (final mobile in [false, true]) {
    testWidgets('ambient paint budget and local input (mobile: $mobile)', (
      tester,
    ) async {
      await tester.runAsync(LiquidGlass.load);
      final captures = [GlobalKey(), GlobalKey()];
      await tester.pumpWidget(
        _host(captures: captures, active: [true, true], mobile: mobile),
      );
      await tester.pump();
      final touched = _opticalBoundary(tester, 0);
      final other = _opticalBoundary(tester, 1);
      other.debugResetMetrics();
      var requested = 0;
      for (var i = 0; i < 120; i++) {
        if (tester.binding.hasScheduledFrame) requested++;
        await tester.pump(const Duration(microseconds: 8334));
      }
      expect(other.debugAsymmetricPaintCount, inInclusiveRange(29, 31));
      expect(
        requested,
        lessThan(35),
        reason: 'The clock must sleep between ambient frames',
      );
      final touch = await tester.startGesture(
        tester.getCenter(find.byKey(captures.first)),
      );
      touched.debugResetMetrics();
      other.debugResetMetrics();
      await _advance(tester, 24);
      expect(touched.debugAsymmetricPaintCount, greaterThanOrEqualTo(23));
      expect(other.debugAsymmetricPaintCount, inInclusiveRange(11, 13));
      await touch.cancel();
      await _advance(tester, 60);
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.pump(const Duration(milliseconds: 100));
      expect(tester.binding.hasScheduledFrame, isFalse);
    });

    testWidgets(
      '${mobile ? 'Phone' : 'Desktop'} touch wake returns to the lake field',
      (tester) async {
        await tester.runAsync(LiquidGlass.load);
        final captures = [GlobalKey(), GlobalKey()];
        await tester.pumpWidget(
          _host(captures: captures, active: [true, true], mobile: mobile),
        );
        await tester.pump();
        final bounds = tester.getRect(find.byKey(captures.first));
        final finger = await tester.startGesture(
          bounds.topLeft + const Offset(35, 45),
        );
        await finger.moveTo(bounds.center + const Offset(30, 20));
        await _advance(tester, 24);
        expect(
          await _pixels(tester, captures.first),
          isNot(orderedEquals(await _pixels(tester, captures.last))),
          reason: 'The fast path must preserve an active touch response.',
        );
        await finger.cancel();
        await _advance(tester, 240);
        expect(
          await _pixels(tester, captures.first),
          orderedEquals(await _pixels(tester, captures.last)),
          reason:
              'Expired ripple and negligible hover must leave no idle tail.',
        );
        expect(tester.getRect(find.byKey(captures.first)), bounds);
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
      },
    );
  }
}
