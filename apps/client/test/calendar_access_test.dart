import 'dart:convert';
import 'dart:io';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:weekglass/features/planner/calendar_access.dart';
import 'package:weekglass/features/planner/calendar_session.dart';
import 'package:weekglass/features/planner/planner_controller.dart';
import 'package:weekglass_data/weekglass_data.dart';

const range = {'start': '2026-12-13T10:00', 'end': '2026-12-13T11:00'};
const grantKey = 'weekglacier.calendar.grant.v1';

class _McpClient {
  _McpClient(CalendarSession session)
    : url = session.mcpUri,
      key = session.token;
  final Uri url;
  final String key;
  final client = HttpClient()..findProxy = (_) => 'DIRECT';
  int count = 0;

  Future<Map> rpc(
    String method, {
    Map? params,
    bool notify = false,
    String? origin,
    String? host,
    String? auth,
    String version = '2025-11-25',
    String? type = 'application/json',
    int status = 200,
    String http = 'POST',
    String? raw,
  }) async {
    final request = await client.openUrl(http, url);
    request.headers.set('Accept', 'application/json, text/event-stream');
    request.headers.set('Authorization', 'Bearer ${auth ?? key}');
    if (origin != null) request.headers.set('Origin', origin);
    if (host != null) request.headers.set('Host', host);
    if (type != null) request.headers.set('Content-Type', type);
    if (method != 'initialize') {
      request.headers.set('MCP-Protocol-Version', version);
    }
    final id = ++count;
    if (http == 'POST') {
      request.add(
        utf8.encode(
          raw ??
              jsonEncode({
                'jsonrpc': '2.0',
                if (!notify) 'id': id,
                'method': method,
                'params': ?params,
              }),
        ),
      );
    }
    final response = await request.close();
    final body = await response.transform(utf8.decoder).join();
    expect(response.statusCode, status);
    expect(response.headers.value('cache-control'), 'no-store');
    expect(body.contains(key), isFalse);
    if (status != 200) {
      if (status == 202) expect(body, isEmpty);
      return {};
    }
    expect(response.headers.contentType?.mimeType, 'application/json');
    final data = jsonDecode(body) as Map;
    expect(data['jsonrpc'], '2.0');
    expect(data['id'], id);
    return data;
  }

  Future<Map> call(String tool, Map args, {bool failed = false}) async {
    final data = await rpc(
      'tools/call',
      params: {'name': 'weekglacier_$tool', 'arguments': args},
    );
    final result = data['result'];
    expect(result['isError'], failed);
    if (failed) return {};
    return jsonDecode(result['content'].single['text']) as Map;
  }

  void close() => client.close(force: true);
}

void main() {
  late PlannerController planner;
  late CalendarAccess access;
  late SqliteEventRepository repo;
  setUp(() async {
    sqfliteFfiInit();
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
    FlutterSecureStorage.setMockInitialValues({});
    repo = SqliteEventRepository(
      factory: databaseFactoryFfi,
      databasePath: inMemoryDatabasePath,
    );
    planner = PlannerController(repository: repo, timeZoneId: 'Asia/Shanghai');
    await planner.initialize();
    access = planner.calendarAccess;
  });
  tearDown(() async {
    await access.suspend();
    planner.dispose();
    await repo.close();
  });

  _McpClient connect(CalendarAccess source) {
    final client = _McpClient(source.session!);
    addTearDown(client.close);
    return client;
  }

  test(
    'explicit persistent opt-in, stable restart, rotation and revocation',
    () async {
      await access.restore();
      expect(access.session, isNull);
      expect(access.hasGrant, isFalse);
      await access.authorize(persistent: true, writable: true);
      final original = connect(access);
      expect(original.url.host, '127.0.0.1');
      expect(original.url.path, '/mcp');
      expect(access.session!.persistent, isTrue);
      final marker = await SharedPreferencesAsync().getString(grantKey);
      expect(marker?.length, 64);
      expect(marker!.contains(original.key), isFalse);
      await access.suspend();
      expect(access.session, isNull);
      await access.resume();
      expect(access.session!.mcpUri, original.url);
      await original.rpc('ping');
      await access.suspend();

      final fresh = CalendarAccess(planner);
      addTearDown(fresh.dispose);
      await fresh.restore();
      expect(fresh.session!.writable, isTrue);
      expect(fresh.session!.mcpUri, original.url);
      await original.rpc('ping');
      await fresh.rotate();
      expect(fresh.session!.mcpUri, original.url);
      await original.rpc('ping', status: 403);
      final current = connect(fresh);
      await current.rpc('ping');
      await fresh.suspend();
      await fresh.resume();
      await current.rpc('ping');
      await original.rpc('ping', status: 403);
      await fresh.revoke();
      expect(fresh.session, isNull);
      expect(fresh.hasGrant, isFalse);
      expect(await SharedPreferencesAsync().getString(grantKey), isNull);
      expect(
        await const FlutterSecureStorage().containsKey(key: grantKey),
        isFalse,
      );
      await access.resume();
      expect(access.session, isNull);
    },
  );

  test('temporary permission is never persisted or restored', () async {
    await access.authorize(persistent: false, writable: true);
    expect(access.session!.persistent, isFalse);
    expect(await CalendarGrantStore().load(), isNull);
    expect(
      await const FlutterSecureStorage().containsKey(key: grantKey),
      isFalse,
    );
    await access.suspend();
    await access.resume();
    expect(access.session, isNull);
  });

  test('occupied port pauses grant without opening another listener', () async {
    await access.authorize(persistent: true, writable: false);
    final original = connect(access);
    await access.suspend();
    final blocker = await ServerSocket.bind(
      InternetAddress.loopbackIPv4,
      original.url.port,
    );
    try {
      await access.resume();
      expect(access.session, isNull);
      expect(access.hasGrant, isTrue);
      expect(access.error, contains('端口'));
    } finally {
      await blocker.close();
    }
    await access.restore();
    expect(access.session!.mcpUri, original.url);
    await original.rpc('ping');
    await access.revoke();
  });

  test(
    'corrupt record, missing marker or revoked ciphertext never restores',
    () async {
      await access.authorize(persistent: true, writable: true);
      await access.suspend();
      final prefs = SharedPreferencesAsync();
      await prefs.remove(grantKey);
      await access.resume();
      expect(access.session, isNull);
      await prefs.setString(grantKey, 'corrupt');
      await access.restore();
      expect(access.session, isNull);
      expect(access.error, isNotNull);
      await access.revoke();
      expect(await prefs.getString(grantKey), isNull);
    },
  );

  test(
    'MCP negotiation, host, origin, token, content and scope checks',
    () async {
      await access.authorize(persistent: true, writable: false);
      final client = connect(access);
      for (final version in [
        '2025-11-25',
        '2025-06-18',
        '2025-03-26',
        'other',
      ]) {
        final response = await client.rpc(
          'initialize',
          params: {
            'protocolVersion': version,
            'capabilities': {},
            'clientInfo': {'name': 'calendar-test', 'version': '1'},
          },
        );
        expect(
          response['result']['protocolVersion'],
          version == 'other' ? '2025-11-25' : version,
        );
        expect(response['result']['capabilities']['tools'], isEmpty);
      }
      await client.rpc('notifications/initialized', notify: true, status: 202);
      await client.rpc('ping', http: 'GET', status: 405);
      await client.rpc('ping', version: 'unsupported', status: 400);
      await client.rpc('ping', origin: 'https://example.com', status: 403);
      await client.rpc('ping', host: 'example.com', status: 403);
      await client.rpc('ping', auth: '', status: 403);
      await client.rpc('ping', type: 'text/plain', status: 415);
      await client.rpc('ping', raw: '{bad', status: 400);
      await client.rpc('ping', raw: 'x' * 17000, status: 413);
      final tools = (await client.rpc('tools/list'))['result']['tools'];
      expect(tools.single['name'], 'weekglacier_list_events');
      expect(tools.single['annotations']['readOnlyHint'], isTrue);
      final denied = await client.rpc(
        'tools/call',
        params: {
          'name': 'weekglacier_create_event',
          'arguments': {...range, 'title': 'No'},
        },
      );
      expect(denied['error']['code'], -32602);
      final override = await client.rpc(
        'tools/call',
        params: {
          'name': 'weekglacier_list_events',
          'arguments': {...range, 'title': 'No', 'op': 'create'},
        },
      );
      expect(override['error']['code'], -32602);
      await client.rpc(
        'tools/call',
        params: {
          'name': 'weekglacier_list_events',
          'arguments': {...range, 'title': 'No', 'op': 'create'},
        },
        notify: true,
        status: 202,
      );
      expect((await client.call('list_events', range))['events'], isEmpty);
      expect((await client.rpc('unknown'))['error']['code'], -32601);
    },
  );

  if (Platform.environment['WG_TEST_PYTHON_MCP'] == '1') {
    test(
      'MCP handshake and SQLite CRUD from an independent Python process',
      () async {
        await access.authorize(persistent: true, writable: true);
        final active = access.session!;
        final process = await Process.start(
          Platform.isWindows ? 'python' : 'python3',
          ['-I', '-B', 'test/support/calendar_mcp_client.py'],
        );
        final stdout = process.stdout.transform(utf8.decoder).join();
        final stderr = process.stderr.drain<void>();
        process.stdin.write(jsonEncode([active.uri.port, active.token]));
        await process.stdin.close();
        expect(await process.exitCode, 0);
        await stderr;
        expect((await stdout).trim(), 'MCP OK');
        expect(await repo.getAllEvents(), isEmpty);
      },
    );
  }

  test(
    'MCP tools use real SQLite, reject stale and bad writes, support undo',
    () async {
      await access.authorize(persistent: true, writable: true);
      final client = connect(access);
      final tools = (await client.rpc('tools/list'))['result']['tools'];
      expect(tools, hasLength(4));
      for (final tool in tools) {
        expect(tool['inputSchema']['additionalProperties'], isFalse);
      }
      final event = await client.call('create_event', {
        ...range,
        'title': '高数复习',
        'notes': '错题',
        'color': 'rose',
      });
      expect((await repo.getAllEvents()).single.title, event['title']);
      final list = await client.call('list_events', range);
      expect(list['events'].single['notes'], '错题');
      final patch = {
        'id': event['id'],
        'revision': event['revision'],
        'title': '线代',
      };
      final changed = await client.call('update_event', patch);
      await client.call('update_event', patch, failed: true);
      await client.call('delete_event', {
        'id': event['id'],
        'revision': event['revision'],
      }, failed: true);
      await client.call('create_event', {
        ...range,
        'title': '超出范围',
        'color': 'bogus',
      }, failed: true);
      await client.call('list_events', {
        ...range,
        'end': '2027-01-23T11:00',
      }, failed: true);
      expect((await repo.getAllEvents()).single.title, '线代');
      await client.call('delete_event', {
        'id': event['id'],
        'revision': changed['revision'],
      });
      expect(await repo.getAllEvents(), isEmpty);
      await planner.undo();
      expect((await repo.getAllEvents()).single.title, '线代');
    },
  );
}
