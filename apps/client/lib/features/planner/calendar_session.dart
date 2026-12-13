import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:uuid/uuid.dart';
import 'package:weekglass_domain/weekglass_domain.dart';

import 'calendar_mcp.dart';
import 'planner_controller.dart';

/// A local, authenticated listener. Persistence is managed by CalendarAccess.
class CalendarSession {
  CalendarSession._(
    this.controller,
    this._server,
    this.writable,
    this._token,
    this.persistent,
    this._onClosed,
  ) : uri = Uri.http('127.0.0.1:${_server.port}', '/calendar');

  static const lifetime = Duration(minutes: 15);
  static const _maxBytes = 16384;
  final PlannerController controller;
  final HttpServer _server;
  final bool writable;
  final bool persistent;
  final Uri uri;
  final void Function(CalendarSession)? _onClosed;
  Uri get mcpUri => uri.replace(path: '/mcp');
  String _token;
  String get token => _token;
  Timer? _timer;
  final _age = Stopwatch()..start();
  bool _closed = false;
  bool _busy = false;
  late final CalendarMcp _mcp = CalendarMcp(
    writable: writable,
    execute: _execute,
  );

  static String newToken() {
    final rng = Random.secure();
    return base64Url.encode(List.generate(32, (_) => rng.nextInt(256)));
  }

  static Future<CalendarSession> start(
    PlannerController controller, {
    required bool writable,
    bool persistent = false,
    int port = 0,
    String? savedToken,
    Future<void> Function(CalendarSession)? beforeListening,
    void Function(CalendarSession)? onClosed,
  }) async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, port);
    try {
      final session = CalendarSession._(
        controller,
        server,
        writable,
        savedToken ?? newToken(),
        persistent,
        onClosed,
      );
      await beforeListening?.call(session);
      server.idleTimeout = const Duration(seconds: 10);
      server.listen(
        (r) => unawaited(session._serve(r)),
        onError: (Object _) => session.close(),
        onDone: session.close,
      );
      if (!persistent) session._timer = Timer(lifetime, session.close);
      return session;
    } catch (_) {
      await server.close(force: true);
      rethrow;
    }
  }

  void rotateTo(String value) => _token = value;

  Future<void> close() async {
    if (_closed) return;
    _closed = true;
    _timer?.cancel();
    _onClosed?.call(this);
    await _server.close(force: true);
  }

  bool _accepts(String? header) {
    final wanted = 'Bearer $_token';
    if (header == null || header.length != wanted.length) return false;
    var difference = 0;
    for (var i = 0; i < wanted.length; ++i) {
      difference |= header.codeUnitAt(i) ^ wanted.codeUnitAt(i);
    }
    return difference == 0;
  }

  Future<void> _serve(HttpRequest request) async {
    final response = request.response;
    try {
      response.headers.contentType = ContentType.json;
      response.headers.set('Cache-Control', 'no-store');
      response.persistentConnection = false;
      await _handle(request);
    } catch (e) {
      final code = e is int
          ? e
          : e is StateError
          ? 409
          : e is ArgumentError || e is FormatException || e is HttpException
          ? 400
          : e is TimeoutException
          ? 408
          : 500;
      try {
        response.statusCode = code;
        response.write(jsonEncode({'error': code}));
      } on Object {
        // The connection may already have closed during key revocation.
      }
    } finally {
      try {
        await response.close();
      } on Object {
        // A disconnected caller must not take down the app.
      }
    }
  }

  Future<void> _handle(HttpRequest request) async {
    final response = request.response;
    final headers = request.headers;
    final mcp = request.uri.toString() == '/mcp';
    final authorization = headers.value('authorization');
    if (_closed ||
        (!mcp && request.uri.toString() != '/calendar') ||
        headers['origin'] != null ||
        headers['sec-fetch-site'] != null ||
        headers.value('host') != uri.authority ||
        !_accepts(authorization)) {
      throw 403;
    }
    // Stateless Streamable HTTP: one JSON result per POST, no SSE stream.
    if (request.method != 'POST') {
      response.headers.set('Allow', 'POST');
      throw 405;
    }
    if (mcp) {
      final version = headers.value('mcp-protocol-version');
      if (version != null && !CalendarMcp.versions.contains(version)) throw 400;
    }
    if (headers.contentType?.mimeType != 'application/json') throw 415;
    if (request.contentLength > _maxBytes) throw 413;
    final buffer = <int>[];
    var size = 0;
    await for (final chunk in request.timeout(const Duration(seconds: 5))) {
      size += chunk.length;
      if (size > 4 * _maxBytes) throw 413;
      if (size > _maxBytes) continue;
      buffer.addAll(chunk);
    }
    if (size > _maxBytes) throw 413;
    final Object? data;
    try {
      data = jsonDecode(utf8.decode(buffer));
    } on FormatException {
      if (!mcp) throw 400;
      response.statusCode = 400;
      response.write(
        jsonEncode(CalendarMcp.error(null, -32700, 'Parse error')),
      );
      return;
    }
    if (data is! Map<String, dynamic>) throw 400;
    // A client may have started sending the body before a key was rotated.
    if (_closed ||
        !_accepts(authorization) ||
        (!persistent && _age.elapsed >= lifetime)) {
      throw 403;
    }
    if (_busy) throw 409;
    _busy = true;
    try {
      final result = mcp ? await _mcp.handle(data) : await _execute(data);
      if (result == null) {
        response.statusCode = HttpStatus.accepted;
        response.contentLength = 0;
      } else {
        response.write(jsonEncode(result));
      }
    } finally {
      _busy = false;
    }
  }

  Map<String, Object?> _row(CalendarEvent e) => {
    'id': e.id,
    'title': e.title,
    'start': _time(e.startLocal),
    'end': _time(e.endLocal),
    'allDay': e.isAllDay,
    'revision': e.updatedAtUtc.toIso8601String(),
    'color': e.color.key,
    'notes': e.notes,
  };
  String _time(DateTime value) => value.toIso8601String().substring(0, 16);
  DateTime _date(dynamic raw) {
    if (raw is! String ||
        !RegExp(r'^\d{4}-\d\d-\d\dT\d\d:\d\d$').hasMatch(raw)) {
      throw 400;
    }
    final value = DateTime.parse(raw);
    if (value.toIso8601String().substring(0, 16) != raw) throw 400;
    return value;
  }

  Future<Object> _execute(Map<String, dynamic> data) async {
    final op = data['op'];
    if (op == 'list') {
      if (data.keys.any((k) => !{'op', 'start', 'end'}.contains(k))) throw 400;
      final start = _date(data['start']), end = _date(data['end']);
      if (!end.isAfter(start) ||
          end.difference(start) > const Duration(days: 32)) {
        throw 400;
      }
      return {
        'timeZone': controller.timeZoneId,
        'events': [
          for (final e in controller.events)
            if (e.startLocal.isBefore(end) && e.endLocal.isAfter(start))
              _row(e),
        ],
      };
    }
    if (!writable) throw 403;
    if (!{'create', 'update', 'delete'}.contains(op)) throw 400;
    final allowed = {
      'op',
      if (op != 'create') ...['id', 'revision'],
      if (op != 'delete') ...['start', 'end', 'title', 'notes', 'color'],
    };
    if (data.keys.any((k) => !allowed.contains(k))) throw 400;
    CalendarEvent? old;
    if (op != 'create') {
      old = controller.events.where((e) => e.id == data['id']).firstOrNull;
      if (old == null) throw 404;
      if (old.updatedAtUtc.toIso8601String() != data['revision']) throw 409;
      if (old.isAllDay || old.seriesId != null || old.recurrenceRule != null) {
        throw 422;
      }
      if (op == 'delete') {
        if (await controller.deleteEvent(old.id) == null) throw 409;
        return {'deleted': old.id};
      }
      if (data.length == 3) throw 400;
    }
    final title = data.containsKey('title') ? data['title'] : old?.title;
    final notes = data.containsKey('notes') ? data['notes'] : old?.notes;
    if (title is! String ||
        title.trim().isEmpty ||
        title.length > 200 ||
        (notes != null && (notes is! String || notes.length > 4000))) {
      throw 400;
    }
    final color = data.containsKey('color')
        ? EventColor.values.where((c) => c.key == data['color']).firstOrNull
        : old?.color ?? EventColor.mistBlue;
    if (color == null) throw 400;
    final changeTime =
        old == null || data.containsKey('start') || data.containsKey('end');
    final start = changeTime ? _date(data['start']) : old.startLocal;
    final end = changeTime ? _date(data['end']) : old.endLocal;
    if (!end.isAfter(start)) throw 400;
    final event = CalendarEvent.timed(
      id: old?.id ?? const Uuid().v4(),
      title: title.trim(),
      notes: notes as String?,
      color: color,
      startLocal: start,
      endLocal: end,
      timeZoneId: old?.timeZoneId ?? controller.timeZoneId,
      importSource: old?.importSource,
      importFingerprint: old?.importFingerprint,
      createdAtUtc: old?.createdAtUtc,
      version: (old?.version ?? 0) + 1,
    );
    await controller.saveEvent(event);
    return _row(event);
  }
}
