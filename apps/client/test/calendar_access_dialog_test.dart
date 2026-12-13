import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:weekglass/features/planner/calendar_access_dialog.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass_data/weekglass_data.dart';

class _EmptyRepository extends Fake implements EventRepository {
  @override
  Future<void> close() async {}
}

void main() {
  testWidgets(
    'desktop dialog grants, hides and revokes persistent MCP access',
    (tester) async {
      SharedPreferencesAsyncPlatform.instance =
          InMemorySharedPreferencesAsync.empty();
      FlutterSecureStorage.setMockInitialValues({});
      final controller = PlannerController(
        repository: _EmptyRepository(),
        timeZoneId: 'Asia/Shanghai',
      );
      final access = controller.calendarAccess;
      addTearDown(controller.dispose);
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Builder(
              builder: (context) => TextButton(
                onPressed: () => showDialog<void>(
                  context: context,
                  builder: (_) => CalendarAccessDialog(controller),
                ),
                child: const Text('连接'),
              ),
            ),
          ),
        ),
      );
      Future<void> open() async {
        await tester.tap(find.text('连接'));
        await tester.pumpAndSettle();
      }

      Future<void> pressAsync(String label) async {
        final action = tester
            .widget<TextButton>(find.widgetWithText(TextButton, label))
            .onPressed!;
        await tester.runAsync(() async {
          final completed = Completer<void>();
          void onChange() {
            if (!access.busy && !completed.isCompleted) completed.complete();
          }

          access.addListener(onChange);
          try {
            action();
            await completed.future.timeout(const Duration(seconds: 5));
          } finally {
            access.removeListener(onChange);
          }
        });
        await tester.pumpAndSettle();
      }

      final visibleKey = find.byWidgetPredicate(
        (w) => w is SelectableText && w.data == access.session?.token,
        description: 'revealed token',
      );
      await open();
      expect(access.session, isNull);
      await tester.tap(find.text('常驻授权'));
      await tester.pumpAndSettle();
      expect(access.session, isNull);
      await pressAsync('允许读写');
      final active = access.session!;
      expect(active.persistent && active.writable, isTrue);
      expect(visibleKey, findsNothing);
      await tester.tap(find.text('显示密钥'));
      await tester.pumpAndSettle();
      expect(visibleKey, findsOneWidget);
      await tester.tap(find.text('完成'));
      await tester.pumpAndSettle();
      expect(access.session, same(active));

      await open();
      expect(visibleKey, findsNothing);
      expect(find.text('常驻授权已开启，允许读写'), findsOneWidget);
      await tester.tap(find.text('Codex CLI 配置'));
      await tester.pumpAndSettle();
      final command = tester
          .widget<SelectableText>(
            find.byWidgetPredicate(
              (w) =>
                  w is SelectableText &&
                  (w.data?.startsWith('codex mcp add') ?? false),
            ),
          )
          .data!;
      expect(command.contains(active.token), isFalse);
      expect(command.contains(active.mcpUri.toString()), isTrue);
      final key = active.token;
      await pressAsync('更换密钥');
      expect(active.token == key, isFalse);
      await pressAsync('撤销常驻授权');
      expect(access.session, isNull);
      expect(access.hasGrant, isFalse);
      expect(find.text('允许读写'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );
}
