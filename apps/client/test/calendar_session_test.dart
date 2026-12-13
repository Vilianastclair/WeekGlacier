import 'dart:io';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:weekglass_data/weekglass_data.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass/features/planner/calendar_session.dart';

void main() {
  test(
    'local calendar permission, SQLite CRUD, stale write and undo',
    () async {
      sqfliteFfiInit();
      SharedPreferencesAsyncPlatform.instance =
          InMemorySharedPreferencesAsync.empty();
      final repo = SqliteEventRepository(
        factory: databaseFactoryFfi,
        databasePath: inMemoryDatabasePath,
      );
      final controller = PlannerController(
        repository: repo,
        timeZoneId: 'Asia/Shanghai',
      );
      await controller.initialize();
      addTearDown(() async {
        controller.dispose();
        await repo.close();
      });
      final client = HttpClient()..findProxy = (_) => 'DIRECT';
      addTearDown(() => client.close(force: true));
      var session = await CalendarSession.start(controller, writable: false);
      addTearDown(() => session.close());
      Future<Map> send(
        Map data, {
        int status = 200,
        bool auth = true,
        bool web = false,
      }) async {
        final request = await client.postUrl(session.uri);
        if (auth)
          request.headers.set('Authorization', 'Bearer ${session.token}');
        if (web) request.headers.set('Origin', 'https://example.com');
        request.headers.contentType = ContentType.json;
        request.add(utf8.encode(jsonEncode(data)));
        final response = await request.close();
        final raw = await response.transform(utf8.decoder).join();
        expect(response.statusCode, status, reason: raw);
        return jsonDecode(raw) as Map;
      }

      final range = {'start': '2026-12-13T10:00', 'end': '2026-12-13T11:00'};
      final list = {'op': 'list', ...range};
      final add = {'op': 'create', 'title': '复习', ...range};
      await send(list, auth: false, status: 403);
      await send(list, web: true, status: 403);
      await send(add, status: 403);
      expect((await send(list))['events'], isEmpty);
      session.close();
      session = await CalendarSession.start(controller, writable: true);
      await send({...add, 'start': '2026-02-31T10:00'}, status: 400);
      await send({...add, 'title': 'x' * 17000}, status: 413);
      final first = await send(add);
      expect(first['start'], range['start']);
      expect((await repo.getAllEvents()).single.title, '复习');
      final patch = {
        'op': 'update',
        'id': first['id'],
        'revision': first['revision'],
        'title': '高数',
        'color': 'rose',
      };
      final changed = await send(patch);
      await send(patch, status: 409);
      expect((await send(list))['events'].single['title'], '高数');
      await send({
        'op': 'delete',
        'id': first['id'],
        'revision': changed['revision'],
      });
      expect(await repo.getAllEvents(), isEmpty);
      await controller.undo();
      expect((await repo.getAllEvents()).single.title, '高数');
    },
  );
}
